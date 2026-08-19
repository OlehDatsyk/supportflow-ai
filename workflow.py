"""
SupportFlow AI - Workflow engine
Was made by Oleh Datsyk

Implements the 12-step support workflow described in the project README:

  1. Receive ticket            7. Search knowledge base
  2. Validate input             8. Generate response
  3. Classify intent            9. Evaluate confidence
  4. Analyze sentiment         10. Decide (auto response / human review)
  5. Detect priority           11. Store result
  6. Extract customer info     12. Update analytics

Every step is a small, independently testable method on WorkflowEngine
(see STEP_METHODS at the bottom) rather than one large function. The
engine never lets an AI provider failure crash the request -- it always
reaches step 12 and leaves the ticket in a well-defined state, escalating
to human review whenever it cannot proceed with confidence.
"""
import time
from datetime import datetime
from typing import Optional, Dict, Any, List

from sqlalchemy.orm import Session

import config
import models
import ticket_service
import knowledge_base as kb_service
import analytics as analytics_service
from ai_providers import ai_manager, AllProvidersFailedError
from utils import compute_confidence, decide_outcome, rule_based_priority_floor, truncate

MIN_RELEVANT_KB_SCORE = 8.0  # below this, a match is not considered "relevant" for escalation purposes


class StepResult:
    __slots__ = ("name", "status", "duration_ms", "result", "provider", "error")

    def __init__(self, name: str, status: str, duration_ms: int, result: Any = None,
                 provider: Optional[str] = None, error: Optional[str] = None):
        self.name = name
        self.status = status  # success / failed / skipped
        self.duration_ms = duration_ms
        self.result = result
        self.provider = provider
        self.error = error

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "result": self.result,
            "provider": self.provider,
            "error": self.error,
        }


class WorkflowEngine:
    """Holds the 12 workflow steps as independently testable methods. The
    orchestration loop that runs them in order lives in `run_workflow()`
    below (it needs a live db session, which is injected into `context`
    rather than threaded through every step's signature)."""

    # ------------------------------------------------------------------
    # Step 1: Receive ticket
    # ------------------------------------------------------------------
    def step_receive(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        summary = {"ticket_number": ticket.ticket_number, "source": ticket.source,
                   "message_length": len(ticket.message or "")}
        return summary, None
    step_receive.step_name = "Receive Ticket"

    # ------------------------------------------------------------------
    # Step 2: Validate input
    # ------------------------------------------------------------------
    def step_validate(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        problems = []
        if not ticket.subject or not ticket.subject.strip():
            problems.append("Missing subject")
        if not ticket.message or len(ticket.message.strip()) < 3:
            problems.append("Message too short")
        if len(ticket.message or "") > 5000:
            problems.append("Message exceeds maximum length (truncated)")
        context["valid"] = len(problems) == 0
        return {"valid": context["valid"], "problems": problems}, None
    step_validate.step_name = "Validate Input"

    # ------------------------------------------------------------------
    # Steps 3-6: one combined AI classification call, reported as four
    # workflow steps since they represent four distinct analyses over the
    # same structured AI result.
    # ------------------------------------------------------------------
    def step_classify_intent(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        try:
            result, provider_key, attempts = ai_manager.run(
                "classify_ticket", mode=context["provider_mode"], log_fn=context["log_ai"],
                subject=ticket.subject, message=ticket.message,
            )
            context["classification"] = result
            context["classification_provider"] = provider_key
            context["classification_attempts"] = attempts
            return {"category": result.category, "intent": result.intent,
                    "ai_confidence": result.confidence}, provider_key
        except AllProvidersFailedError as exc:
            context["classification"] = None
            context["classification_error"] = str(exc)
            context["classification_attempts"] = exc.attempts
            return {"error": str(exc), "attempts": exc.attempts}, None
    step_classify_intent.step_name = "Classify Intent"

    def step_analyze_sentiment(self, context: Dict[str, Any]):
        classification = context.get("classification")
        if not classification:
            return {"sentiment": "Unknown", "note": "Unavailable - classification failed"}, None
        return {"sentiment": classification.sentiment,
                "explanation": classification.sentiment_explanation,
                "note": "Derived from the classification result above (same AI call)."}, context.get("classification_provider")
    step_analyze_sentiment.step_name = "Analyze Sentiment"

    def step_detect_priority(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        classification = context.get("classification")
        ai_priority = classification.priority if classification else "Medium"
        final_priority = rule_based_priority_floor(ticket.message, ai_priority)
        context["priority"] = final_priority
        adjusted = final_priority != ai_priority
        return {"ai_priority": ai_priority, "final_priority": final_priority,
                "adjusted_by_safety_rules": adjusted}, context.get("classification_provider")
    step_detect_priority.step_name = "Detect Priority"

    def step_extract_info(self, context: Dict[str, Any]):
        classification = context.get("classification")
        if not classification:
            context["extracted_info"] = {}
            return {"note": "Unavailable - classification failed"}, None
        info = classification.extracted_info.model_dump()
        context["extracted_info"] = info
        found = {k: v for k, v in info.items() if v}
        return {"fields_found": list(found.keys()) or "none", "values": found}, context.get("classification_provider")
    step_extract_info.step_name = "Extract Customer Information"

    # ------------------------------------------------------------------
    # Step 7: Search knowledge base (RAG retrieval)
    # ------------------------------------------------------------------
    def step_search_kb(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        query = f"{ticket.subject}. {ticket.message}"
        matches = kb_service.search_knowledge_base(query, top_k=3)
        context["kb_matches"] = matches
        relevant = [m for m in matches if m["score"] >= MIN_RELEVANT_KB_SCORE]
        context["kb_relevant"] = relevant
        return {
            "matches_found": len(matches),
            "top_matches": [{"title": m["title"], "score": m["score"]} for m in matches],
            "relevant_matches": len(relevant),
        }, None
    step_search_kb.step_name = "Search Knowledge Base"

    # ------------------------------------------------------------------
    # Step 8: Generate response
    # ------------------------------------------------------------------
    def step_generate_response(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        classification = context.get("classification")
        kb_matches = context.get("kb_matches", [])
        kb_context = kb_service.build_context_block(kb_matches)

        ticket_data = {
            "subject": ticket.subject,
            "message": ticket.message,
            "category": classification.category if classification else "Uncategorized",
            "intent": classification.intent if classification else "Unknown",
            "sentiment": classification.sentiment if classification else "Unknown",
            "priority": context.get("priority", "Medium"),
        }
        try:
            result, provider_key, attempts = ai_manager.run(
                "generate_response", mode=context["provider_mode"], log_fn=context["log_ai"],
                ticket_data=ticket_data, kb_context=kb_context,
            )
            context["generated_response"] = result
            context["response_provider"] = provider_key
            return {"response_preview": truncate(result.response_text, 160),
                    "ai_confidence": result.confidence,
                    "used_knowledge_base": result.used_knowledge_base}, provider_key
        except AllProvidersFailedError as exc:
            context["generated_response"] = None
            context["response_error"] = str(exc)
            return {"error": str(exc), "attempts": exc.attempts}, None
    step_generate_response.step_name = "Generate Response"

    # ------------------------------------------------------------------
    # Step 9: Evaluate confidence
    # ------------------------------------------------------------------
    def step_evaluate_confidence(self, context: Dict[str, Any]):
        classification = context.get("classification")
        generated = context.get("generated_response")
        kb_matches = context.get("kb_matches", [])

        if not classification or not generated:
            context["confidence"] = 0.0
            return {"confidence": 0.0, "note": "AI classification or response generation failed"}, None

        ai_reported = (classification.confidence * 0.4) + (generated.confidence * 0.6)
        kb_score = kb_matches[0]["score"] if kb_matches else 0.0
        # Cap KB contribution reasonably: a top score of ~25 (typical for a
        # good TF-IDF match) is treated as a strong match.
        kb_signal = min(100.0, kb_score * 4)

        consistency = 90.0
        if classification.category == "Other" or classification.intent.lower() == "unknown":
            consistency -= 25
        if not classification.sentiment_explanation:
            consistency -= 10
        consistency = max(0.0, consistency)

        completeness = 90.0
        if generated.missing_information:
            completeness -= 30
        if len(generated.response_text or "") < 40:
            completeness -= 40
        completeness = max(0.0, completeness)

        confidence = compute_confidence(ai_reported, kb_signal, consistency, completeness)
        context["confidence"] = confidence
        return {
            "final_confidence": confidence,
            "signals": {
                "ai_reported": round(ai_reported, 1),
                "kb_match_quality": round(kb_signal, 1),
                "classification_consistency": consistency,
                "response_completeness": completeness,
            },
        }, None
    step_evaluate_confidence.step_name = "Evaluate Confidence"

    # ------------------------------------------------------------------
    # Step 10: Decide (auto response vs. human review) + escalation rules
    # ------------------------------------------------------------------
    def step_decide(self, context: Dict[str, Any]):
        ticket: models.Ticket = context["ticket"]
        classification = context.get("classification")
        generated = context.get("generated_response")
        confidence = context.get("confidence", 0.0)
        priority = context.get("priority", "Medium")
        kb_relevant = context.get("kb_relevant", [])

        reasons = []

        if not classification or not generated:
            reasons.append("One or more AI providers failed for this ticket.")

        if priority == "Critical":
            reasons.append("Ticket priority is Critical.")

        sentiment = classification.sentiment if classification else "Unknown"
        if sentiment in ("Angry", "Urgent"):
            reasons.append(f"Customer sentiment detected as {sentiment}.")

        message_lower = (ticket.message or "").lower()
        if any(kw in message_lower for kw in ["security", "breach", "hacked", "unauthorized access", "fraud"]):
            reasons.append("Message contains security-related language.")

        if classification and classification.category == "Refund" and sentiment in ("Negative", "Angry"):
            reasons.append("Potential refund dispute.")

        if not kb_relevant:
            reasons.append("No relevant knowledge-base article was found.")

        decision = decide_outcome(confidence, context["auto_threshold"], context["review_threshold"])
        if decision != "AUTO_RESOLVE" and not reasons:
            reasons.append(f"Confidence score ({confidence}) is below the auto-resolve threshold.")
        if decision == "AUTO_RESOLVE" and reasons:
            # An escalation rule overrides an otherwise-high confidence score.
            decision = "HUMAN_REVIEW_REQUIRED"

        context["decision"] = decision
        context["escalation_reasons"] = reasons
        return {"decision": decision, "reasons": reasons or ["None - high confidence, no risk signals."]}, None
    step_decide.step_name = "Decide: Auto Response or Human Review"

    # ------------------------------------------------------------------
    # Step 11: Store result
    # ------------------------------------------------------------------
    def step_store_result(self, context: Dict[str, Any]):
        db: Session = context["db"]
        ticket: models.Ticket = context["ticket"]
        classification = context.get("classification")
        generated = context.get("generated_response")

        if classification:
            ticket.category = classification.category
            ticket.intent = classification.intent
            ticket.sentiment = classification.sentiment
            ticket.sentiment_explanation = classification.sentiment_explanation
        ticket.priority = context.get("priority", ticket.priority)
        ticket.extracted_info = context.get("extracted_info", {})
        ticket.kb_matches = context.get("kb_matches", [])
        ticket.confidence_score = context.get("confidence", 0.0)
        ticket.decision = context.get("decision", "HUMAN_REVIEW_REQUIRED")
        ticket.escalation_reason = " | ".join(context.get("escalation_reasons", [])) or None
        ticket.requires_human_review = ticket.decision != "AUTO_RESOLVE"
        ticket.ai_provider = context.get("response_provider") or context.get("classification_provider")

        if generated:
            ticket.ai_response = generated.response_text

        if ticket.decision == "AUTO_RESOLVE" and ticket.ai_response:
            ticket.final_response = ticket.ai_response
            ticket.status = "Resolved"
            db.add(models.Message(ticket_id=ticket.id, sender="ai", content=ticket.ai_response))
        else:
            ticket.status = "Waiting for Human"

        ticket.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(ticket)
        return {"status": ticket.status, "decision": ticket.decision}, None
    step_store_result.step_name = "Store Result"

    # ------------------------------------------------------------------
    # Step 12: Update analytics
    # ------------------------------------------------------------------
    def step_update_analytics(self, context: Dict[str, Any]):
        db: Session = context["db"]
        report = analytics_service.summary(db)
        return {"total_tickets": report["total_tickets"], "auto_resolution_rate": report["auto_resolution_rate"]}, None
    step_update_analytics.step_name = "Update Analytics"

    STEP_METHODS = [
        step_receive, step_validate, step_classify_intent, step_analyze_sentiment,
        step_detect_priority, step_extract_info, step_search_kb, step_generate_response,
        step_evaluate_confidence, step_decide, step_store_result, step_update_analytics,
    ]


workflow_engine = WorkflowEngine()


def run_workflow(db: Session, ticket: models.Ticket, provider_mode: str = "auto") -> Dict[str, Any]:
    """Runs the full 12-step pipeline against `ticket`, persisting a
    WorkflowRun + AIProviderLog rows and updating the ticket in place.
    Never raises: any unexpected error is caught and the ticket is routed
    to human review instead of crashing the request."""
    engine = workflow_engine
    workflow_run = models.WorkflowRun(ticket_id=ticket.id, status="running")
    db.add(workflow_run)
    db.commit()
    db.refresh(workflow_run)

    steps: List[StepResult] = []
    context: Dict[str, Any] = {
        "ticket": ticket,
        "db": db,
        "provider_mode": provider_mode,
        "auto_threshold": float(ticket_service.get_setting(db, "auto_resolve_threshold",
                                                             str(config.DEFAULT_AUTO_RESOLVE_THRESHOLD))),
        "review_threshold": float(ticket_service.get_setting(db, "human_review_threshold",
                                                               str(config.DEFAULT_HUMAN_REVIEW_THRESHOLD))),
    }

    def log_ai(provider, operation, status, latency_ms, error):
        db.add(models.AIProviderLog(
            workflow_run_id=workflow_run.id, ticket_id=ticket.id, provider=provider,
            operation=operation, status=status, latency_ms=latency_ms, error_message=error,
        ))
        db.commit()

    context["log_ai"] = log_ai

    try:
        for step_fn in engine.STEP_METHODS:
            started = time.perf_counter()
            try:
                result_summary, provider_used = step_fn(engine, context)
                duration_ms = int((time.perf_counter() - started) * 1000)
                steps.append(StepResult(step_fn.step_name, "success", duration_ms, result_summary, provider_used))
            except Exception as exc:
                duration_ms = int((time.perf_counter() - started) * 1000)
                steps.append(StepResult(step_fn.step_name, "failed", duration_ms, None, None, str(exc)[:300]))
                context.setdefault("errors", []).append(f"{step_fn.step_name}: {exc}")

        workflow_run.status = "success"
    except Exception as exc:  # pragma: no cover
        workflow_run.status = "failed"
        workflow_run.error = str(exc)[:500]
        ticket.status = "Waiting for Human"
        ticket.requires_human_review = True
        ticket.escalation_reason = "Internal workflow error - routed to human review automatically."
        ticket.decision = "HUMAN_REVIEW_REQUIRED"
        db.commit()

    workflow_run.finished_at = datetime.utcnow()
    workflow_run.final_decision = ticket.decision
    workflow_run.confidence_score = ticket.confidence_score
    workflow_run.escalation_reason = ticket.escalation_reason
    workflow_run.steps = [s.to_dict() for s in steps]
    db.commit()

    return {
        "workflow_run_id": workflow_run.id,
        "steps": [s.to_dict() for s in steps],
        "decision": ticket.decision,
        "confidence_score": ticket.confidence_score,
        "escalation_reason": ticket.escalation_reason,
        "status": ticket.status,
    }
