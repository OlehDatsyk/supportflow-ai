"""
SupportFlow AI - Ticket service
Was made by Oleh Datsyk

All database reads/writes for tickets, customers, messages, and internal
notes live here so route handlers in app.py stay thin and workflow.py can
persist results without duplicating query logic.
"""
from datetime import datetime, date
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session
from sqlalchemy import or_, func

import models
from utils import sanitize_text


def get_or_create_customer(db: Session, name: Optional[str], email: Optional[str]) -> Optional[models.Customer]:
    name = sanitize_text(name, 200) if name else None
    email = sanitize_text(email, 255) if email else None
    if not name and not email:
        return None
    customer = None
    if email:
        customer = db.query(models.Customer).filter(models.Customer.email == email).first()
    if not customer:
        customer = models.Customer(name=name, email=email)
        db.add(customer)
        db.commit()
        db.refresh(customer)
    elif name and not customer.name:
        customer.name = name
        db.commit()
    return customer


def create_ticket(db: Session, subject: str, message: str, customer_name: Optional[str] = None,
                   customer_email: Optional[str] = None, source: str = "customer_form") -> models.Ticket:
    customer = get_or_create_customer(db, customer_name, customer_email)
    ticket = models.Ticket(
        subject=sanitize_text(subject, 300),
        message=sanitize_text(message, 5000),
        customer_id=customer.id if customer else None,
        status="New",
        source=source,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    db.add(models.Message(ticket_id=ticket.id, sender="customer", content=ticket.message))
    db.commit()
    return ticket


def get_ticket(db: Session, ticket_id: int) -> Optional[models.Ticket]:
    return db.query(models.Ticket).filter(models.Ticket.id == ticket_id).first()


def get_ticket_by_number(db: Session, ticket_number: str) -> Optional[models.Ticket]:
    return db.query(models.Ticket).filter(models.Ticket.ticket_number == ticket_number).first()


def list_tickets(
    db: Session,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    sentiment: Optional[str] = None,
    assigned_agent_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    q = db.query(models.Ticket)
    if status:
        q = q.filter(models.Ticket.status == status)
    if priority:
        q = q.filter(models.Ticket.priority == priority)
    if category:
        q = q.filter(models.Ticket.category == category)
    if sentiment:
        q = q.filter(models.Ticket.sentiment == sentiment)
    if assigned_agent_id:
        q = q.filter(models.Ticket.assigned_agent_id == assigned_agent_id)
    if date_from:
        q = q.filter(models.Ticket.created_at >= date_from)
    if date_to:
        q = q.filter(models.Ticket.created_at <= date_to)
    if search:
        like = f"%{search.strip()}%"
        q = q.outerjoin(models.Customer).filter(or_(
            models.Ticket.ticket_number.ilike(like),
            models.Ticket.subject.ilike(like),
            models.Ticket.message.ilike(like),
            models.Customer.name.ilike(like),
            models.Customer.email.ilike(like),
        ))

    total = q.count()
    tickets = (
        q.order_by(models.Ticket.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "tickets": tickets}


def human_review_queue(db: Session) -> List[models.Ticket]:
    priority_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    tickets = (
        db.query(models.Ticket)
        .filter(models.Ticket.status == "Waiting for Human")
        .order_by(models.Ticket.created_at.asc())
        .all()
    )
    tickets.sort(key=lambda t: priority_order.get(t.priority, 4))
    return tickets


def update_ticket(db: Session, ticket_id: int, **fields) -> Optional[models.Ticket]:
    ticket = get_ticket(db, ticket_id)
    if not ticket:
        return None
    allowed = {"status", "priority", "category", "assigned_agent_id"}
    for key, value in fields.items():
        if key in allowed and value is not None:
            setattr(ticket, key, value)
    ticket.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(ticket)
    return ticket


def record_agent_response(db: Session, ticket_id: int, action: str, response_text: Optional[str],
                           agent_id: Optional[int]) -> Optional[models.Ticket]:
    ticket = get_ticket(db, ticket_id)
    if not ticket:
        return None

    if action == "approve":
        final_text = ticket.ai_response or ""
    elif action in ("edit", "reject_custom", "send"):
        final_text = sanitize_text(response_text, 5000)
    else:
        final_text = ticket.ai_response or ""

    if not final_text:
        return None

    ticket.human_response = final_text if action != "approve" else ticket.human_response
    ticket.final_response = final_text
    ticket.status = "Resolved"
    ticket.requires_human_review = False
    if agent_id:
        ticket.assigned_agent_id = agent_id
    ticket.updated_at = datetime.utcnow()

    db.add(models.Message(ticket_id=ticket.id, sender="agent", content=final_text))
    db.commit()
    db.refresh(ticket)
    return ticket


def reopen_ticket(db: Session, ticket_id: int) -> Optional[models.Ticket]:
    ticket = get_ticket(db, ticket_id)
    if not ticket:
        return None
    ticket.status = "Waiting for Human"
    ticket.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(ticket)
    return ticket


def close_ticket(db: Session, ticket_id: int) -> Optional[models.Ticket]:
    ticket = get_ticket(db, ticket_id)
    if not ticket:
        return None
    ticket.status = "Closed"
    ticket.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(ticket)
    return ticket


def add_internal_note(db: Session, ticket_id: int, note: str, agent_id: Optional[int]) -> Optional[models.InternalNote]:
    ticket = get_ticket(db, ticket_id)
    if not ticket:
        return None
    note_row = models.InternalNote(ticket_id=ticket_id, agent_id=agent_id, note=sanitize_text(note, 2000))
    db.add(note_row)
    db.commit()
    db.refresh(note_row)
    return note_row


def list_notes(db: Session, ticket_id: int) -> List[models.InternalNote]:
    return (
        db.query(models.InternalNote)
        .filter(models.InternalNote.ticket_id == ticket_id)
        .order_by(models.InternalNote.created_at.asc())
        .all()
    )


def list_messages(db: Session, ticket_id: int) -> List[models.Message]:
    return (
        db.query(models.Message)
        .filter(models.Message.ticket_id == ticket_id)
        .order_by(models.Message.created_at.asc())
        .all()
    )


def list_agents(db: Session) -> List[models.SupportAgent]:
    return db.query(models.SupportAgent).order_by(models.SupportAgent.name.asc()).all()


def get_setting(db: Session, key: str, default: Optional[str] = None) -> Optional[str]:
    row = db.query(models.Setting).filter(models.Setting.key == key).first()
    return row.value if row else default


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.query(models.Setting).filter(models.Setting.key == key).first()
    if row:
        row.value = value
    else:
        row = models.Setting(key=key, value=value)
        db.add(row)
    db.commit()


def get_all_settings(db: Session) -> Dict[str, str]:
    return {s.key: s.value for s in db.query(models.Setting).all()}
