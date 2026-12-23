# DIY Agent — Contexte projet pour assistance IA

> Document destiné à une IA qui doit comprendre et faire évoluer ce projet.
> Écrit le 2026-12-23. À mettre à jour à chaque changement structurel.

---

## 1. Objectif

Application web locale pour dialoguer avec des agents IA (LLM locaux via Ollama, ou cloud via Mistral API). L'agent peut utiliser des outils (bash, fichiers, bases SQLite, MCP externes), avec sandbox par dossier (workspace), demandes d'approbation, mémoire RAG et streaming token par token.

Public : usage personnel local, mono-utilisateur. Pas de souci de multi-tenant.

---

## 2. Stack et versions

### Backend (`backend/`)
- Python 3.12, FastAPI, uvicorn (--reload en dev)
- langchain 1.7.x, langchain-core 1.9.x
- langchain-ollama, langchain-mistralai, langchain-chroma
- fastmcp 4.2.x (serveurs MCP in-process et client externe)
- chromadb (RAG), sqlalchemy 2.x + SQLite
- `langchain.mcp.as_langchain_tool` (beta) pour convertir les tools MCP

### Frontend (`frontend/`)
- Vite + React 19 + TypeScript, React Router
- Tailwind CSS v4 (`@import "tailwindcss"` dans index.css)
- shadcn/ui style **radix-nova** (primitives `radix-ui`, pas Base UI)
- streamdown (markdown streaming) + shiki (coloration)
- Composants AI Elements composés à la main dans `src/components/ai-elements/`

---

## 3. Architecture générale

```
Frontend (React, :5173)          Backend (FastAPI, :8000)
        │                              │
        │  SSE /api/chat/stream        │
        ├─────────────────────────────▶│──▶ runner.py (boucle agent)
        │                              │      ├── LLM (Ollama/Mistral)
        │                              │      ├── tools/registry.py
        │◀── events SSE ───────────────┤      ├── tools/workspace.py (sandbox)
        │   token/reasoning/tool_call  │      ├── tools/approval.py
        │   tool_result/sources/done   │      ├── mcp_servers/sqlite_explorer.py
        │                              │      └── rag/engine.py (ChromaDB)
        │                              └──▶ SQLite (data/diy_agent.db)
```

Le frontend proxy `/api` vers `localhost:8000` (configuré dans `vite.config.ts`).

---

## 4. Décisions d'architecture importantes

### 4.1 Streaming natif, pas simulé
Le runner (`backend/app/agents/runner.py`) utilise `llm.astream()` directement. Les events sont émis **au fur et à mesure** :
- `chunk.content` → event `token`
- `chunk.additional_kwargs["reasoning_content"]` → event `reasoning`
- `chunk.tool_call_chunks` → accumulation des tool calls (args en JSON partiel)

**Piège rencontré** : `astream()` + `bind_tools()` plantait avec certains modèles (qwen3:8b) sur les anciennes versions de la lib ollama. Fonctionne avec `lfm3:fast` et les versions actuelles. Ne pas réintroduire de « faux streaming » par chunking avec sleep.

### 4.2 Messages en « parts » ordonnées
Les messages assistant sont stockés en DB comme une liste JSON `parts` ordonnée :
```json
[
  {"type": "reasoning", "content": "..."},
  {"type": "tool", "name": "bash", "args": {...}, "status": "done", "result": "..."},
  {"type": "sources", "documents": [...]},
  {"type": "text", "content": "..."}
]
```
Construites par `agents/parts.py`, qui reconstruit aussi l'historique LLM (appels d'outils compris). La réponse partielle est sauvegardée si la génération est stoppée ou échoue. `/chat/` et `/chat/stream` partagent `_run_turn`.

Cela permet de restituer la trace **chronologique** exacte (raisonnement → outil → raisonnement → réponse). Le frontend accumule les events SSE dans le même ordre (`currentParts`). Ne pas revenir à des champs séparés reasoning/content/tool_calls qui perdent l'ordre.

### 4.3 Workspace propagé par ContextVar
Le dossier de travail (sandbox des tools bash/fichiers) est propagé par `ContextVar` (`backend/app/tools/workspace.py`) :
- `set_workspace(path)` appelé au début de `run_agent_stream`
- `get_workspace()` lu par les tools
- Task-local asyncio → chaque conversation concurrente a son propre workspace
- **Ne pas** ajouter le workspace en paramètre des tools (le LLM ne doit pas le voir ni le manipuler)

Résolution du path effectif (`_resolve_workspace` dans `api/chat.py`) :
1. `conversation.workspace` (override texte)
2. `conversation.workspace_rel.path` (entité Workspace parente)
3. `agent.workspace` (défaut agent)
4. config globale `WORKSPACE_DIR`

### 4.4 Workspaces = entités, chats dedans
Table `workspaces` (id, name, path). `conversations.workspace_id` → FK. Un chat hérite du dossier de son workspace. Le frontend a un `WorkspaceProvider` (context React, localStorage pour l'actif) et un `WorkspaceSwitcher` dans la sidebar. C'est le modèle principal ; l'override par conversation est un usage avancé.

### 4.5 Approbations outils sensibles
`bash`, `write_file`, `edit_file` et **tous les outils MCP externes** demandent une approbation. Le runner émet `approval_request` puis attend un `asyncio.Event` (timeout 120s). Le frontend poste la décision sur `POST /api/chat/approve/{id}`. `POST /api/tools/execute` exige `confirmed: true` pour ces mêmes outils.

### 4.6 Isolation
- `bash` passe par `tools/sandbox_exec.py` (Landlock + seccomp, stdlib seule). bubblewrap ne fonctionne pas sur la machine de dev (AppArmor). Échec d'isolation = commande non exécutée. **Ne pas** revenir à un filtrage de la commande par regex.
- Outils fichiers : `resolve_in_workspace` (`is_relative_to` après résolution des symlinks).
- `calculate` parcourt l'AST. **Jamais** d'`eval`.
- `main.py` : `TrustedHostMiddleware` + refus des `Origin` étrangères.

### 4.7 MCP : in-process + externes
- `mcp_servers/sqlite_explorer.py` : serveur FastMCP in-process (6 tools read-only SQLite). Il cherche les DB dans le workspace courant (ContextVar partagé), `backend/data/`, et nulle part ailleurs.
- `mcp_servers.json` : serveurs externes (stdio `command`+`args`, ou HTTP `url`), avec `"enabled": true/false`. Connexions gardées ouvertes dans `_clients`, fermées au shutdown.
- Conversion via `langchain.mcp.as_langchain_tool` (officiel, beta — warning silencé).

### 4.8 Gestion du contexte (chantier 1)
- `llm/context.py` : `get_context_window` (override `OLLAMA_NUM_CTX` > Modelfile `num_ctx` via `POST /api/show` > 4096 ; seuls les succès sont mis en cache), `estimate_tokens` (~4 car/token), `compute_budget` (fenêtre − 25% réserve − system − tools), `fit_messages_to_budget`.
- `fit_messages_to_budget` groupe les messages en **tours** (un tour commence à chaque HumanMessage) : un appel d'outil et son résultat sont toujours dans le même tour, jamais séparés. Étapes : raccourcir les vieux ToolMessage → supprimer les tours les plus anciens (jamais le dernier) → réduire les résultats du tour courant à la place restante → flag `oversized`. La longueur d'origine est gardée dans `additional_kwargs["original_length"]`.
- Le runner sépare `system_messages` (jamais tronqué, tokens déjà soustraits du budget) et `conversation` (tronquable). Troncature **avant chaque `astream`** car les résultats d'outil s'accumulent.
- Events SSE `usage` : `phase:"before"` (estimated_input_tokens) et `phase:"after"` (input/output tokens réels via `usage_metadata`). Les deux portent `dropped_turns` et `shortened_tools`, **cumulés sur le tour** (le frontend remplace l'objet à chaque event).
- Frontend : `ContextIndicator` dans le Composer (barre de remplissage + tours écartés), état `usage` dans `useChat`.
- `ollama_num_ctx` a un validator pydantic : `""` dans .env → `None` (sinon erreur de parsing int).

### 4.9 Outils par agent (chantier 2)
- Sémantique `agents.tools` (colonne TEXT JSON) : `"null"` = tous les outils, `"[]"` = aucun, `'["a","b"]'` = ceux-là.
- Migration v1 dans `db/database.py::_migrate` (marqueur `PRAGMA user_version`) : convertit les anciens `"[]"` (qui voulaient dire « tous » via l'ancien `or None`) en `"null"` pour ne pas faire perdre leurs outils aux agents existants. Idempotente.
- `api/agents.py` : `tools: list[str] | None`. À la mise à jour, **`model_fields_set`** distingue champ absent (ne pas toucher) de `null` explicite (= tous). La duplication copie la valeur brute.
- `api/chat.py::_start_turn` : `json.loads(agent.tools or "null")` (plus de `or None`).
- Le runner filtre déjà : `tool_names=None` → tous, `[]` → aucun, liste → ceux-là ; un appel hors liste est refusé (« tool not available »).
- Frontend : `ToolsField` (`components/agents/tools-field.tsx`) — mode Tous/Sélection, cases groupées par source, repère ⚠ approbation, tools indisponibles conservés et signalés.

### 4.10 edit_file + diff à l'approbation (chantier 3)
- `tools/registry.py` : tool `edit_file(path, old_text, new_text)` — `old_text` doit apparaître **exactement une fois** (0 → erreur, >1 → erreur). Ajouté à `_local_tools` et `_requires_approval`.
- `tools/preview.py` : `preview_call(name, args)` valide les arguments, calcule le diff unifié (tronqué à 50 000 car) et une **empreinte SHA256** du fichier, **sans écrire**. Retourne `{diff, fingerprint, error}` ; `error` si modification impossible. `apply_edit` est partagé avec l'outil `edit_file` (fins de ligne CRLF conservées). `verify_unchanged(name, args, fingerprint)` re-vérifie l'empreinte.
- Runner : avant l'approbation d'un tool fichier, appelle `preview_call`. Si `error` → renvoie l'erreur au modèle **sans** approval_request. Sinon attache `diff` à l'event `approval_request` et stocke `fingerprint` sur le `PendingApproval`. Après approbation, `verify_unchanged` → si le fichier a changé, refuse l'écriture.
- `agents/parts.py` : l'event `approval_request` persiste le `diff` dans le part tool.
- Frontend : `diff` transporté dans `StreamEvent`/`Part`/`applyEvent`, affiché dans `ToolPart` via `DiffView` (Shiki langue `diff`) au-dessus des boutons Approve/Deny.
- Page Tools : `edit_file` passe par la confirmation existante (flag `requires_approval`).

### 4.11 Température
`agents.temperature` est nullable : `null` = celle du modèle (Modelfile), valeur par défaut des nouveaux agents. La factory garantit que `null` omet la clé `temperature` des paramètres de requête, y compris avec `ChatMistralAI` dont le constructeur impose un défaut 0.7. Migration v2 (`_allow_null_temperature`) : les agents existants gardent leur valeur.

### 4.12 Sous-agents / délégation
- Outil `delegate(task, context)` enregistré dans `tools/registry.py` (pour que le LLM le voie), mais **intercepté par le runner** (jamais exécuté via `execute_tool`).
- `runner.py` : constantes `DELEGATE_TOOL`, `MAX_DEPTH=1`, `SUBAGENT_SYSTEM_PROMPT`, `SUBAGENT_TOOL_NAMES` (lecture seule). Paramètre `depth` ; à `depth >= MAX_DEPTH` le tool delegate est retiré des tools liés.
- À la réception d'un call `delegate` : le runner lance un **`run_agent_stream` récursif** (depth+1) et ré-émet chaque event imbriqué enveloppé dans `subagent_event {subagent_id, event}`. `subagent_start`/`subagent_end` (avec `duration_ms`) encadrent. Le résultat (texte accumulé) est réinjecté via `ToolMessage` dans la conversation parente.
- `agents/parts.py` : persiste un part `subagent` {id, call_id, task, status, parts[], result, duration_ms} ; `_add_nested` applique les events imbriqués récursivement ; `to_history` reconstruit un part subagent en call `delegate` + ToolMessage résultat.
- Frontend : type `Part` récursif `subagent` (parts: Part[]), events `subagent_*` dans `StreamEvent`, `applyEvent` récursif dans `lib/parts.ts`, composant `SubagentPart` (Trace repliable + `PartsTrace` récursif + durée). Casse : les champs de parts sont en **snake_case** (`duration_ms`, pas `durationMs`) pour correspondre au JSON persisté.

### 4.13 RAG câblé dans le chat
Avant chaque réponse (si `use_rag`), `_retrieve_rag_context()` cherche top-3 dans ChromaDB, émet un event `sources`, et injecte le contexte dans le system prompt. Le frontend affiche un part `sources` collapsible.

---

## 5. Modèle de données (SQLite)

- `workspaces` : id, name (unique), path, timestamps
- `agents` : id, name, description, system_prompt, provider, model, temperature (nullable), tools (JSON), workspace (défaut), timestamps
- `conversations` : id, agent_id (FK), workspace_id (FK, nullable), title, workspace (override texte), timestamps
- `messages` : id, conversation_id (FK), role, content, reasoning, tool_calls (JSON), parts (JSON ordonné), created_at

Le schéma est créé par `init_db()` au startup, puis `_migrate()` applique les migrations versionnées (`PRAGMA user_version`, version actuelle : 2). Toute évolution de colonne existante demande une nouvelle version.

---

## 6. Frontend : points d'attention

- **StrictMode activé** : les updaters `setState` doivent être **purs**. Un effet de bord dans un updater est double-invoqué en dev (bug rencontré : messages dupliqués au Stop). Pour lire un state dans un handler async, utiliser un `ref` (`partsRef` dans `hooks/use-chat.ts`). La sélection du modèle vide signifie « celui de l'agent » ; les valeurs `provider:model` se découpent avec `parseModelValue` (le modèle peut contenir `:`).
- **Flexbox + scroll** : tout `ScrollArea`/`truncate` dans un conteneur flex necesita `min-h-0` / `min-w-0`, sinon ça déborde au lieu de scroller/tronquer. Bug récurrent rencontré 3 fois.
- **shadcn CLI** : `npx shadcn@latest add <comp>` crée parfois un dossier littéral `@/` au lieu de résoudre l'alias. Après chaque ajout, vérifier et déplacer les fichiers vers `src/`.
- Le style est **radix-nova** : utiliser `asChild` (pas `render` qui est du Base UI), pas de prop `closeOnClick`.
- `SidebarProvider` écrit un cookie `sidebar_state` mais ne le relit pas → la lecture est faite dans `Layout.tsx` (`getInitialSidebarOpen`, défaut fermé).

---

## 7. Lancer / tester

Tests backend : `cd backend && venv/bin/python -m unittest`.

```bash
./start.sh
# ou
cd backend && source venv/bin/activate && uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

Modèle de test : **`lfm3:fast`** (machine sans GPU). Embeddings : `embeddinggemma:latest`.

Tests rapides :
- `curl localhost:8000/api/health`
- `curl localhost:8000/api/tools/` (liste tools locaux + MCP)
- Chat : « liste les fichiers du workspace », « quelle heure est-il ? »

Données de démo : `backend/data/sandbox.db` (blog), `backend/workspace/` (notes.md, projects/), `samples/guide-agents-ia.md` (RAG).

---

## 8. Limites connues / pistes

- `/proc` lisible dans la sandbox, pas de limite mémoire/CPU
- RAG sans seuil de pertinence (les 3 premiers résultats sont toujours injectés)
- Changer de modèle d'embedding impose de vider la collection (dimensions différentes)
- Ne pas mettre `DialogContent` en `max-w-*` sans préfixe `sm:` (le composant impose `sm:max-w-sm`)
- `langchain.mcp` beta
- Migrations DB écrites à la main (pas d'Alembic)
- Pas de tests frontend
- Pistes : résumé des anciens tours, seuil de pertinence RAG
