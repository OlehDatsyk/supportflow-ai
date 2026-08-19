"""
SupportFlow AI - Pydantic schemas
Was made by Oleh Datsyk

Used for (1) validating/serializing API requests & responses and
(2) validating structured JSON returned by AI providers before it is
trusted anywhere else in the system.
"""
from datetime import datetime
from typing import Optional, List, Dict, Any

from pydantic import BaseModel, EmailStr, Field, field_validator

import config


# --------------------------------------------------------------------------
# AI structured output contracts
# --------------------------------------------------------------------------
class ExtractedInfo(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    order_number: Optional[str] = None
    account_number: Optional[str] = None
    product: Optional[str] = None
    issue: Optional[str] = None
    requested_action: Optional[str] = None


class ClassificationResult(BaseModel):
    """The structured contract every AI provider's classify_ticket() must
    satisfy. Invalid/incomplete JSON from a provider fails validation here
    and triggers fallback to the next provider."""
    category: str = "Other"
    intent: str = "Unknown"
    sentiment: str = "Neutral"
    sentiment_explanation: str = ""
    priority: str = "Medium"
    confidence: float = Field(default=50.0, ge=0, le=100)
    extracted_info: ExtractedInfo = Field(default_factory=ExtractedInfo)

    @field_validator("category")
    @classmethod
    def validate_category(cls, v):
        return v if v in config.CATEGORIES else "Other"

    @field_validator("sentiment")
    @classmethod
    def validate_sentiment(cls, v):
        return v if v in config.SENTIMENTS else "Neutral"

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v):
        return v if v in config.PRIORITIES else "Medium"


class GeneratedResponse(BaseModel):
    response_text: str
    confidence: float = Field(default=50.0, ge=0, le=100)
    used_knowledge_base: bool = False
    missing_information: Optional[str] = None


# --------------------------------------------------------------------------
# API request schemas
# --------------------------------------------------------------------------
class TicketCreateRequest(BaseModel):
    customer_name: Optional[str] = Field(None, max_length=200)
    customer_email: Optional[str] = Field(None, max_length=255)
    subject: str = Field(..., min_length=1, max_length=300)
    message: str = Field(..., min_length=1, max_length=5000)
    provider_mode: str = Field(default="auto")  # auto / openai / anthropic / gemini
    source: str = Field(default="customer_form")

    @field_validator("provider_mode")
    @classmethod
    def validate_provider_mode(cls, v):
        allowed = {"auto", "openai", "anthropic", "gemini"}
        v = (v or "auto").lower()
        return v if v in allowed else "auto"

    @field_validator("subject", "message")
    @classmethod
    def strip_and_validate(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("This field cannot be empty.")
        return v


class TicketUpdateRequest(BaseModel):
    status: Optional[str] = None
    assigned_agent_id: Optional[int] = None
    priority: Optional[str] = None
    category: Optional[str] = None


class AgentResponseRequest(BaseModel):
    action: str  # approve / edit / reject_custom / send
    response_text: Optional[str] = Field(None, max_length=5000)
    agent_id: Optional[int] = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v):
        allowed = {"approve", "edit", "reject_custom", "send"}
        if v not in allowed:
            raise ValueError(f"action must be one of {allowed}")
        return v


class InternalNoteRequest(BaseModel):
    note: str = Field(..., min_length=1, max_length=2000)
    agent_id: Optional[int] = None


class KnowledgeArticleRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    category: str = Field(default="General", max_length=100)
    content: str = Field(..., min_length=1, max_length=20000)
    tags: str = Field(default="", max_length=300)
    enabled: bool = True


class SettingsUpdateRequest(BaseModel):
    auto_resolve_threshold: Optional[float] = Field(None, ge=0, le=100)
    human_review_threshold: Optional[float] = Field(None, ge=0, le=100)
    default_provider_mode: Optional[str] = None
    provider_order: Optional[List[str]] = None
