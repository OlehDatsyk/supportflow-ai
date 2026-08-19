"""
SupportFlow AI - Shared utilities
Was made by Oleh Datsyk

Small, dependency-free helper functions used across the codebase:
input sanitization, JSON extraction from AI text output, and the local
confidence-scoring model described in the README.
"""
import json
import re
import html
from typing import Optional, Any, Dict

import config


# --------------------------------------------------------------------------
# Sanitization / validation helpers
# --------------------------------------------------------------------------
def sanitize_text(value: Optional[str], max_length: int = 5000) -> str:
    """Strip whitespace, collapse dangerous characters, and hard-cap length.
    Used on every piece of free-text user input before it is stored or sent
    to an AI provider."""
    if not value:
        return ""
    value = value.strip()
    # Remove NUL bytes and other control characters that have no business
    # being in customer-support text.
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
    if len(value) > max_length:
        value = value[:max_length]
    return value


def escape_for_display(value: Optional[str]) -> str:
    """HTML-escape text that will be rendered back into the page (defense
    in depth in addition to the frontend already treating content as text,
    not markup)."""
    if not value:
        return ""
    return html.escape(value)


def safe_filename(name: str) -> str:
    """Strip path separators and unsafe characters from a filename to
    prevent path traversal if file handling is ever added."""
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    return name[:200] or "file"


# --------------------------------------------------------------------------
# AI JSON extraction
# --------------------------------------------------------------------------
def extract_json(text: str) -> Dict[str, Any]:
    """AI providers are instructed to return raw JSON, but models
    occasionally wrap it in prose or markdown code fences. This pulls out
    the first valid JSON object it can find and raises ValueError if none
    exists, which the caller treats as a provider failure (triggering
    fallback)."""
    if not text:
        raise ValueError("Empty response from AI provider.")

    text = text.strip()
    # Strip markdown code fences if present.
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Fall back to locating the outermost { ... } block.
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start:end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Could not parse JSON from AI response: {exc}") from exc

    raise ValueError("No JSON object found in AI response.")


# --------------------------------------------------------------------------
# Confidence scoring
# --------------------------------------------------------------------------
def compute_confidence(
    ai_reported_confidence: float,
    kb_match_score: float,
    classification_consistency: float,
    response_completeness: float,
) -> float:
    """Blend several independent signals into one final confidence score
    instead of blindly trusting the number the AI model reports about
    itself. Each input is expected on a 0-100 scale.

    Weights:
      - AI self-reported confidence: 40%
      - Knowledge-base match quality: 25%
      - Classification consistency (did the model return a complete,
        well-formed, internally consistent structured result): 20%
      - Response completeness (non-empty, addresses the issue, no missing
        required info flagged): 15%
    """
    weights = {
        "ai": 0.40,
        "kb": 0.25,
        "consistency": 0.20,
        "completeness": 0.15,
    }
    score = (
        ai_reported_confidence * weights["ai"]
        + kb_match_score * weights["kb"]
        + classification_consistency * weights["consistency"]
        + response_completeness * weights["completeness"]
    )
    return round(max(0.0, min(100.0, score)), 1)


def decide_outcome(confidence: float, auto_threshold: float, review_threshold: float) -> str:
    """Returns AUTO_RESOLVE, SUGGESTED_REVIEW, or HUMAN_REVIEW_REQUIRED."""
    if confidence >= auto_threshold:
        return "AUTO_RESOLVE"
    if confidence >= review_threshold:
        return "SUGGESTED_REVIEW"
    return "HUMAN_REVIEW_REQUIRED"


def rule_based_priority_floor(message: str, ai_priority: str) -> str:
    """A defensive, local safety net that never *lowers* an AI-assigned
    priority but can raise it if the raw text contains unambiguous
    high-risk language. This protects against an AI provider under-calling
    priority on obviously urgent text; it never replaces AI classification."""
    text = (message or "").lower()
    order = {p: i for i, p in enumerate(config.PRIORITIES)}
    current = order.get(ai_priority, 1)

    if any(kw in text for kw in config.CRITICAL_KEYWORDS):
        current = max(current, order["Critical"])
    elif any(kw in text for kw in config.HIGH_KEYWORDS):
        current = max(current, order["High"])

    return config.PRIORITIES[current]


def truncate(text: Optional[str], length: int = 160) -> str:
    if not text:
        return ""
    return text if len(text) <= length else text[: length - 1].rstrip() + "..."
