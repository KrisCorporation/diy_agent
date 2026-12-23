"""Memory/RAG API endpoints."""

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel

from app.rag.engine import get_rag_engine

router = APIRouter(prefix="/api/memory", tags=["memory"])


class AddTextRequest(BaseModel):
    """Add text to memory."""

    text: str
    metadata: dict = {}
    collection: str = "default"


class SearchRequest(BaseModel):
    """Search memory."""

    query: str
    k: int = 3
    collection: str = "default"


@router.post("/add")
def add_to_memory(request: AddTextRequest):
    """Add text to the RAG memory."""
    try:
        rag = get_rag_engine(request.collection)
        count = rag.add_text(request.text, request.metadata)
        return {"success": True, "chunks_added": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload")
def upload_document(file: UploadFile = File(...), collection: str = "default"):
    """Upload a document to the RAG memory."""
    try:
        try:
            text = file.file.read().decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="Only UTF-8 text files are supported")

        rag = get_rag_engine(collection)
        count = rag.add_text(
            text,
            metadata={"filename": file.filename, "content_type": file.content_type},
        )
        return {
            "success": True,
            "filename": file.filename,
            "chunks_added": count,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search")
def search_memory(request: SearchRequest):
    """Search the RAG memory."""
    try:
        rag = get_rag_engine(request.collection)
        results = rag.search_with_score(request.query, k=request.k)
        return {
            "results": [
                {
                    "content": doc.page_content,
                    "metadata": doc.metadata,
                    "score": float(score),
                }
                for doc, score in results
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents")
def list_documents(collection: str = "default"):
    """List all documents in memory."""
    try:
        rag = get_rag_engine(collection)
        return {"documents": rag.list_documents()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/collection/{collection}")
def delete_collection(collection: str):
    """Delete a collection."""
    try:
        rag = get_rag_engine(collection)
        rag.delete_collection()
        return {"success": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
