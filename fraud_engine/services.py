from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import transaction as db_transaction

from cases.services import create_alert_and_case
from fraud_engine.ml import (
    anomaly_to_risk,
    extract_features,
    load_active_models,
    row_from_feature_bundle,
)
from fraud_engine.models import FraudScoreEvent, RuleHit
from fraud_engine.rules import evaluate_rules
from transactions.models import Transaction


@dataclass
class ScoreResult:
    event: FraudScoreEvent
    alert_created: bool
    case_reference: str | None


def _risk_band(score: float) -> str:
    if score < 0.30:
        return FraudScoreEvent.RISK_LOW
    if score < 0.55:
        return FraudScoreEvent.RISK_MEDIUM
    if score < 0.75:
        return FraudScoreEvent.RISK_HIGH
    return FraudScoreEvent.RISK_HIGH


def _top_features(bundle, rule_hits: list[dict[str, Any]]) -> dict[str, float]:
    base = {
        "amount": round(min(bundle.vector["amount"] / 10000.0, 1.0), 3),
        "amount_deviation": round(min(bundle.vector["amount_deviation"] / 4.0, 1.0), 3),
        "failed_attempts": round(min(bundle.vector["failed_attempts"] / 5.0, 1.0), 3),
        "is_new_device": round(bundle.vector["is_new_device"], 3),
        "is_international": round(bundle.vector["is_international"], 3),
    }
    for hit in rule_hits:
        base[hit["rule_key"].lower()] = round(hit["weight"], 3)
    sorted_items = sorted(base.items(), key=lambda i: i[1], reverse=True)[:5]
    return {k: float(v) for k, v in sorted_items}


def score_transaction(
    txn: Transaction,
    actor=None,
    ingest_source: str = FraudScoreEvent.SOURCE_CSV_UPLOAD,
    csv_ingestion_run=None,
) -> ScoreResult:
    version, supervised_model, anomaly_model = load_active_models()
    bundle = extract_features(txn)
    rule_score, rule_hits = evaluate_rules(txn)
    row = row_from_feature_bundle(bundle)

    if version and supervised_model and anomaly_model:
        model_row = row[version.feature_order]
        ml_probability = float(supervised_model.predict_proba(model_row)[0][1])
        anomaly_score = anomaly_to_risk(anomaly_model, model_row)
    else:
        ml_probability = min(0.25 + (rule_score * 0.80), 0.96)
        anomaly_score = min(0.20 + (rule_score * 0.70), 0.92)

    final_score = (0.50 * ml_probability) + (0.20 * anomaly_score) + (0.30 * rule_score)
    risk_band = _risk_band(final_score)
    reason_codes = [hit["rule_key"] for hit in rule_hits] or ["MODEL_RISK_PATTERN"]
    top_features = _top_features(bundle, rule_hits)

    with db_transaction.atomic():
        event = FraudScoreEvent.objects.create(
            transaction=txn,
            csv_ingestion_run=csv_ingestion_run,
            model_version=version,
            ml_probability=ml_probability,
            anomaly_score=anomaly_score,
            rule_score=rule_score,
            final_score=final_score,
            risk_band=risk_band,
            reason_codes=reason_codes,
            top_features=top_features,
            ingest_source=ingest_source,
        )
        for hit in rule_hits:
            RuleHit.objects.create(score_event=event, **hit)

        alert_created = False
        case_reference = None
        if risk_band in settings.FRAUD_DEFAULT_ALERT_BANDS:
            alert, case = create_alert_and_case(txn, event, actor=actor)
            event.is_alerted = True
            event.save(update_fields=["is_alerted"])
            alert_created = True
            case_reference = case.case_reference

    return ScoreResult(event=event, alert_created=alert_created, case_reference=case_reference)
