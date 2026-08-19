"""
SupportFlow AI - Lightweight RAG (Retrieval Augmented Generation) system
Was made by Oleh Datsyk

Pipeline: Knowledge Base -> Document chunks -> Embeddings -> Vector search
(Chroma) -> Relevant context -> AI response.

Embeddings are produced locally with a TF-IDF vectorizer (scikit-learn) so
the whole pipeline runs fully offline with no external embedding API and
no large model download -- a deliberate "lightweight" choice for a
portfolio project that must start up quickly on any machine. Chroma is
used as the vector store exactly as it would be with any other embedding
backend; VectorStore is written against a small internal interface so the
embedding function (and even the vector database itself) can be swapped
out later without touching the rest of the app.
"""
import re
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional

import chromadb
from sklearn.feature_extraction.text import TfidfVectorizer

import config

CHROMA_DIR = config.DATA_DIR / "chroma"
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
COLLECTION_NAME = "knowledge_base"

CHUNK_SIZE = 600          # characters per chunk
CHUNK_OVERLAP = 100       # characters of overlap between consecutive chunks
MAX_TFIDF_FEATURES = 2048


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Simple, dependency-free sliding-window chunker that tries to break
    on paragraph/sentence boundaries where possible."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        # Try to end on a sentence boundary within the last 20% of the window.
        window_start = start + int(chunk_size * 0.8)
        boundary = text.rfind(". ", window_start, end)
        if boundary != -1 and boundary > start:
            end = boundary + 1
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


class VectorStore:
    """Wraps a Chroma persistent collection. All embeddings are computed by
    a TF-IDF vectorizer fit on the current knowledge-base corpus, then
    passed into Chroma explicitly (`embeddings=...`) instead of relying on
    Chroma's default embedding function. Swapping to a different embedding
    model/provider, or a different vector database entirely, only requires
    changing this class."""

    def __init__(self):
        self._lock = threading.Lock()
        self._client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
        )
        self._vectorizer: Optional[TfidfVectorizer] = None

    # -- indexing -----------------------------------------------------
    def rebuild(self, articles: List[Dict[str, Any]]) -> int:
        """Re-chunks and re-indexes every enabled knowledge article. Called
        whenever an article is created, updated, deleted, or (en/dis)abled
        so the index always reflects current content. Returns the number of
        chunks indexed."""
        with self._lock:
            # Drop and recreate the collection rather than clearing its
            # contents in place: the TF-IDF vocabulary (and therefore the
            # embedding dimensionality) can change from one rebuild to the
            # next as knowledge-base content changes, and Chroma collections
            # are pinned to a fixed embedding dimension after first use.
            try:
                self._client.delete_collection(COLLECTION_NAME)
            except Exception:
                pass
            self._collection = self._client.get_or_create_collection(
                name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
            )

            documents, metadatas, ids = [], [], []
            for article in articles:
                if not article.get("enabled", True):
                    continue
                chunks = chunk_text(article["content"])
                for i, chunk in enumerate(chunks):
                    documents.append(chunk)
                    metadatas.append({
                        "article_id": article["id"],
                        "title": article["title"],
                        "category": article.get("category", "General"),
                        "chunk_index": i,
                    })
                    ids.append(f"article-{article['id']}-chunk-{i}")

            if not documents:
                self._vectorizer = None
                return 0

            self._vectorizer = TfidfVectorizer(max_features=MAX_TFIDF_FEATURES, stop_words="english")
            matrix = self._vectorizer.fit_transform(documents)
            embeddings = matrix.toarray().tolist()

            self._collection.add(
                ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings
            )
            return len(documents)

    # -- retrieval ------------------------------------------------------
    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Returns up to top_k relevant chunks as
        [{article_id, title, category, text, score}], best match first.
        Score is a 0-100 similarity-derived confidence value."""
        with self._lock:
            if self._vectorizer is None or self._collection.count() == 0:
                return []
            try:
                query_vec = self._vectorizer.transform([query]).toarray().tolist()
            except Exception:
                return []

            n_results = min(top_k, self._collection.count())
            if n_results <= 0:
                return []

            results = self._collection.query(query_embeddings=query_vec, n_results=n_results)

        matches = []
        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for doc_id, doc, meta, distance in zip(ids, docs, metas, distances):
            # Cosine distance -> similarity -> 0-100 score.
            similarity = max(0.0, 1.0 - distance)
            matches.append({
                "chunk_id": doc_id,
                "article_id": meta.get("article_id"),
                "title": meta.get("title"),
                "category": meta.get("category"),
                "text": doc,
                "score": round(similarity * 100, 1),
            })
        return matches


vector_store = VectorStore()
