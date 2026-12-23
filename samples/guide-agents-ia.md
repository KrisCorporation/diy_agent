# Guide Complet de l'Architecture des Agents IA

*Document de test pour l'import de fichiers dans le système RAG — Version 2026.1*

---

## Table des Matières

1. [Introduction aux Agents Autonomes](#introduction)
2. [Architecture LangGraph](#langgraph)
3. [Les Modèles de Langage Locaux](#llm-local)
4. [Protocole MCP et Outils](#mcp)
5. [Retrieval-Augmented Generation](#rag)
6. [Sécurité et Approbations](#securite)
7. [Bases de Données SQLite](#sqlite)
8. [Interface Utilisateur](#interface)
9. [Deployment et Production](#deployment)
10. [Annexes](#annexes)

---

## 1. Introduction aux Agents Autonomes {#introduction}

Les agents IA autonomes représentent une évolution majeure par rapport aux chatbots traditionnels. Là où un chatbot se contente de répondre à des questions, un agent **agit** : il utilise des outils, prend des décisions, et exécute des tâches complexes de manière autonome.

### Caractéristiques fondamentales

Un agent autonome se distingue par plusieurs propriétés essentielles :

- **Autonomie** : capacité à opérer sans intervention humaine constante
- **Réactivité** : perception de l'environnement et adaptation en temps réel
- **Proactivité** : capacité à initier des actions pour atteindre des objectifs
- **Persistance** : maintien d'un état à travers plusieurs interactions

### Niveaux d'autonomie

| Niveau | Description | Exemple |
|--------|-------------|---------|
| 0 | Pas d'autonomie | Chatbot simple question-réponse |
| 1 | Autonomie limitée | Agent avec outils prédéfinis |
| 2 | Autonomie conditionnelle | Agent qui demande approbation |
| 3 | Haute autonomie | Agent multi-étapes indépendant |
| 4 | Autonomie totale | Agent auto-modifiant (recherche) |

### Cas d'usage typiques

Les agents autonomes excellent dans plusieurs domaines :

1. **Assistance au développement** : lecture de code, exécution de tests, correction de bugs
2. **Analyse de données** : exploration de bases, génération de rapports
3. **Automatisation de tâches** : manipulation de fichiers, appels API
4. **Recherche augmentée** : interrogation de bases de connaissances

---

## 2. Architecture LangGraph {#langgraph}

LangGraph est un framework développé par LangChain pour construire des agents sous forme de **graphes d'états**. Contrairement aux chaînes linéaires traditionnelles, LangGraph permet des workflows cycliques et conditionnels.

### Le concept de graphe d'état

Un graphe LangGraph est composé de :

- **Nodes (nœuds)** : fonctions qui traitent l'état
- **Edges (arêtes)** : transitions entre nœuds
- **State (état)** : données partagées entre les nœuds

```python
from langgraph.graph import StateGraph, END

def agent_node(state):
    # Logique de l'agent
    response = llm.invoke(state["messages"])
    return {"messages": [response]}

def tools_node(state):
    # Exécution des outils
    results = execute_tools(state["tool_calls"])
    return {"tool_results": results}

workflow = StateGraph(AgentState)
workflow.add_node("agent", agent_node)
workflow.add_node("tools", tools_node)
workflow.add_edge("agent", "tools")
workflow.add_edge("tools", "agent")
```

### Patterns de routage

LangGraph supporte plusieurs patterns de routage :

#### Routage conditionnel simple

Le routeur examine l'état et décide du prochain nœud :

```python
def router(state):
    if state.get("tool_calls"):
        return "tools"
    return "end"

workflow.add_conditional_edges("agent", router, {
    "tools": "tools",
    "end": END
})
```

#### Routage multi-agents

Pour les systèmes multi-agents, un superviseur route vers des agents spécialisés :

```python
def supervisor_router(state):
    task_type = classify_task(state["message"])
    return {
        "code": "code_agent",
        "data": "data_agent",
        "research": "research_agent",
    }[task_type]
```

### Persistance et checkpoints

LangGraph offre un système de **checkpoints** pour sauvegarder l'état :

- `MemorySaver` : persistance en mémoire (développement)
- `SqliteSaver` : persistance SQLite (production légère)
- `PostgresSaver` : persistance PostgreSQL (production)

Les checkpoints permettent de :
- Reprendre une conversation après interruption
- Implémenter du "time travel" (retour à un état passé)
- Déboguer en inspectant l'historique des états

---

## 3. Les Modèles de Langage Locaux {#llm-local}

L'exécution locale de modèles de langage offre plusieurs avantages : confidentialité, coût nul à l'usage, et absence de latence réseau.

### Ollama : le standard de facto

Ollama simplifie considérablement le déploiement de LLMs locaux :

```bash
# Installation
curl -fsSL https://ollama.com/install.sh | sh

# Téléchargement de modèles
ollama pull lfm3:fast        # 1.1 GB - rapide
ollama pull qwen3:8b         # 5.2 GB - polyvalent
ollama pull embeddinggemma   # 621 MB - embeddings

# Lister les modèles
ollama list

# Test rapide
ollama run lfm3:fast "Bonjour!"
```

### Comparatif de modèles locaux

| Modèle | Taille | RAM requise | Vitesse CPU | Usage recommandé |
|--------|--------|-------------|-------------|------------------|
| lfm3:fast | 1.1 GB | 2 GB | Très rapide | Tests, tâches simples |
| qwen3:0.6b | 400 MB | 1 GB | Rapide | Embarqué, mobile |
| qwen3:4b | 2.5 GB | 4 GB | Moyen | Usage quotidien |
| qwen3:8b | 5.2 GB | 8 GB | Lent | Tâches complexes |
| gemma4:e4b | 6.6 GB | 8 GB | Lent | Raisonnement avancé |

### Modèles avec capacity de "thinking"

Certains modèles supportent un mode de raisonnement explicite :

- **qwen3** : balises `<think>...</think>` natives
- **lfm3** : paramètre `think: true` dans l'API Ollama
- **deepseek-r1** : reasoning intégré
- **gpt-oss** : niveaux d'effort configurables

L'API Ollama expose le reasoning via le champ `reasoning_content` :

```python
response = chat(
    model="lfm3:fast",
    messages=[{"role": "user", "content": "17 * 24?"}],
    think=True,
)
print(response.message.content)           # Réponse finale
print(response.message.thinking)          # Raisonnement
```

### Embeddings pour le RAG

Les modèles d'embeddings transforment du texte en vecteurs :

| Modèle | Dimensions | Taille | Qualité |
|--------|-----------|--------|---------|
| embeddinggemma | 768 | 621 MB | Excellente |
| qwen3-embedding:0.6b | 1024 | 639 MB | Très bonne |
| nomic-embed-text | 768 | 274 MB | Bonne |
| mistral-embed | 1024 | API | Excellente |

---

## 4. Protocole MCP et Outils {#mcp}

Le **Model Context Protocol** (MCP) est un standard ouvert initié par Anthropic pour connecter des LLMs à des sources de données et des outils externes.

### Architecture MCP

MCP suit une architecture client-serveur :

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│     LLM     │────▶│ MCP Client  │────▶│ MCP Server  │
│   (Agent)   │◀────│  (Host)     │◀────│   (Outils)  │
└─────────────┘     └─────────────┘     └─────────────┘
```

### Primitives MCP

Un serveur MCP expose trois types de primitives :

1. **Tools** : fonctions exécutables par le LLM
2. **Resources** : données lisibles (fichiers, DB, APIs)
3. **Prompts** : templates de prompts réutilisables

### Exemple de serveur FastMCP

```python
from fastmcp import FastMCP

mcp = FastMCP("mon-serveur")

@mcp.tool
def lire_fichier(chemin: str) -> str:
    """Lit le contenu d'un fichier texte."""
    with open(chemin) as f:
        return f.read()

@mcp.tool
def lister_repertoire(chemin: str = ".") -> list[str]:
    """Liste les fichiers d'un répertoire."""
    import os
    return os.listdir(chemin)

if __name__ == "__main__":
    mcp.run()  # Transport stdio par défaut
```

### Transports supportés

| Transport | Usage | Avantage |
|-----------|-------|----------|
| stdio | Local, subprocess | Simple, sécurisé |
| SSE | Réseau local | Compatible ancien |
| Streamable HTTP | Réseau, cloud | Standard moderne |

### Sécurité des outils

Les outils potentiellement dangereux doivent demander **approbation** :

- Exécution de commandes shell
- Écriture de fichiers
- Appels API avec effets de bord
- Requêtes SQL en écriture

Le pattern d'approbation interrompt le flux et attend une décision humaine avant de procéder.

---

## 5. Retrieval-Augmented Generation {#rag}

Le RAG combine un moteur de recherche avec un LLM pour ancrer les réponses dans des documents réels.

### Pipeline RAG complet

```
Documents → Chunking → Embeddings → Index vectoriel
                                            │
Question → Embedding → Recherche → Top-K ───┘
                            │
                            ▼
                    LLM + Contexte → Réponse
```

### Découpage de documents (chunking)

Le chunking découpe les longs documents en passages indexables :

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,      # Caractères par chunk
    chunk_overlap=200,    # Recouvrement entre chunks
    separators=["\n\n", "\n", ". ", " "],
)

chunks = splitter.split_documents(documents)
```

### Choix de la taille de chunk

| Taille | Avantage | Inconvénient |
|--------|----------|--------------|
| 256 | Précis | Perd le contexte |
| 512 | Équilibré | Standard |
| 1024 | Contexte riche | Moins précis |
| 2048+ | Très contextuel | Dilue la pertinence |

### Bases vectorielles

Options populaires pour le stockage vectoriel :

- **ChromaDB** : simple, local, idéal pour débuter
- **Qdrant** : performant, scalable, Rust
- **pgvector** : extension PostgreSQL
- **FAISS** : Facebook, très rapide, en mémoire
- **sqlite-vec** : extension SQLite légère

### Évaluation du RAG

Métriques importantes :

1. **Recall@K** : proportion de documents pertinents dans les K résultats
2. **MRR** (Mean Reciprocal Rank) : position du premier résultat pertinent
3. **Faithfulness** : la réponse est-elle fidèle aux sources ?
4. **Answer relevance** : la réponse adresse-t-elle la question ?

---

## 6. Sécurité et Approbations {#securite}

Un agent avec accès à des outils introduit des risques de sécurité jelent.

### Principe du moindre privilège

Chaque outil ne devrait avoir que les permissions strictement nécessaires :

- Lecture seule par défaut
- Écriture seulement si nécessaire
- Pas d'accès réseau sauf explicite
- Sandbox pour l'exécution de code

### Niveaux de danger des outils

| Niveau | Exemples | Approbation |
|--------|----------|-------------|
| Sûre | Lecture, calcul, recherche | Non requise |
| Modérée | Écriture fichiers, API lecture | Recommandée |
| Élevée | Shell, SQL écriture, suppression | Requise |
| Critique | Admin système, réseau sortant | Requise + audit |

### Pattern d'approbation

```python
async def execute_with_approval(tool_name, args):
    if tool_requires_approval(tool_name):
        approval_id = create_approval(tool_name, args)
        yield {"type": "approval_request", "id": approval_id}

        approved = await wait_for_decision(approval_id, timeout=120)
        if not approved:
            return "Denied by user"

    return await execute_tool(tool_name, args)
```

### Audit et logging

Toutes les actions d'agents devraient être loggées :

- Qui (quel utilisateur/session)
- Quoi (outil, arguments)
- Quand (timestamp)
- Résultat (succès/échec)
- Approbation (qui a approuvé, quand)

---

## 7. Bases de Données SQLite {#sqlite}

SQLite est le moteur de base de données le plus déployé au monde.

### Avantages pour les agents

- **Zéro configuration** : un simple fichier
- **ACID complet** : transactions fiables
- **Portable** : copier le fichier = copier la DB
- **Rapide** : pas de serveur, accès direct

### Exploration de schémas

Requêtes utiles pour explorer une base inconnue :

```sql
-- Lister toutes les tables
SELECT name FROM sqlite_master
WHERE type='table' AND name NOT LIKE 'sqlite_%';

-- Schéma d'une table
PRAGMA table_info('ma_table');

-- Index d'une table
PRAGMA index_list('ma_table');

-- Clés étrangères
PRAGMA foreign_key_list('ma_table');

-- Nombre de lignes (approximatif, rapide)
SELECT * FROM ma_table LIMIT 1;
-- puis utiliser les statistiques
```

### Mode read-only

Pour exploration sécurisée :

```python
import sqlite3

# Connexion en lecture seule via URI
conn = sqlite3.connect(
    f"file:{path}?mode=ro",
    uri=True
)
```

### Optimisations

```sql
-- Activer WAL pour de meilleures performances
PRAGMA journal_mode=WAL;

-- Augmenter le cache
PRAGMA cache_size=-64000;  -- 64 MB

-- Analyser pour optimiser les requêtes
ANALYZE;
```

---

## 8. Interface Utilisateur {#interface}

Une bonne interface d'agent doit rendre visible ce que fait l'agent.

### Patterns d'interface agentique

Les interfaces modernes d'agents utilisent plusieurs patterns :

1. **Chain of Thought visible** : montrer le raisonnement
2. **Traces d'outils** : historique des appels d'outils
3. **Streaming** : affichage token par token
4. **Approbations inline** : demandes de confirmation dans le flux

### Composants essentiels

| Composant | Rôle |
|-----------|------|
| Message | Un tour de conversation |
| Trace | Ligne d'activité (outil, raisonnement) |
| CodeBlock | Affichage de code avec coloration |
| Confirmation | Demande d'approbation |
| ModelSelector | Choix du modèle et de l'effort |

### Accessibilité

Points d'attention :

- Navigation clavier complète
- Lecteurs d'écran (ARIA labels)
- Contraste suffisant
- Pas de dépendance à la couleur seule
- Focus visible

---

## 9. Deployment et Production {#deployment}

Passer d'un prototype à la production demande plusieurs considérations.

### Checklist de production

- [ ] Variables d'environnement sécurisées
- [ ] Logging structuré
- [ ] Gestion d'erreurs robuste
- [ ] Rate limiting
- [ ] Monitoring et alertes
- [ ] Backups des données
- [ ] Documentation à jour

### Dockerisation

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0"]
```

### Scaling horizontal

Pour monter en charge :

1. **Stateless** : externaliser les sessions (Redis)
2. **Queue** : tasks asynchrones (Celery, RQ)
3. **Load balancer** : meerdere instances backend
4. **DB managée** : PostgreSQL au lieu de SQLite

---

## 10. Annexes {#annexes}

### A. Glossaire

- **LLM** : Large Language Model
- **RAG** : Retrieval-Augmented Generation
- **MCP** : Model Context Protocol
- **SSE** : Server-Sent Events
- **Token** : unité de texte traitée par un LLM
- **Embedding** : représentation vectorielle d'un texte
- **Chunk** : fragment de document indexé

### B. Ressources

- LangChain : https://python.langchain.com
- LangGraph : https://langchain-ai.github.io/langgraph
- Ollama : https://ollama.com
- FastMCP : https://gofastmcp.com
- ChromaDB : https://www.trychroma.com
- shadcn/ui : https://ui.shadcn.com

### C. Commandes utiles

```bash
# Démarrer le backend
cd backend && source venv/bin/activate && uvicorn app.main:app --reload

# Démarrer le frontend
cd frontend && npm run dev

# Lister les modèles Ollama
ollama list

# Tester l'API
curl http://localhost:8000/api/health
```

---

*Fin du document de test — Ce fichier contient environ 15 000 caractères et devrait être découpé en une quinzaine de chunks par le système RAG.*
