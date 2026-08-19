"""
SupportFlow AI - Analytics
Was made by Oleh Datsyk

All dashboard/analytics numbers are computed live from the database --
nothing here is hardcoded or simulated. Every figure reflects tickets that
have actually gone through the workflow engine.
"""
from datetime import datetime
from typing import Dict, Any, List

from sqlalchemy.orm import Session
from sqlalchemy import func

import models


def summary(db: Session) -> Dict[str, Any]:
    total_tickets = db.query(func.count(models.Ticket.id)).scalar() or 0
    resolved = db.query(func.count(models.Ticket.id)).filter(
        models.Ticket.status.in_(["Resolved", "Closed"])
    ).scalar() or 0
    human_review = db.query(func.count(models.Ticket.id)).filter(
        models.Ticket.status == "Waiting for Human"
    ).scalar() or 0
    critical = db.query(func.count(models.Ticket.id)).filter(
        models.Ticket.priority == "Critical"
    ).scalar() or 0
    open_tickets = total_tickets - resolved

    auto_resolved = db.query(func.count(models.Ticket.id)).filter(
        models.Ticket.decision == "AUTO_RESOLVE"
    ).scalar() or 0
    auto_resolution_rate = round((auto_resolved / total_tickets) * 100, 1) if total_tickets else 0.0

    # Average time from creation to resolution, in seconds, for resolved tickets.
    resolved_tickets = db.query(models.Ticket).filter(
        models.Ticket.status.in_(["Resolved", "Closed"])
    ).all()
    if resolved_tickets:
        deltas = [
            (t.updated_at - t.created_at).total_seconds()
            for t in resolved_tickets
            if t.updated_at and t.created_at
        ]
        avg_response_seconds = round(sum(deltas) / len(deltas), 1) if deltas else 0.0
    else:
        avg_response_seconds = 0.0

    total_ai_calls = db.query(func.count(models.AIProviderLog.id)).scalar() or 0
    successful_ai_calls = db.query(func.count(models.AIProviderLog.id)).filter(
        models.AIProviderLog.status.in_(["success", "fallback"])
    ).scalar() or 0
    ai_success_rate = round((successful_ai_calls / total_ai_calls) * 100, 1) if total_ai_calls else 0.0

    return {
        "total_tickets": total_tickets,
        "open_tickets": open_tickets,
        "resolved_tickets": resolved,
        "human_review_count": human_review,
        "critical_tickets": critical,
        "avg_response_time_seconds": avg_response_seconds,
        "auto_resolution_rate": auto_resolution_rate,
        "ai_success_rate": ai_success_rate,
    }


def _group_counts(db: Session, column) -> List[Dict[str, Any]]:
    rows = db.query(column, func.count(models.Ticket.id)).group_by(column).all()
    return [{"label": label or "Unknown", "count": count} for label, count in rows]


def charts(db: Session) -> Dict[str, Any]:
    provider_rows = (
        db.query(models.AIProviderLog.provider, func.count(models.AIProviderLog.id))
        .filter(models.AIProviderLog.status.in_(["success", "fallback"]))
        .group_by(models.AIProviderLog.provider)
        .all()
    )
    escalated = db.query(func.count(models.Ticket.id)).filter(
        models.Ticket.requires_human_review.is_(True)
    ).scalar() or 0
    total_tickets = db.query(func.count(models.Ticket.id)).scalar() or 0
    escalation_rate = round((escalated / total_tickets) * 100, 1) if total_tickets else 0.0

    return {
        "tickets_by_category": _group_counts(db, models.Ticket.category),
        "tickets_by_priority": _group_counts(db, models.Ticket.priority),
        "tickets_by_sentiment": _group_counts(db, models.Ticket.sentiment),
        "tickets_by_status": _group_counts(db, models.Ticket.status),
        "ai_provider_usage": [{"label": p or "Unknown", "count": c} for p, c in provider_rows],
        "human_escalation_rate": escalation_rate,
    }


def full_report(db: Session) -> Dict[str, Any]:
    """Used by the 'Update Analytics' workflow step to confirm analytics
    can be computed without error after every ticket, and by the
    Analytics page."""
    data = summary(db)
    data.update(charts(db))
    data["generated_at"] = datetime.utcnow().isoformat()
    return data
