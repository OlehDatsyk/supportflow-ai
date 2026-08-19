"""
SupportFlow AI - SQLAlchemy ORM models
Was made by Oleh Datsyk

Tables: customers, tickets, messages, knowledge_articles, workflow_runs,
ai_provider_logs, support_agents, internal_notes, settings.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, Text, DateTime, ForeignKey, JSON
)
from sqlalchemy.orm import relationship

from database import Base


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def short_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=True)
    email = Column(String(255), nullable=True, index=True)
    created_at = Column(DateTime, default=now_utc)

    tickets = relationship("Ticket", back_populates="customer")


class SupportAgent(Base):
    __tablename__ = "support_agents"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    email = Column(String(255), nullable=True)
    role = Column(String(100), default="Support Agent")
    created_at = Column(DateTime, default=now_utc)

    tickets = relationship("Ticket", back_populates="assigned_agent")


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True)
    ticket_number = Column(String(20), unique=True, index=True, default=lambda: short_id("TCK"))

    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    customer = relationship("Customer", back_populates="tickets")

    subject = Column(String(300), nullable=False)
    message = Column(Text, nullable=False)

    # AI classification results
    category = Column(String(100), default="Uncategorized")
    intent = Column(String(200), nullable=True)
    sentiment = Column(String(50), default="Unknown")
    sentiment_explanation = Column(Text, nullable=True)
    priority = Column(String(20), default="Medium")

    # Extracted structured info (JSON): name/email/order_number/account_number/
    # product/issue/requested_action
    extracted_info = Column(JSON, default=dict)

    # Knowledge base / RAG
    kb_matches = Column(JSON, default=list)  # list of {article_id, title, score}

    # AI response generation
    ai_response = Column(Text, nullable=True)
    human_response = Column(Text, nullable=True)
    final_response = Column(Text, nullable=True)
    ai_provider = Column(String(50), nullable=True)

    # Confidence & decision
    confidence_score = Column(Float, default=0.0)
    decision = Column(String(30), nullable=True)  # AUTO_RESOLVE / HUMAN_REVIEW
    requires_human_review = Column(Boolean, default=False)
    escalation_reason = Column(Text, nullable=True)

    status = Column(String(30), default="New")

    assigned_agent_id = Column(Integer, ForeignKey("support_agents.id"), nullable=True)
    assigned_agent = relationship("SupportAgent", back_populates="tickets")

    source = Column(String(30), default="customer_form")

    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)

    messages = relationship("Message", back_populates="ticket", cascade="all, delete-orphan")
    notes = relationship("InternalNote", back_populates="ticket", cascade="all, delete-orphan")
    workflow_runs = relationship("WorkflowRun", back_populates="ticket", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    ticket = relationship("Ticket", back_populates="messages")

    sender = Column(String(30), nullable=False)  # customer / ai / agent / system
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now_utc)


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"

    id = Column(Integer, primary_key=True)
    title = Column(String(300), nullable=False)
    category = Column(String(100), default="General")
    content = Column(Text, nullable=False)
    tags = Column(String(300), default="")
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    ticket = relationship("Ticket", back_populates="workflow_runs")

    started_at = Column(DateTime, default=now_utc)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(20), default="running")  # running / success / failed
    final_decision = Column(String(30), nullable=True)
    confidence_score = Column(Float, nullable=True)
    escalation_reason = Column(Text, nullable=True)
    steps = Column(JSON, default=list)  # list of step result dicts
    error = Column(Text, nullable=True)


class AIProviderLog(Base):
    __tablename__ = "ai_provider_logs"

    id = Column(Integer, primary_key=True)
    workflow_run_id = Column(Integer, ForeignKey("workflow_runs.id"), nullable=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)

    provider = Column(String(50), nullable=False)
    operation = Column(String(50), nullable=False)  # classify_ticket / generate_response / summarize_ticket
    status = Column(String(20), nullable=False)  # success / fallback / failed
    latency_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)  # never contains keys/headers
    created_at = Column(DateTime, default=now_utc)


class InternalNote(Base):
    __tablename__ = "internal_notes"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    ticket = relationship("Ticket", back_populates="notes")

    agent_id = Column(Integer, ForeignKey("support_agents.id"), nullable=True)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now_utc)


class Setting(Base):
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, index=True, nullable=False)
    value = Column(String(500), nullable=False)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)
