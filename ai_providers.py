"""
SupportFlow AI - Multi-provider AI architecture
Was made by Oleh Datsyk

Defines a common AIProvider interface implemented by OpenAIProvider,
AnthropicProvider, and GeminiProvider, plus an AIProviderManager that
handles automatic fallback between them. Nothing in workflow.py talks to
a specific vendor SDK directly -- everything goes through this module.
"""
import re
import time
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Callable

from pydantic import ValidationError

import config
from schemas import ClassificationResult, GeneratedResponse
from utils import extract_json

# --------------------------------------------------------------------------
# Exceptions
# --------------------------------------------------------------------------
class AIProviderError(Exception):
    """Base class for all AI provider failures."""


class AIAuthenticationError(AIProviderError):
    pass


class AIRateLimitError(AIProviderError):
    pass


class AIQuotaExceededError(AIProviderError):
    pass


class AITimeoutError(AIProviderError):
    pass


class AINetworkError(AIProviderError):
    pass


class AIInvalidResponseError(AIProviderError):
    pass


class AIProviderNotConfiguredError(AIProviderError):
    pass


class AllProvidersFailedError(Exception):
    """Raised when every provider in the fallback chain failed. Carries the
    full attempt log so the caller can show/escalate a clear error instead
    of crashing."""

    def __init__(self, attempts: List[Dict[str, Any]]):
        self.attempts = attempts
        summary = "; ".join(f"{a['provider']}: {a['status']}" for a in attempts) or "no providers configured"
        super().__init__(f"All AI providers failed or are unconfigured ({summary}).")


_SECRET_PATTERN = re.compile(r"(sk-[A-Za-z0-9_\-]{10,}|AIza[A-Za-z0-9_\-]{10,})")


def _sanitize_error(exc: Exception) -> str:
    """Turn an SDK exception into a short, safe-to-log/display message with
    any accidental key-like substrings redacted."""
    msg = str(exc) or exc.__class__.__name__
    msg = _SECRET_PATTERN.sub("[REDACTED]", msg)
    return msg[:300]


# --------------------------------------------------------------------------
# Prompts (shared across providers so behavior is consistent)
# --------------------------------------------------------------------------
def _classification_system_prompt() -> str:
    return f"""You are the triage engine inside SupportFlow AI, a customer support workflow platform.
Analyze the customer's message and return ONLY a single valid JSON object (no prose, no markdown fences) with this exact shape:

{{
  "category": one of {config.CATEGORIES},
  "intent": "a short specific phrase describing what the customer wants, e.g. 'Duplicate Charge'",
  "sentiment": one of {config.SENTIMENTS},
  "sentiment_explanation": "one brief sentence explaining the sentiment",
  "priority": one of {config.PRIORITIES},
  "confidence": a number 0-100 for how confident you are in this classification,
  "extracted_info": {{
    "name": string or null,
    "email": string or null,
    "order_number": string or null,
    "account_number": string or null,
    "product": string or null,
    "issue": "short restatement of the issue" or null,
    "requested_action": string or null
  }}
}}

Rules for priority: consider urgency, customer impact, financial impact, number of users affected, and security implications.
Rules for extracted_info: NEVER invent information that is not present in the message. Use null for anything not explicitly stated.
Return ONLY the JSON object."""


def _response_system_prompt() -> str:
    return """You are a professional customer support agent writing on behalf of SupportFlow AI.
You will be given the customer's ticket and a set of knowledge-base excerpts that may or may not be relevant.
Write a helpful, polite, concise reply that:
- Directly addresses the customer's actual issue
- Uses ONLY facts and policies present in the knowledge-base excerpts provided; never invent policies, refund amounts, timelines, or promises not supported by the excerpts
- If the knowledge base does not cover the issue, say so honestly and explain what will happen next instead of guessing
- Asks for any missing information needed to resolve the issue (e.g. order number) if it was not provided
- Suggests a clear next step
- Does not reveal internal system details, AI provider/model names, or confidence scores
- Is written in plain text (no markdown)

Return ONLY a single valid JSON object (no prose, no markdown fences) with this exact shape:
{
  "response_text": "the full customer-facing reply",
  "confidence": a number 0-100 for how completely this response resolves the issue using only supported facts,
  "used_knowledge_base": true or false,
  "missing_information": "short description of missing info the customer should provide" or null
}"""


def _summary_system_prompt() -> str:
    return ("You are summarizing a customer support ticket for an internal support agent. "
            "Write 2-3 concise sentences covering: what the customer wants, key facts, and "
            "anything the agent should know before responding. Plain text only, no JSON.")


# --------------------------------------------------------------------------
# Common provider interface
# --------------------------------------------------------------------------
class AIProvider(ABC):
    key: str = "base"
    display_name: str = "Base Provider"

    @abstractmethod
    def is_configured(self) -> bool:
        ...

    @abstractmethod
    def _chat(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        """Send one request to the underlying model and return raw text.
        Must raise one of the AIProviderError subclasses on failure."""
        ...

    def classify_ticket(self, subject: str, message: str) -> ClassificationResult:
        user_prompt = f"Subject: {subject}\n\nMessage:\n{message}"
        raw = self._chat(_classification_system_prompt(), user_prompt, json_mode=True)
        try:
            data = extract_json(raw)
            return ClassificationResult(**data)
        except (ValueError, ValidationError, TypeError) as exc:
            raise AIInvalidResponseError(f"Could not validate classification JSON: {exc}") from exc

    def generate_response(self, ticket_data: Dict[str, Any], kb_context: str) -> GeneratedResponse:
        context_block = kb_context.strip() if kb_context else "(No relevant knowledge-base articles were found.)"
        user_prompt = (
            f"Customer subject: {ticket_data.get('subject')}\n"
            f"Customer message: {ticket_data.get('message')}\n"
            f"Detected category: {ticket_data.get('category')}\n"
            f"Detected intent: {ticket_data.get('intent')}\n"
            f"Detected sentiment: {ticket_data.get('sentiment')}\n"
            f"Detected priority: {ticket_data.get('priority')}\n\n"
            f"Knowledge base excerpts:\n{context_block}"
        )
        raw = self._chat(_response_system_prompt(), user_prompt, json_mode=True)
        try:
            data = extract_json(raw)
            return GeneratedResponse(**data)
        except (ValueError, ValidationError, TypeError) as exc:
            raise AIInvalidResponseError(f"Could not validate response JSON: {exc}") from exc

    def summarize_ticket(self, ticket_data: Dict[str, Any]) -> str:
        user_prompt = (
            f"Subject: {ticket_data.get('subject')}\n"
            f"Message: {ticket_data.get('message')}\n"
            f"Category: {ticket_data.get('category')}\n"
            f"Priority: {ticket_data.get('priority')}\n"
        )
        raw = self._chat(_summary_system_prompt(), user_prompt, json_mode=False)
        return raw.strip()

    def analyze_sentiment(self, message: str) -> Dict[str, Any]:
        system = (
            f"Return ONLY a JSON object: {{\"sentiment\": one of {config.SENTIMENTS}, "
            f"\"explanation\": \"one short sentence\"}}. No markdown, no prose."
        )
        raw = self._chat(system, message, json_mode=True)
        try:
            return extract_json(raw)
        except ValueError as exc:
            raise AIInvalidResponseError(str(exc)) from exc


# --------------------------------------------------------------------------
# OpenAI
# --------------------------------------------------------------------------
class OpenAIProvider(AIProvider):
    key = "openai"
    display_name = "OpenAI"

    def __init__(self):
        self._client = None

    def is_configured(self) -> bool:
        return bool(config.OPENAI_API_KEY)

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=config.OPENAI_API_KEY, timeout=config.AI_REQUEST_TIMEOUT_SECONDS)
        return self._client

    def _chat(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        if not self.is_configured():
            raise AIProviderNotConfiguredError("OPENAI_API_KEY is not set.")
        import openai as openai_sdk
        try:
            client = self._get_client()
            kwargs: Dict[str, Any] = {
                "model": config.OPENAI_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 800,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            completion = client.chat.completions.create(**kwargs)
            return completion.choices[0].message.content or ""
        except openai_sdk.AuthenticationError as exc:
            raise AIAuthenticationError(_sanitize_error(exc)) from exc
        except openai_sdk.RateLimitError as exc:
            raise AIRateLimitError(_sanitize_error(exc)) from exc
        except openai_sdk.APITimeoutError as exc:
            raise AITimeoutError(_sanitize_error(exc)) from exc
        except openai_sdk.APIConnectionError as exc:
            raise AINetworkError(_sanitize_error(exc)) from exc
        except openai_sdk.APIStatusError as exc:
            if exc.status_code == 429:
                raise AIQuotaExceededError(_sanitize_error(exc)) from exc
            raise AIProviderError(_sanitize_error(exc)) from exc
        except Exception as exc:  # pragma: no cover - defensive catch-all
            raise AIProviderError(_sanitize_error(exc)) from exc


# --------------------------------------------------------------------------
# Anthropic Claude
# --------------------------------------------------------------------------
class AnthropicProvider(AIProvider):
    key = "anthropic"
    display_name = "Claude"

    def __init__(self):
        self._client = None

    def is_configured(self) -> bool:
        return bool(config.ANTHROPIC_API_KEY)

    def _get_client(self):
        if self._client is None:
            from anthropic import Anthropic
            self._client = Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=config.AI_REQUEST_TIMEOUT_SECONDS)
        return self._client

    def _chat(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        if not self.is_configured():
            raise AIProviderNotConfiguredError("ANTHROPIC_API_KEY is not set.")
        import anthropic as anthropic_sdk
        try:
            client = self._get_client()
            effective_system = system_prompt
            if json_mode:
                effective_system += "\n\nRespond with ONLY the JSON object. Do not include any other text."
            message = client.messages.create(
                model=config.ANTHROPIC_MODEL,
                max_tokens=800,
                temperature=0.3,
                system=effective_system,
                messages=[{"role": "user", "content": user_prompt}],
            )
            parts = [block.text for block in message.content if getattr(block, "type", None) == "text"]
            return "\n".join(parts)
        except anthropic_sdk.AuthenticationError as exc:
            raise AIAuthenticationError(_sanitize_error(exc)) from exc
        except anthropic_sdk.RateLimitError as exc:
            raise AIRateLimitError(_sanitize_error(exc)) from exc
        except anthropic_sdk.APITimeoutError as exc:
            raise AITimeoutError(_sanitize_error(exc)) from exc
        except anthropic_sdk.APIConnectionError as exc:
            raise AINetworkError(_sanitize_error(exc)) from exc
        except anthropic_sdk.APIStatusError as exc:
            if exc.status_code == 429:
                raise AIQuotaExceededError(_sanitize_error(exc)) from exc
            raise AIProviderError(_sanitize_error(exc)) from exc
        except Exception as exc:  # pragma: no cover
            raise AIProviderError(_sanitize_error(exc)) from exc


# --------------------------------------------------------------------------
# Google Gemini
# --------------------------------------------------------------------------
class GeminiProvider(AIProvider):
    key = "gemini"
    display_name = "Gemini"

    def __init__(self):
        self._client = None

    def is_configured(self) -> bool:
        return bool(config.GEMINI_API_KEY)

    def _get_client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=config.GEMINI_API_KEY)
        return self._client

    def _chat(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        if not self.is_configured():
            raise AIProviderNotConfiguredError("GEMINI_API_KEY is not set.")
        from google.genai import types, errors
        import httpx
        try:
            client = self._get_client()
            gen_config = types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.3,
                max_output_tokens=800,
                response_mime_type="application/json" if json_mode else "text/plain",
                http_options=types.HttpOptions(timeout=int(config.AI_REQUEST_TIMEOUT_SECONDS * 1000)),
            )
            response = client.models.generate_content(
                model=config.GEMINI_MODEL,
                contents=user_prompt,
                config=gen_config,
            )
            return response.text or ""
        except errors.ClientError as exc:
            code = getattr(exc, "code", None)
            if code in (401, 403):
                raise AIAuthenticationError(_sanitize_error(exc)) from exc
            if code == 429:
                raise AIRateLimitError(_sanitize_error(exc)) from exc
            raise AIProviderError(_sanitize_error(exc)) from exc
        except errors.ServerError as exc:
            raise AINetworkError(_sanitize_error(exc)) from exc
        except httpx.TimeoutException as exc:
            raise AITimeoutError(_sanitize_error(exc)) from exc
        except errors.APIError as exc:
            raise AIProviderError(_sanitize_error(exc)) from exc
        except Exception as exc:  # pragma: no cover
            raise AIProviderError(_sanitize_error(exc)) from exc


# --------------------------------------------------------------------------
# Fallback manager
# --------------------------------------------------------------------------
class AIProviderManager:
    def __init__(self):
        self.providers: Dict[str, AIProvider] = {
            "openai": OpenAIProvider(),
            "anthropic": AnthropicProvider(),
            "gemini": GeminiProvider(),
        }

    def configured_keys(self) -> List[str]:
        return [k for k, p in self.providers.items() if p.is_configured()]

    def provider_status(self) -> List[Dict[str, Any]]:
        return [
            {"key": p.key, "name": p.display_name, "configured": p.is_configured()}
            for p in self.providers.values()
        ]

    def _order_for_mode(self, mode: str) -> List[str]:
        mode = (mode or "auto").lower()
        if mode in self.providers:
            return [mode]
        return list(config.DEFAULT_PROVIDER_ORDER)

    def run(
        self,
        operation: str,
        mode: str = "auto",
        log_fn: Optional[Callable[..., None]] = None,
        **kwargs,
    ):
        """Executes `operation` (a method name shared by every AIProvider)
        against providers in fallback order until one succeeds. Returns
        (result, provider_key, attempts). Raises AllProvidersFailedError if
        every candidate provider failed or was unconfigured."""
        order = self._order_for_mode(mode)
        attempts: List[Dict[str, Any]] = []

        for index, key in enumerate(order):
            provider = self.providers[key]
            if not provider.is_configured():
                attempts.append({"provider": key, "status": "not_configured", "latency_ms": 0, "error": None})
                continue

            started = time.perf_counter()
            try:
                method = getattr(provider, operation)
                result = method(**kwargs)
                latency_ms = int((time.perf_counter() - started) * 1000)
                status = "success" if index == 0 else "fallback"
                attempts.append({"provider": key, "status": status, "latency_ms": latency_ms, "error": None})
                if log_fn:
                    log_fn(provider=key, operation=operation, status=status, latency_ms=latency_ms, error=None)
                return result, key, attempts
            except Exception as exc:
                latency_ms = int((time.perf_counter() - started) * 1000)
                error_message = _sanitize_error(exc)
                attempts.append({"provider": key, "status": "failed", "latency_ms": latency_ms, "error": error_message})
                if log_fn:
                    log_fn(provider=key, operation=operation, status="failed", latency_ms=latency_ms, error=error_message)
                continue

        raise AllProvidersFailedError(attempts)


ai_manager = AIProviderManager()
