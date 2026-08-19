"""
SupportFlow AI - FastAPI application
Was made by Oleh Datsyk

Wires together the database, workflow engine, knowledge base, and AI
provider layer behind a REST API, and serves the single-page frontend.
Route handlers stay thin: all real logic lives in ticket_service.py,
knowledge_base.py, workflow.py, and analytics.py.
"""
import logging
from datetime import date
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

import config
import database
import models
import seed_data
import ticket_service
import knowledge_base as kb_service
import analytics as analytics_service
import workflow
from ai_providers import ai_manager
from schemas import (
    TicketCreateRequest, TicketUpdateRequest, AgentResponseRequest,
    InternalNoteRequest, KnowledgeArticleRequest, SettingsUpdateRequest,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("supportflow")

app = FastAPI(title=config.APP_NAME, description=config.APP_TAGLINE)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.ALLOWED_ORIGINS] if config.ALLOWED_ORIGINS != "*" else ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
def on_startup():
    database.init_db()
    with database.session_scope() as db:
        seed_data.run_all_seeds(db)
    logger.info("%s started. Configured AI providers: %s", config.APP_NAME, ai_manager.configured_keys() or "none")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Never leak stack traces or internal details to the client.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected server error occurred."})


# --------------------------------------------------------------------------
# Serialization helpers
# --------------------------------------------------------------------------
def _customer_dict(customer: Optional[models.Customer]):
    if not customer:
        return None
    return {"id": customer.id, "name": customer.name, "email": customer.email}


def _agent_dict(agent: Optional[models.SupportAgent]):
    if not agent:
        return None
    return {"id": agent.id, "name": agent.name, "email": agent.email, "role": agent.role}


def ticket_to_dict(ticket: models.Ticket, detailed: bool = False) -> dict:
    data = {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "customer": _customer_dict(ticket.customer),
        "subject": ticket.subject,
        "message": ticket.message,
        "category": ticket.category,
        "intent": ticket.intent,
        "sentiment": ticket.sentiment,
        "sentiment_explanation": ticket.sentiment_explanation,
        "priority": ticket.priority,
        "status": ticket.status,
        "decision": ticket.decision,
        "confidence_score": ticket.confidence_score,
        "requires_human_review": ticket.requires_human_review,
        "escalation_reason": ticket.escalation_reason,
        "ai_provider": ticket.ai_provider,
        "assigned_agent": _agent_dict(ticket.assigned_agent),
        "source": ticket.source,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    }
    if detailed:
        data.update({
            "extracted_info": ticket.extracted_info,
            "kb_matches": ticket.kb_matches,
            "ai_response": ticket.ai_response,
            "human_response": ticket.human_response,
            "final_response": ticket.final_response,
        })
    return data


def article_to_dict(article: models.KnowledgeArticle) -> dict:
    return {
        "id": article.id,
        "title": article.title,
        "category": article.category,
        "content": article.content,
        "tags": article.tags,
        "enabled": article.enabled,
        "created_at": article.created_at.isoformat() if article.created_at else None,
        "updated_at": article.updated_at.isoformat() if article.updated_at else None,
    }


def note_to_dict(note: models.InternalNote) -> dict:
    return {
        "id": note.id,
        "ticket_id": note.ticket_id,
        "agent_id": note.agent_id,
        "note": note.note,
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


def message_to_dict(message: models.Message) -> dict:
    return {
        "id": message.id,
        "sender": message.sender,
        "content": message.content,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }


def workflow_run_to_dict(run: models.WorkflowRun) -> dict:
    return {
        "id": run.id,
        "ticket_id": run.ticket_id,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "status": run.status,
        "final_decision": run.final_decision,
        "confidence_score": run.confidence_score,
        "escalation_reason": run.escalation_reason,
        "steps": run.steps,
        "error": run.error,
    }


# --------------------------------------------------------------------------
# Frontend + health
# --------------------------------------------------------------------------
@app.get("/")
def serve_index(request: Request):
    return templates.TemplateResponse(request, "index.html", {
        "app_name": config.APP_NAME, "app_tagline": config.APP_TAGLINE,
        "app_author": config.APP_AUTHOR,
    })


@app.get("/api/health")
def health_check():
    return {"status": "healthy"}


# --------------------------------------------------------------------------
# Tickets
# --------------------------------------------------------------------------
@app.post("/api/tickets")
def create_ticket(payload: TicketCreateRequest, db: Session = Depends(database.get_db)):
    ticket = ticket_service.create_ticket(
        db, subject=payload.subject, message=payload.message,
        customer_name=payload.customer_name, customer_email=payload.customer_email,
        source=payload.source,
    )
    result = workflow.run_workflow(db, ticket, provider_mode=payload.provider_mode)
    db.refresh(ticket)
    return {"ticket": ticket_to_dict(ticket, detailed=True), "workflow": result}


@app.get("/api/tickets")
def list_tickets(
    status: Optional[str] = None, priority: Optional[str] = None, category: Optional[str] = None,
    sentiment: Optional[str] = None, assigned_agent_id: Optional[int] = None,
    date_from: Optional[date] = None, date_to: Optional[date] = None,
    search: Optional[str] = None, limit: int = Query(50, le=200), offset: int = 0,
    db: Session = Depends(database.get_db),
):
    result = ticket_service.list_tickets(
        db, status=status, priority=priority, category=category, sentiment=sentiment,
        assigned_agent_id=assigned_agent_id, date_from=date_from, date_to=date_to,
        search=search, limit=limit, offset=offset,
    )
    return {"total": result["total"], "tickets": [ticket_to_dict(t) for t in result["tickets"]]}


@app.get("/api/tickets/human-review")
def get_human_review_queue(db: Session = Depends(database.get_db)):
    tickets = ticket_service.human_review_queue(db)
    return {"total": len(tickets), "tickets": [ticket_to_dict(t, detailed=True) for t in tickets]}


@app.get("/api/tickets/{ticket_id}")
def get_ticket(ticket_id: int, db: Session = Depends(database.get_db)):
    ticket = ticket_service.get_ticket(db, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return {
        "ticket": ticket_to_dict(ticket, detailed=True),
        "messages": [message_to_dict(m) for m in ticket_service.list_messages(db, ticket_id)],
        "notes": [note_to_dict(n) for n in ticket_service.list_notes(db, ticket_id)],
    }


@app.patch("/api/tickets/{ticket_id}")
def patch_ticket(ticket_id: int, payload: TicketUpdateRequest, db: Session = Depends(database.get_db)):
    ticket = ticket_service.update_ticket(db, ticket_id, **payload.model_dump(exclude_none=True))
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return {"ticket": ticket_to_dict(ticket, detailed=True)}


@app.post("/api/tickets/{ticket_id}/reprocess")
def reprocess_ticket(ticket_id: int, provider_mode: str = "auto", db: Session = Depends(database.get_db)):
    ticket = ticket_service.get_ticket(db, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    result = workflow.run_workflow(db, ticket, provider_mode=provider_mode)
    db.refresh(ticket)
    return {"ticket": ticket_to_dict(ticket, detailed=True), "workflow": result}


@app.get("/api/tickets/{ticket_id}/workflow")
def get_ticket_workflow(ticket_id: int, db: Session = Depends(database.get_db)):
    ticket = ticket_service.get_ticket(db, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    runs = (
        db.query(models.WorkflowRun)
        .filter(models.WorkflowRun.ticket_id == ticket_id)
        .order_by(models.WorkflowRun.started_at.desc())
        .all()
    )
    return {"runs": [workflow_run_to_dict(r) for r in runs]}


@app.post("/api/tickets/{ticket_id}/respond")
def respond_to_ticket(ticket_id: int, payload: AgentResponseRequest, db: Session = Depends(database.get_db)):
    if payload.action != "approve" and not (payload.response_text and payload.response_text.strip()):
        raise HTTPException(status_code=400, detail="response_text is required for this action.")
    ticket = ticket_service.record_agent_response(
        db, ticket_id, action=payload.action, response_text=payload.response_text, agent_id=payload.agent_id,
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found or no response available to send.")
    return {"ticket": ticket_to_dict(ticket, detailed=True)}


@app.post("/api/tickets/{ticket_id}/reopen")
def reopen_ticket(ticket_id: int, db: Session = Depends(database.get_db)):
    ticket = ticket_service.reopen_ticket(db, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return {"ticket": ticket_to_dict(ticket, detailed=True)}


@app.post("/api/tickets/{ticket_id}/close")
def close_ticket(ticket_id: int, db: Session = Depends(database.get_db)):
    ticket = ticket_service.close_ticket(db, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return {"ticket": ticket_to_dict(ticket, detailed=True)}


@app.post("/api/tickets/{ticket_id}/notes")
def add_note(ticket_id: int, payload: InternalNoteRequest, db: Session = Depends(database.get_db)):
    note = ticket_service.add_internal_note(db, ticket_id, note=payload.note, agent_id=payload.agent_id)
    if not note:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return {"note": note_to_dict(note)}


@app.get("/api/tickets/{ticket_id}/notes")
def get_notes(ticket_id: int, db: Session = Depends(database.get_db)):
    return {"notes": [note_to_dict(n) for n in ticket_service.list_notes(db, ticket_id)]}


# --------------------------------------------------------------------------
# Knowledge base
# --------------------------------------------------------------------------
@app.get("/api/knowledge-base")
def list_knowledge_articles(q: Optional[str] = None, category: Optional[str] = None,
                             enabled_only: bool = False, db: Session = Depends(database.get_db)):
    articles = kb_service.list_articles(db, query=q, category=category, enabled_only=enabled_only)
    return {"articles": [article_to_dict(a) for a in articles]}


@app.post("/api/knowledge-base")
def create_knowledge_article(payload: KnowledgeArticleRequest, db: Session = Depends(database.get_db)):
    article = kb_service.create_article(
        db, title=payload.title, category=payload.category, content=payload.content,
        tags=payload.tags, enabled=payload.enabled,
    )
    return {"article": article_to_dict(article)}


@app.get("/api/knowledge-base/{article_id}")
def get_knowledge_article(article_id: int, db: Session = Depends(database.get_db)):
    article = kb_service.get_article(db, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found.")
    return {"article": article_to_dict(article)}


@app.put("/api/knowledge-base/{article_id}")
def update_knowledge_article(article_id: int, payload: KnowledgeArticleRequest, db: Session = Depends(database.get_db)):
    article = kb_service.update_article(
        db, article_id, title=payload.title, category=payload.category,
        content=payload.content, tags=payload.tags, enabled=payload.enabled,
    )
    if not article:
        raise HTTPException(status_code=404, detail="Article not found.")
    return {"article": article_to_dict(article)}


@app.delete("/api/knowledge-base/{article_id}")
def delete_knowledge_article(article_id: int, db: Session = Depends(database.get_db)):
    ok = kb_service.delete_article(db, article_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Article not found.")
    return {"deleted": True}


@app.patch("/api/knowledge-base/{article_id}/toggle")
def toggle_knowledge_article(article_id: int, db: Session = Depends(database.get_db)):
    article = kb_service.toggle_article(db, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found.")
    return {"article": article_to_dict(article)}


# --------------------------------------------------------------------------
# Analytics
# --------------------------------------------------------------------------
@app.get("/api/analytics/summary")
def get_analytics_summary(db: Session = Depends(database.get_db)):
    return analytics_service.summary(db)


@app.get("/api/analytics/charts")
def get_analytics_charts(db: Session = Depends(database.get_db)):
    return analytics_service.charts(db)


# --------------------------------------------------------------------------
# AI providers
# --------------------------------------------------------------------------
@app.get("/api/providers/status")
def get_provider_status():
    return {"providers": ai_manager.provider_status(), "fallback_order": config.DEFAULT_PROVIDER_ORDER}


@app.get("/api/providers/logs")
def get_provider_logs(limit: int = Query(50, le=200), db: Session = Depends(database.get_db)):
    logs = (
        db.query(models.AIProviderLog)
        .order_by(models.AIProviderLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return {"logs": [
        {
            "id": l.id, "ticket_id": l.ticket_id, "provider": l.provider, "operation": l.operation,
            "status": l.status, "latency_ms": l.latency_ms, "error_message": l.error_message,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        } for l in logs
    ]}


# --------------------------------------------------------------------------
# Agents
# --------------------------------------------------------------------------
@app.get("/api/agents")
def get_agents(db: Session = Depends(database.get_db)):
    return {"agents": [_agent_dict(a) for a in ticket_service.list_agents(db)]}


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
@app.get("/api/settings")
def get_settings(db: Session = Depends(database.get_db)):
    settings = ticket_service.get_all_settings(db)
    return {
        "auto_resolve_threshold": float(settings.get("auto_resolve_threshold", config.DEFAULT_AUTO_RESOLVE_THRESHOLD)),
        "human_review_threshold": float(settings.get("human_review_threshold", config.DEFAULT_HUMAN_REVIEW_THRESHOLD)),
        "default_provider_mode": settings.get("default_provider_mode", "auto"),
        "provider_status": ai_manager.provider_status(),
        "fallback_order": config.DEFAULT_PROVIDER_ORDER,
    }


@app.put("/api/settings")
def update_settings(payload: SettingsUpdateRequest, db: Session = Depends(database.get_db)):
    if payload.auto_resolve_threshold is not None:
        if payload.human_review_threshold is not None and payload.auto_resolve_threshold <= payload.human_review_threshold:
            raise HTTPException(status_code=400, detail="Auto-resolve threshold must be greater than the human-review threshold.")
        ticket_service.set_setting(db, "auto_resolve_threshold", str(payload.auto_resolve_threshold))
    if payload.human_review_threshold is not None:
        ticket_service.set_setting(db, "human_review_threshold", str(payload.human_review_threshold))
    if payload.default_provider_mode is not None:
        ticket_service.set_setting(db, "default_provider_mode", payload.default_provider_mode)
    return get_settings(db)


# --------------------------------------------------------------------------
# Local dev entrypoint. In production, Render runs:
#   uvicorn app:app --host 0.0.0.0 --port $PORT
# --------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
