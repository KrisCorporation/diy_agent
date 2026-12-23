"""RAG Engine using ChromaDB."""

from pathlib import Path
from typing import Optional

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import get_settings
from app.llm.factory import create_embeddings


class RAGEngine:
    """RAG engine for document storage and retrieval."""

    def __init__(self, collection_name: str = "default"):
        settings = get_settings()
        self.collection_name = collection_name
        self.persist_directory = settings.chroma_persist_directory

        # Ensure directory exists
        Path(self.persist_directory).mkdir(parents=True, exist_ok=True)

        self.embeddings = create_embeddings()
        self.vectorstore: Optional[Chroma] = None
        self._init_vectorstore()

        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
        )

    def _init_vectorstore(self) -> None:
        """Initialize or load the vector store."""
        self.vectorstore = Chroma(
            collection_name=self.collection_name,
            embedding_function=self.embeddings,
            persist_directory=self.persist_directory,
        )

    def add_documents(self, documents: list[Document]) -> int:
        """Add documents to the vector store."""
        splits = self.text_splitter.split_documents(documents)
        if splits:
            self.vectorstore.add_documents(splits)
        return len(splits)

    def add_text(self, text: str, metadata: dict | None = None) -> int:
        """Add raw text to the vector store."""
        doc = Document(page_content=text, metadata=metadata or {})
        return self.add_documents([doc])

    def search(self, query: str, k: int = 3) -> list[Document]:
        """Search for similar documents."""
        if not self.vectorstore:
            return []
        return self.vectorstore.similarity_search(query, k=k)

    def search_with_score(self, query: str, k: int = 3) -> list[tuple[Document, float]]:
        """Search with relevance scores."""
        if not self.vectorstore:
            return []
        return self.vectorstore.similarity_search_with_score(query, k=k)

    def list_documents(self) -> list[dict]:
        """List all documents in the collection."""
        if not self.vectorstore:
            return []

        # Get all documents from the collection
        collection = self.vectorstore._collection
        results = collection.get(include=["documents", "metadatas"])

        documents = []
        metadatas = results.get("metadatas") or []
        for i, doc in enumerate(results.get("documents", [])):
            documents.append({
                "id": results["ids"][i],
                "content": doc[:200] + "..." if len(doc) > 200 else doc,
                "metadata": metadatas[i] if i < len(metadatas) and metadatas[i] else {},
            })
        return documents

    def delete_collection(self) -> None:
        """Delete the entire collection."""
        if self.vectorstore:
            self.vectorstore.delete_collection()
            self._init_vectorstore()


# One engine per collection and embedding configuration, so that changing the
# model in Settings takes effect without a restart
_engines: dict[tuple[str, ...], RAGEngine] = {}


def get_rag_engine(collection_name: str = "default") -> RAGEngine:
    """Get or create the RAG engine for a collection."""
    settings = get_settings()
    key = (
        collection_name,
        settings.llm_provider,
        settings.active_embed_model,
        settings.ollama_base_url,
    )
    if key not in _engines:
        _engines[key] = RAGEngine(collection_name)
    return _engines[key]
