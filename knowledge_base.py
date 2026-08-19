"""
SupportFlow AI - Knowledge base service
Was made by Oleh Datsyk

CRUD operations for knowledge articles plus the search facade used by the
workflow engine. Keeps the Chroma-backed vector index (rag.py) in sync
with the database any time an article changes.
"""
from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session
from sqlalchemy import or_

import models
import rag
from utils import sanitize_text


def _article_to_dict(article: models.KnowledgeArticle) -> Dict[str, Any]:
    return {
        "id": article.id,
        "title": article.title,
        "category": article.category,
        "content": article.content,
        "tags": article.tags,
        "enabled": article.enabled,
    }


def _reindex(db: Session) -> int:
    articles = db.query(models.KnowledgeArticle).all()
    return rag.vector_store.rebuild([_article_to_dict(a) for a in articles])


def list_articles(db: Session, query: Optional[str] = None, category: Optional[str] = None,
                   enabled_only: bool = False) -> List[models.KnowledgeArticle]:
    q = db.query(models.KnowledgeArticle)
    if enabled_only:
        q = q.filter(models.KnowledgeArticle.enabled.is_(True))
    if category:
        q = q.filter(models.KnowledgeArticle.category == category)
    if query:
        like = f"%{query.strip()}%"
        q = q.filter(or_(
            models.KnowledgeArticle.title.ilike(like),
            models.KnowledgeArticle.content.ilike(like),
            models.KnowledgeArticle.tags.ilike(like),
        ))
    return q.order_by(models.KnowledgeArticle.updated_at.desc()).all()


def get_article(db: Session, article_id: int) -> Optional[models.KnowledgeArticle]:
    return db.query(models.KnowledgeArticle).filter(models.KnowledgeArticle.id == article_id).first()


def create_article(db: Session, title: str, category: str, content: str, tags: str = "",
                    enabled: bool = True) -> models.KnowledgeArticle:
    article = models.KnowledgeArticle(
        title=sanitize_text(title, 300),
        category=sanitize_text(category, 100) or "General",
        content=sanitize_text(content, 20000),
        tags=sanitize_text(tags, 300),
        enabled=enabled,
    )
    db.add(article)
    db.commit()
    db.refresh(article)
    _reindex(db)
    return article


def update_article(db: Session, article_id: int, **fields) -> Optional[models.KnowledgeArticle]:
    article = get_article(db, article_id)
    if not article:
        return None
    if "title" in fields and fields["title"] is not None:
        article.title = sanitize_text(fields["title"], 300)
    if "category" in fields and fields["category"] is not None:
        article.category = sanitize_text(fields["category"], 100)
    if "content" in fields and fields["content"] is not None:
        article.content = sanitize_text(fields["content"], 20000)
    if "tags" in fields and fields["tags"] is not None:
        article.tags = sanitize_text(fields["tags"], 300)
    if "enabled" in fields and fields["enabled"] is not None:
        article.enabled = bool(fields["enabled"])
    db.commit()
    db.refresh(article)
    _reindex(db)
    return article


def delete_article(db: Session, article_id: int) -> bool:
    article = get_article(db, article_id)
    if not article:
        return False
    db.delete(article)
    db.commit()
    _reindex(db)
    return True


def toggle_article(db: Session, article_id: int) -> Optional[models.KnowledgeArticle]:
    article = get_article(db, article_id)
    if not article:
        return None
    article.enabled = not article.enabled
    db.commit()
    db.refresh(article)
    _reindex(db)
    return article


def rebuild_index(db: Session) -> int:
    """Public entry point used at application startup to make sure the
    vector index reflects whatever is already in the database."""
    return _reindex(db)


def search_knowledge_base(query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    """The retrieval step of the RAG pipeline: takes a natural-language
    query (typically the customer's message) and returns the most relevant
    knowledge chunks."""
    return rag.vector_store.search(query, top_k=top_k)


def build_context_block(matches: List[Dict[str, Any]]) -> str:
    """Formats retrieved chunks into the context block passed to the AI
    response-generation prompt."""
    if not matches:
        return ""
    parts = []
    for m in matches:
        parts.append(f"[{m['title']}] {m['text']}")
    return "\n\n".join(parts)
