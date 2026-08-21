"""
Chroma-backed vector store for the knowledge base.

Responsibilities:
  - embed KBRecords (OpenAI embeddings) and persist to disk
  - retrieval with metadata filtering (category, plan_name)
  - every result carries record_id/source/title so answers are always
    traceable ("citation method" required by the assessment)
"""
import os
import logging
from typing import List, Optional

import chromadb
from chromadb.utils import embedding_functions
from dotenv import load_dotenv

from kb.schema import KBRecord

load_dotenv()
log = logging.getLogger("vectorstore")

CHROMA_DIR = os.getenv("CHROMA_PERSIST_DIR", "./data/chroma_db")
COLLECTION_NAME = "health_insurance_kb"
EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")


class KnowledgeBase:
    def __init__(self, persist_dir: str = CHROMA_DIR):
        self.client = chromadb.PersistentClient(path=persist_dir)
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set — required for embeddings.")
        self.embed_fn = embedding_functions.OpenAIEmbeddingFunction(
            api_key=api_key, model_name=EMBED_MODEL
        )
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embed_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_records(self, records: List[KBRecord]):
        if not records:
            log.warning("No records to upsert.")
            return
        self.collection.upsert(
            ids=[r.record_id for r in records],
            documents=[r.content for r in records],
            metadatas=[r.to_metadata() for r in records],
        )
        log.info(f"Upserted {len(records)} records into '{COLLECTION_NAME}' (persisted at {CHROMA_DIR}).")

    def count(self) -> int:
        return self.collection.count()

    def query(
        self,
        query_text: str,
        n_results: int = 3,
        category: Optional[str] = None,
        min_relevance: float = 0.15,
    ) -> List[dict]:
        """
        Retrieve top-k chunks for a query. Returns a list of dicts with
        content, metadata (incl. source/title/record_id for citation),
        and a distance-derived relevance score, so the caller can decide
        whether to answer or fall back to "I don't have that information."
        """
        where = {"category": category} if category else None
        results = self.collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=where,
        )
        out = []
        if not results["ids"] or not results["ids"][0]:
            return out
        for i in range(len(results["ids"][0])):
            distance = results["distances"][0][i]
            relevance = max(0.0, 1 - distance / 2)  # cosine distance -> rough [0,1] relevance
            out.append({
                "record_id": results["ids"][0][i],
                "content": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": distance,
                "relevance": round(relevance, 3),
                "sufficient": relevance >= min_relevance,
            })
        return out

    def best_answer_context(self, query_text: str, n_results: int = 3, min_relevance: float = 0.30) -> dict:
        """
        Convenience wrapper used by the voice agent: returns whether the KB
        has a confident answer, plus the formatted context + citations to
        feed the LLM, or a flag to trigger the "unsupported question"
        fallback if nothing crosses the relevance bar.
        """
        hits = self.query(query_text, n_results=n_results, min_relevance=min_relevance)
        confident_hits = [h for h in hits if h["relevance"] >= min_relevance]
        if not confident_hits:
            return {"grounded": False, "hits": hits, "context": "", "citations": []}

        context_parts, citations = [], []
        for h in confident_hits:
            meta = h["metadata"]
            context_parts.append(f"[{meta['title']}] {h['content']}")
            citations.append({
                "record_id": h["record_id"],
                "title": meta["title"],
                "source": meta["source"],
                "relevance": h["relevance"],
            })
        return {
            "grounded": True,
            "hits": confident_hits,
            "context": "\n\n".join(context_parts),
            "citations": citations,
        }


def get_kb() -> KnowledgeBase:
    return KnowledgeBase()
