# TODO

Ordre conseillé : 1, 2, 3. Chaque chantier est indépendant et fait l'objet d'un commit.

À la fin de chaque chantier :
- `cd backend && venv/bin/python -m unittest`
- `cd frontend && npm run build && npm run lint`
- essai dans le navigateur avec `lfm3:fast`
- mise à jour de `README.md` et `AI_CONTEXT.md`

---

## 1. Gérer la taille du contexte — ✅ FAIT

**Problème.** `_load_history` (`api/chat.py`) renvoie tout l'historique, et un résultat d'outil peut peser 20 000 caractères. Au-delà de `num_ctx`, Ollama coupe sans erreur visible. L'application ne connaît pas la limite : `lfm3:fast` déclare `num_ctx 8192` dans son Modelfile (le modèle accepte 262 144).

**Étapes**
- [x] `llm/context.py` : trouver la fenêtre effective d'un modèle. Priorité : réglage `OLLAMA_NUM_CTX` > `num_ctx` du Modelfile (`POST /api/show`) > valeur prudente (4096). Mettre en cache.
- [x] `core/config.py`, `.env.example` : `OLLAMA_NUM_CTX` (vide = celui du Modelfile).
- [x] `llm/factory.py` : passer `num_ctx` à `ChatOllama` seulement s'il est réglé.
- [x] Budget = fenêtre − réserve pour la réponse (25 %) − prompt système, contexte RAG et schémas des outils.
- [x] Couper l'historique par **tours entiers**, du plus ancien au plus récent. Ne jamais séparer un appel d'outil de son résultat.
- [x] Raccourcir d'abord les anciens résultats d'outils, avant de supprimer des tours.
- [x] Appliquer aussi la limite dans la boucle de `runner.py`, car les résultats d'outils s'accumulent pendant le tour.
- [x] Événement SSE `usage` (tokens utilisés, fenêtre), d'après `usage_metadata` renvoyé par le modèle. Avant l'appel, estimer à environ 4 caractères par token.
- [x] Interface : indicateur de remplissage dans la barre de saisie, et mention quand des messages ont été écartés.

**Terminé quand**
- [x] Tests : une longue conversation tient dans le budget, le dernier message est toujours présent, aucune paire appel/résultat n'est cassée. (13 tests unitaires + test e2e : 6 tours → 1 écarté, l'agent répond « cinq questions »)
- [x] Un message unique trop grand donne une erreur claire. (flag `oversized` → event `error` SSE)

**Validation :** `venv/bin/python -m unittest` → 30 tests OK · `npm run build` OK · lint sans erreur · test e2e runner avec `context_window=2000` : event `usage before` (dropped=1) puis `usage after` (tokens réels).

**Hors périmètre.** Résumer les anciens tours : coûteux sur CPU, à réévaluer ensuite.

---

## 2. Choisir les outils de chaque agent — ✅ FAIT

**Problème.** `agents.tools` existe en base et dans l'API, mais la page Agents ne le propose pas. Une liste vide signifie « tous les outils », donc « aucun outil » est impossible.

**Décision.** `tools: null` = tous, `[]` = aucun, `["a", "b"]` = ceux-là.

**Étapes**
- [x] `db/database.py` : convertir une seule fois les `"[]"` existants en `"null"`, avec `PRAGMA user_version` comme marqueur. Sans cela, les agents actuels perdraient tous leurs outils.
- [x] `api/agents.py` : `list[str] | None`. Pour la mise à jour, distinguer « champ absent » et `null` (`model_fields_set`). Adapter la duplication.
- [x] `api/chat.py` : retirer le `or None` de `_start_turn`.
- [x] `pages/Agents.tsx` : choix « Tous les outils » ou sélection par cases à cocher, groupées par source (local, MCP), avec un repère sur les outils soumis à approbation. (composant `ToolsField`)
- [x] Signaler les outils enregistrés mais indisponibles (serveur MCP désactivé) sans les effacer.

**Terminé quand**
- [x] Tests : les trois cas (`null`, `[]`, liste) et la conversion d'une ancienne base. (10 tests dans `test_agent_tools.py`)
- [x] Un agent limité à `read_file` ne peut pas exécuter `bash` (le runner le refuse déjà). (test `test_agent_limited_to_read_file_cannot_run_bash`)

**Validation :** 40 tests OK · build frontend OK · lint sans erreur sur les nouveaux fichiers · test API : create défaut=null, update []/liste/null, update sans tools inchangé, duplication préserve.

---

## 3. Outil `edit_file` et diff à l'approbation — ✅ FAIT

**Problème.** `write_file` réécrit tout le fichier, et l'approbation montre des arguments bruts : difficile de voir ce qui change.

**Étapes**
- [x] `tools/registry.py` : `edit_file(path, old_text, new_text)`. `old_text` doit apparaître **exactement une fois**, sinon erreur explicite.
- [x] L'ajouter aux outils soumis à approbation.
- [x] `tools/preview.py` : calculer le diff (`difflib.unified_diff`) pour `edit_file` et `write_file`, sans rien écrire. Limiter sa taille et indiquer la troncature.
- [x] `runner.py` : joindre `diff` à `approval_request`. Si la modification est impossible, renvoyer l'erreur au modèle sans demander d'approbation.
- [x] Entre l'aperçu et l'écriture, vérifier que le fichier n'a pas changé (empreinte). Sinon, refuser.
- [x] `agents/parts.py`, `lib/api.ts`, `lib/parts.ts` : transporter et enregistrer le diff.
- [x] `ai-elements/parts.tsx` : afficher le diff coloré (Shiki gère déjà `diff`) au-dessus des boutons. (composant `DiffView`)
- [x] Page Tools : `edit_file` passe par la confirmation existante. (automatique via le flag `requires_approval`)

**Terminé quand**
- [x] Tests : texte absent, texte en double, sortie du workspace, fichier modifié entre-temps, refus qui laisse le fichier intact. (16 tests dans `test_edit_file.py`, dont 3 d'intégration runner)

**Validation :** 56 tests OK · build frontend OK · e2e HTTP : `approval_request` porte le diff unifié, approve → fichier édité (« Bonjour le GIFAS »).

---

## À vérifier au passage

- [x] La température de l'agent (0.7 par défaut) remplaçait celle du Modelfile (0.1 pour `lfm3:fast`). Vide = celle du modèle, par défaut pour les nouveaux agents ; les agents existants gardent leur valeur (migration v2). Effet sur les appels d'outils non mesuré.

---

## Revue des chantiers 1 à 3 — ✅ corrigé

- [x] Diff illisible sans retour à la ligne final.
- [x] `write_file` sur un binaire ou argument mal typé : le tour s'arrêtait sur une exception.
- [x] `edit_file` convertissait un fichier CRLF en LF sans le montrer.
- [x] Une correspondance LF exacte était refusée dans un fichier à fins de ligne mixtes.
- [x] Mistral appliquait tout de même 0.7 quand « celle du modèle » était choisi.
- [x] Un résultat d'outil du tour courant était toujours réduit à 500 caractères : ni la place disponible ni un très petit budget n'étaient respectés.
- [x] Fenêtre bloquée à 4096 si Ollama était injoignable au premier appel.
- [x] La mention « tours écartés » disparaissait à la fin de la réponse.
- [x] Fenêtre « Agent » trop haute : bouton d'enregistrement hors écran.

**Validation :** 84 tests OK · build OK · lint sans erreur · essai navigateur (`lfm3:fast`, `OLLAMA_NUM_CTX=2048`, copie de la base) : création d'agent avec 2 outils, diff, approbation, fichier modifié, tours écartés affichés.

## Restant

- [ ] Liste des conversations : les titres longs sont coupés sans « … » (débordement du `ScrollArea`).
- [ ] Réponse vide du modèle : rien n'est affiché ni enregistré. Vu une fois à l'essai, cause non déterminée.
