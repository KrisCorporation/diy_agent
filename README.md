# DIY Agent

Interface web pour dialoguer avec des **agents IA locaux** (Ollama) ou **cloud** (Mistral API), avec outils, mémoire RAG, workspaces sandboxés et support MCP.

Construit avec **FastAPI + LangChain** côté backend et **Vite + React + shadcn/ui** côté frontend.

---

## Stack technique

| Couche | Technologie |
|--------|-------------|
| **Frontend** | Vite + React + React Router + Tailwind CSS v4 + shadcn/ui (radix-nova) |
| **Backend** | FastAPI + LangChain |
| **LLM** | Ollama (local) + Mistral API (cloud) |
| **Embeddings** | embeddinggemma / qwen3-embedding (Ollama) · mistral-embed |
| **RAG** | ChromaDB |
| **Base de données** | SQLite (SQLAlchemy) |
| **Outils / MCP** | FastMCP (in-process + externe stdio/HTTP) |
| **Streaming** | SSE (Server-Sent Events), token par token |
| **Markdown** | Streamdown + Shiki (coloration syntaxique) |

---

## Fonctionnalités

### Chat
- **Streaming token par token** natif (`llm.astream`) — raisonnement, texte et tool calls en temps réel
- **Bouton Stop** pour interrompre une génération (réponse partielle conservée)
- **Rendu Markdown** interprété : titres, listes, tableaux, code coloré (Shiki) avec bouton copy
- **Historique persistant** dans SQLite, filtrable par workspace
- **MessageScroller** shadcn : auto-scroll intelligent, ancrage des questions, bouton retour en bas

### Gestion du contexte
- **Fenêtre détectée automatiquement** : `OLLAMA_NUM_CTX` (override) > `num_ctx` du Modelfile Ollama (`POST /api/show`) > 4096 par défaut, mise en cache
- **Budget** = fenêtre − réserve réponse (25 %) − system prompt − contexte RAG − schémas des outils
- **Troncature par tours entiers** : les plus anciens d'abord, jamais un appel d'outil séparé de son résultat ; les vieux résultats d'outil sont raccourcis avant de supprimer des tours, ceux du tour courant seulement à la mesure de la place restante
- Appliquée **à chaque appel LLM** dans la boucle (les résultats d'outil s'accumulent pendant le tour)
- **Event SSE `usage`** : estimation avant l'appel (~4 car/token) + tokens réels après (`usage_metadata`)
- **Indicateur de remplissage** dans la barre de saisie + mention des tours écartés / résultats raccourcis
- Message unique trop grand → erreur explicite

### Raisonnement (thinking)
- Activation par le bouton **Thinking** dans la barre d'input
- Extraction native LangChain : `content_blocks` / `additional_kwargs['reasoning_content']`
- Affichage en **bloc repliable** : auto-ouverture pendant le stream, **auto-fermeture** à la fin, hauteur limitée avec scroll + bouton « Show full thought »

### Outils (tools)
- **Boucle agent ReAct** : LLM → tool calls → exécution → LLM → … → réponse finale
- Tools locaux : `get_current_time`, `calculate`, `get_weather`
- Tools **workspace sandboxés** : `bash`, `read_file`, `write_file`, `edit_file`, `list_files`
- **`edit_file(path, old_text, new_text)`** : remplacement ciblé (`old_text` doit apparaître **exactement une fois**)
- **Demandes d'approbation** pour les outils sensibles (`bash`, `write_file`, `edit_file`, tous les outils MCP externes) : le stream se met en pause, UI Approve/Deny, timeout 120s
- **Diff à l'approbation** : pour `edit_file`/`write_file`, un diff unifié (coloré via Shiki) est calculé **sans écrire** et affiché au-dessus des boutons ; une **empreinte** du fichier est revérifiée entre l'aperçu et l'écriture (refus si changement entre-temps) ; si la modification est impossible, l'erreur part au modèle **sans** approbation ; les fins de ligne (CRLF) sont conservées
- Page **Tools** : exploration et test d'exécution de tous les tools (locaux + MCP)

### Workspaces
- **Entités nommées** = dossiers qui regroupent des conversations
- **WorkspaceSwitcher** dans la sidebar : changement de workspace, création avec folder browser
- Les chats **héritent automatiquement** du dossier du workspace — plus de ressaisie
- Override ponctuel du dossier possible par conversation (bouton 📁)
- Résolution : override conversation > path workspace > défaut agent > config globale
- Propagation aux tools par **ContextVar** (task-local asyncio)

### Agents
- CRUD complet : nom, description, system prompt, provider, modèle, température (vide = celle du modèle, par défaut), workspace par défaut
- **Duplication** d'agent en un clic
- Sélecteur d'agent dans le header du chat
- **Outils par agent** : `null` = tous, `[]` = aucun, `["a","b"]` = ceux-là. Sélecteur à cases à cocher groupées par source (local/MCP) dans la page Agents, repère ⚠ sur les outils soumis à approbation, tools indisponibles (serveur MCP éteint) signalés sans être effacés. Migration unique des anciens `"[]"` vers `"null"` (PRAGMA user_version)

### Sous-agents (délégation)
- Outil **`delegate(task, context)`** : l'agent parent confie une sous-tâche à un sous-agent autonome
- Le runner **intercepte** l'appel et lance une boucle agent **récursive** (`run_agent_stream` avec `depth+1`)
- **Events imbriqués streamés en direct** : `subagent_start` / `subagent_event` / `subagent_end` (avec `duration_ms`)
- Sous-agent en **lecture seule** (`read_file`, `list_files`, `calculate`…) — pas de bash/écriture
- **Profondeur limitée** (`MAX_DEPTH = 1`) : un sous-agent ne peut pas déléguer à son tour
- Frontend : composant **SubagentPart** (pattern AI Elements) — ligne repliable « Ran sub-agent » + durée, tâche, **trace imbriquée récursive** (réutilise `PartsTrace`), résultat
- Le résultat est réinjecté dans la conversation parente (ToolMessage) et persisté

### Mémoire / RAG
- **ChromaDB** + embeddings Ollama
- Ajout de texte, **upload de fichiers** (découpage en chunks avec recouvrement)
- **Recherche sémantique** dans la page Memory
- **Intégration au chat** : retrieval top-3 avant chaque réponse, injection dans le system prompt
- **Sources affichées** dans la trace (« Consulted N sources », collapsible, avec scores)
- Toggle **RAG** on/off dans la barre d'input

### MCP (Model Context Protocol)
- **Serveur SQLite explorer** in-process : `list_databases`, `database_info`, `list_tables`, `describe_table`, `sample_rows`, `query` (read-only, SELECT uniquement)
- Accès aux DB du **workspace** de la conversation + `backend/data/`
- **Serveurs externes** via `mcp_servers.json` : stdio (`npx`, `uvx`…) ou HTTP
- Conversion via l'API officielle `langchain.mcp.as_langchain_tool`
- Connexions externes gardées ouvertes, fermeture propre au shutdown, erreur isolée par serveur

### Interface (shadcn/ui + AI Elements)
- **Sidebar** shadcn : repliable en icônes, Ctrl+B, rail, état persisté (cookie), tooltips
- **Trace chronologique** des events : raisonnement → outils → raisonnement → réponse (parts ordonnées persistées en DB)
- **ChainOfThought / Reasoning / Tool** : composants composés sur `Trace` et `CodeBlock`
- **ModelSelector** dans la barre d'input (par défaut : le modèle de l'agent)
- **FolderBrowser** : navigation dans l'arborescence (limitée au home) pour choisir un dossier

---

## Structure du projet

```
diy_agent/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI + lifespan (DB, MCP)
│   │   ├── api/
│   │   │   ├── chat.py          # SSE streaming, conversations, approvals
│   │   │   ├── agents.py        # CRUD agents + duplication
│   │   │   ├── workspaces.py    # CRUD workspaces
│   │   │   ├── tools.py         # liste / exécution tools
│   │   │   ├── memory.py        # RAG (add, upload, search, documents)
│   │   │   ├── models.py        # modèles + settings (GET/PUT)
│   │   │   └── files.py         # browse filesystem (folder picker)
│   │   ├── agents/
│   │   │   ├── runner.py        # boucle agent + streaming natif
│   │   │   ├── parts.py         # trace ordonnée et historique LLM
│   │   │   └── think.py         # découpage des balises <think>
│   │   ├── llm/factory.py       # création modèles chat / embeddings
│   │   ├── tools/
│   │   │   ├── registry.py      # registre tools + execute_tool
│   │   │   ├── calculator.py    # évaluation arithmétique sans eval
│   │   │   ├── sandbox_exec.py  # isolation de bash (Landlock + seccomp)
│   │   │   ├── workspace.py     # chemins du workspace (ContextVar)
│   │   │   ├── approval.py      # système d'approbation
│   │   │   └── mcp_client.py    # connexion serveurs MCP
│   │   ├── mcp_servers/
│   │   │   └── sqlite_explorer.py
│   │   ├── rag/engine.py        # ChromaDB
│   │   ├── db/database.py       # modèles SQLAlchemy
│   │   └── core/config.py       # settings (pydantic)
│   ├── tests/                   # python -m unittest
│   ├── mcp_servers.json         # serveurs MCP externes
│   ├── .env                     # configuration
│   ├── data/                    # DIY_agent.db, sandbox.db, chroma/
│   └── workspace/               # workspace par défaut
├── frontend/
│   └── src/
│       ├── pages/               # Chat, Agents, Tools, Memory, Settings
│       ├── hooks/use-chat.ts    # conversation affichée et stream
│       ├── components/
│       │   ├── chat/            # liste, messages, saisie, dossier
│       │   ├── Layout.tsx       # Sidebar shadcn
│       │   ├── workspace-switcher.tsx
│       │   ├── folder-browser.tsx
│       │   ├── ui/              # composants shadcn
│       │   └── ai-elements/     # parts, markdown, model-selector…
│       └── lib/                 # api.ts, workspace-context.tsx
├── samples/guide-agents-ia.md   # document de test RAG
├── start.sh
└── README.md
```

---

## Installation

### Prérequis

- Python 3.10+
- Linux 5.13+ sur x86_64 ou aarch64 (nécessaire à l'outil `bash`)
- Node.js 18+
- [Ollama](https://ollama.com/) installé et démarré

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # puis éditer .env
```

### Frontend

```bash
cd frontend
npm install
```

### Ollama

```bash
ollama serve
ollama pull lfm3:fast              # modèle léger de test (~1.1 GB)
ollama pull embeddinggemma         # embeddings pour le RAG
```

> **Contrainte machine : pas de GPU.** Pour les tests, utiliser uniquement `lfm3:fast`. Ne pas tester avec les gros modèles (qwen3:8b, gemma4:26b…) — trop lents sans GPU.

---

## Configuration (`backend/.env`)

```env
# Provider par défaut : "ollama" ou "mistral"
LLM_PROVIDER=ollama

# Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=lfm3:fast
OLLAMA_EMBED_MODEL=embeddinggemma:latest

# Mistral (optionnel)
MISTRAL_API_KEY=
MISTRAL_MODEL=mistral-small-latest
MISTRAL_EMBED_MODEL=mistral-embed

# Workspace par défaut (dossier accessible aux tools bash/fichiers)
WORKSPACE_DIR=./workspace
```

Les settings sont aussi modifiables **à chaud** via la page Settings (endpoint `PUT /api/settings`, persistance dans `.env`).

---

## Démarrage

```bash
./start.sh
```

Ou manuellement :

```bash
# Terminal 1 — backend
cd backend && source venv/bin/activate
uvicorn app.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend && npm run dev
```

- **Frontend** : http://localhost:5173
- **API Docs** : http://localhost:8000/docs
- **Health** : http://localhost:8000/api/health

---

## Serveurs MCP externes

Éditer `backend/mcp_servers.json` :

```json
{
  "mcpServers": {
    "filesystem": {
      "enabled": true,
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/chemin"]
    },
    "fetch": {
      "enabled": true,
      "command": "uvx",
      "args": ["mcp-server-fetch"]
    },
    "mon-api": {
      "enabled": true,
      "url": "http://localhost:3000/mcp"
    }
  }
}
```

Redémarrer le backend. Chaque serveur est connecté indépendamment (une panne n'affecte pas les autres).

---

## API principale

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/chat/stream` | POST | Chat SSE (tokens, reasoning, tools, sources, approvals) |
| `/api/chat/` | POST | Chat non-streaming |
| `/api/chat/conversations` | GET | Liste (filtre `?workspace_id=`) |
| `/api/chat/conversations/{id}` | GET/PATCH/DELETE | Détail / update / suppression |
| `/api/chat/approve/{id}` | POST | Approuver/refuser un tool |
| `/api/agents/` | GET/POST | Liste / création agents |
| `/api/agents/{id}/duplicate` | POST | Dupliquer un agent |
| `/api/workspaces/` | GET/POST | Liste / création workspaces |
| `/api/tools/` | GET | Tous les tools (locaux + MCP) |
| `/api/tools/execute` | POST | Exécuter un tool |
| `/api/memory/add` · `/upload` · `/search` | POST | RAG |
| `/api/models` · `/api/settings` | GET/PUT | Modèles et configuration |
| `/api/files/browse` | GET | Navigation dossiers (home) |

---

## Sécurité & limites connues

Prévu pour un usage **local et mono-utilisateur** : l'API n'a pas d'authentification.

- **API** : seuls les `Host` de `ALLOWED_HOSTS` sont acceptés (DNS rebinding) et les écritures venant d'un autre site sont refusées (CSRF). N'exposez pas le port sur le réseau.
- **`bash`** : confiné par Landlock et seccomp (`tools/sandbox_exec.py`). Lecture des dossiers système (`/usr`, `/etc`, `/proc`…), écriture dans le workspace et un dossier temporaire, aucun accès au home, aucun réseau. Si l'isolation est impossible, la commande n'est pas exécutée.
  - `SANDBOX_ALLOW_NETWORK=true` rétablit le réseau (les sockets Unix, dont Docker, restent interdits).
  - Ce n'est pas un conteneur : `/proc` reste lisible, sans limite de mémoire ni de CPU. Les outils installés dans le home (nvm, pyenv…) sont inaccessibles.
- **Workspace** : tout dossier choisi devient lisible et modifiable par l'agent. Ne choisissez pas votre home entier.
- **SQLite** : limité au workspace et à `backend/data/` (qui contient les conversations).
- **MCP externes** : ils ne sont pas isolés ; chaque appel demande une approbation.
- **Images Markdown** : jamais chargées (fuite de données par URL).
- **RAG** : les documents importés peuvent contenir des instructions malveillantes. Lisez ce que vous approuvez.
- `langchain.mcp` est en **beta** (warning silencé dans le code).

---

## Tests & données de démo

```bash
cd backend && venv/bin/python -m unittest
```

- `backend/data/sandbox.db` : mini-blog (authors, posts, tags, comments) pour tester le MCP SQLite
- `backend/workspace/` : `notes.md`, `projects/hello.py`, `projet.db`
- `samples/guide-agents-ia.md` : long document (~15k caractères, 19 chunks) pour tester le RAG

Questions à poser à l'agent pour tester :
- *« Quelles bases de données sont disponibles ? »*
- *« Liste les fichiers du workspace »*
- *« Crée un fichier todo.md »* (→ approbation)
- *« Selon ma base de connaissances, c'est quoi le MCP ? »* (→ RAG + sources)
