from __future__ import annotations

import uuid
from datetime import datetime

from django.utils import timezone

from cases.models import AuditLog, FraudAlert, InvestigationCase


def create_case_reference() -> str:
    return f"CASE-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"


def log_audit(entity_type: str, entity_id: str, action: str, actor=None, before=None, after=None):
    AuditLog.objects.create(
        actor=actor,
        entity_type=entity_type,
        entity_id=str(entity_id),
        action=action,
        before_state=before or {},
        after_state=after or {},
    )


def create_alert_and_case(transaction, score_event, actor=None) -> tuple[FraudAlert, InvestigationCase]:
    risk_band = score_event.risk_band
    priority = risk_band.lower() if risk_band.lower() in {"low", "medium", "high", "critical"} else "high"
    title = f"{risk_band} risk transaction"
    message = (
        f"Transaction {transaction.external_id} scored {score_event.final_score:.2f}. "
        f"Reason codes: {', '.join(score_event.reason_codes[:4]) or 'N/A'}"
    )

    # Keep CSV re-uploads synchronized across UI by updating the latest alert/case for the same transaction.
    alert = (
        FraudAlert.objects.select_related("case")
        .filter(transaction=transaction)
        .order_by("-created_at")
        .first()
    )

    if alert:
        alert_before = {
            "status": alert.status,
            "severity": alert.severity,
            "score_event_id": alert.score_event_id,
        }
        alert.score_event = score_event
        alert.severity = risk_band
        alert.title = title
        alert.message = message
        if alert.status == FraudAlert.STATUS_RESOLVED:
            alert.status = FraudAlert.STATUS_INVESTIGATING
        alert.save(
            update_fields=["score_event", "severity", "title", "message", "status", "updated_at"]
        )
        log_audit(
            "FraudAlert",
            alert.id,
            "updated_from_score",
            actor=actor,
            before=alert_before,
            after={
                "status": alert.status,
                "severity": alert.severity,
                "score_event_id": alert.score_event_id,
            },
        )
        case = getattr(alert, "case", None)
        if case:
            case_before = {
                "status": case.status,
                "priority": case.priority,
                "closed_at": case.closed_at.isoformat() if case.closed_at else None,
            }
            case.priority = priority
            if case.status in {InvestigationCase.STATUS_RESOLVED, InvestigationCase.STATUS_CLOSED}:
                case.status = InvestigationCase.STATUS_OPEN
                case.closed_at = None
            case.save(update_fields=["priority", "status", "closed_at", "updated_at"])
            log_audit(
                "InvestigationCase",
                case.case_reference,
                "updated_from_score",
                actor=actor,
                before=case_before,
                after={
                    "status": case.status,
                    "priority": case.priority,
                    "closed_at": case.closed_at.isoformat() if case.closed_at else None,
                },
            )
        else:
            case = InvestigationCase.objects.create(
                alert=alert,
                case_reference=create_case_reference(),
                status=InvestigationCase.STATUS_OPEN,
                priority=priority,
            )
            log_audit(
                "InvestigationCase",
                case.case_reference,
                "created_from_score",
                actor=actor,
                after={"status": case.status, "priority": case.priority},
            )
    else:
        alert = FraudAlert.objects.create(
            transaction=transaction,
            score_event=score_event,
            severity=risk_band,
            title=title,
            message=message,
        )
        case = InvestigationCase.objects.create(
            alert=alert,
            case_reference=create_case_reference(),
            status=InvestigationCase.STATUS_OPEN,
            priority=priority,
        )
        log_audit(
            "FraudAlert",
            alert.id,
            "created",
            actor=actor,
            after={"status": alert.status, "severity": alert.severity},
        )
        log_audit(
            "InvestigationCase",
            case.case_reference,
            "created",
            actor=actor,
            after={"status": case.status, "priority": case.priority},
        )
    return alert, case


def mark_case_closed(case: InvestigationCase, actor=None):
    before = {"status": case.status, "closed_at": case.closed_at.isoformat() if case.closed_at else None}
    case.status = InvestigationCase.STATUS_CLOSED
    case.closed_at = timezone.now()
    case.save(update_fields=["status", "closed_at", "updated_at"])
    log_audit(
        "InvestigationCase",
        case.case_reference,
        "closed",
        actor=actor,
        before=before,
        after={"status": case.status, "closed_at": case.closed_at.isoformat()},
    )
