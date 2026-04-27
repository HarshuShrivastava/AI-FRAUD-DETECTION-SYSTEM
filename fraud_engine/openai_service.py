from __future__ import annotations

from django.conf import settings
from django.utils import timezone

from fraud_engine.models import FraudScoreEvent


class OpenAIIntegrationError(RuntimeError):
    pass


class OpenAIQuotaExceededError(OpenAIIntegrationError):
    pass


def openai_ready() -> bool:
    return bool(getattr(settings, "OPENAI_API_KEY", ""))


def openai_model_name() -> str:
    return getattr(settings, "OPENAI_MODEL", "gpt-5.4-mini")


def _display_risk_band(risk_band: str) -> str:
    return FraudScoreEvent.RISK_HIGH if risk_band == FraudScoreEvent.RISK_CRITICAL else risk_band


def _configured_api_key() -> str:
    return str(getattr(settings, "OPENAI_API_KEY", "") or "").strip()


def _validate_openai_api_key(api_key: str) -> None:
    if not api_key:
        raise OpenAIIntegrationError(
            "OpenAI is not configured. Add OPENAI_API_KEY to .env and restart the server."
        )
    if api_key.startswith("AIza"):
        raise OpenAIIntegrationError(
            "Configured OPENAI_API_KEY looks like a Google API key, not an OpenAI key. "
            "Update .env with a real OpenAI key and restart the server."
        )
    if not api_key.startswith("sk-"):
        raise OpenAIIntegrationError(
            "Configured OPENAI_API_KEY does not match OpenAI key format. "
            "Update .env with a valid OpenAI key and restart the server."
        )


def _build_result(text: str, model: str) -> dict[str, str]:
    return {
        "text": text,
        "model": model,
        "generated_at": timezone.localtime().strftime("%d %b %Y %H:%M:%S IST"),
    }


def _top_reason_codes(event: FraudScoreEvent) -> str:
    return ", ".join(event.reason_codes[:4]) if event.reason_codes else "MODEL_RISK_PATTERN"


def _top_feature_names(event: FraudScoreEvent) -> str:
    if not event.top_features:
        return "baseline fraud score pattern"
    return ", ".join(list(event.top_features.keys())[:4])


def _fallback_analyst_brief(event: FraudScoreEvent) -> dict[str, str]:
    txn = event.transaction
    risk_band = _display_risk_band(event.risk_band)
    verdict = (
        f"{risk_band} risk transaction for {txn.channel} payment at INR {txn.amount}."
    )
    why = (
        f"Primary signals include { _top_reason_codes(event) }. "
        f"Top scoring features were { _top_feature_names(event) }."
    )
    action = (
        "Review customer activity, verify device and location consistency, and confirm "
        "merchant legitimacy before allowing settlement."
    )
    if risk_band == FraudScoreEvent.RISK_LOW:
        action = "Monitor only. No immediate analyst escalation is required unless linked activity changes."
    elif risk_band == FraudScoreEvent.RISK_MEDIUM:
        action = "Queue for analyst review, verify recent failed attempts, and compare with customer baseline."
    elif risk_band == FraudScoreEvent.RISK_HIGH:
        action = "Prioritize review, pause fulfillment if possible, and validate customer/device ownership."

    text = (
        f"1. Verdict: {verdict}\n"
        f"2. Why It Matters: {why}\n"
        f"3. Analyst Actions: {action}"
    )
    return _build_result(text, "Local Fraud Copilot Fallback")


def _fallback_csv_brief(summary: dict) -> dict[str, str]:
    risk_counts = {row.get("label"): row.get("count", 0) for row in summary.get("risk_breakdown", [])}
    channel_rows = summary.get("channel_breakdown", [])
    dominant_channel = "-"
    if channel_rows:
        dominant_channel = max(channel_rows, key=lambda row: row.get("count", 0)).get("label", "-")
    top_merchants = ", ".join(
        row.get("merchant", "-") for row in summary.get("top_merchants", [])[:3]
    ) or "-"

    verdict = (
        f"Batch processed {summary.get('processed_rows', 0)} rows with "
        f"{summary.get('failed_rows', 0)} failures and dominant channel {dominant_channel}."
    )
    findings = (
        f"Risk mix shows Low={risk_counts.get('Low', 0)}, Medium={risk_counts.get('Medium', 0)}, "
        f"High={risk_counts.get('High', 0)}. Top merchants by amount: {top_merchants}."
    )
    follow_up = (
        "Review failed rows, inspect high-risk records first, and compare dominant channel behavior "
        "against your expected upload pattern."
    )
    text = (
        f"1. Batch Verdict: {verdict}\n"
        f"2. Key AI Findings: {findings}\n"
        f"3. Recommended Follow-up: {follow_up}"
    )
    return _build_result(text, "Local Fraud Copilot Fallback")


def _create_completion(system_message: str, user_message: str) -> str:
    api_key = _configured_api_key()
    _validate_openai_api_key(api_key)

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise OpenAIIntegrationError(
            "The OpenAI SDK is not installed. Run `pip install -r requirements.txt`."
        ) from exc

    client = OpenAI(api_key=api_key)
    try:
        response = client.chat.completions.create(
            model=openai_model_name(),
            messages=[
                {"role": "system", "content": system_message},
                {"role": "user", "content": user_message},
            ],
        )
    except Exception as exc:
        error_text = str(exc)
        if "insufficient_quota" in error_text or "exceeded your current quota" in error_text:
            raise OpenAIQuotaExceededError(
                "OpenAI quota exceeded for the configured account."
            ) from exc
        if "invalid_api_key" in error_text or "Incorrect API key provided" in error_text:
            raise OpenAIIntegrationError(
                "OpenAI rejected the configured API key. Check OPENAI_API_KEY in .env, "
                "remove any conflicting system-level OPENAI_API_KEY, and restart the server."
            ) from exc
        raise OpenAIIntegrationError(f"OpenAI request failed: {exc}") from exc

    try:
        content = (response.choices[0].message.content or "").strip()
    except Exception as exc:
        raise OpenAIIntegrationError(
            "OpenAI returned an unexpected response payload."
        ) from exc

    if not content:
        raise OpenAIIntegrationError("OpenAI returned an empty response.")
    return content


def _event_prompt(event: FraudScoreEvent) -> str:
    txn = event.transaction
    feature_lines = "\n".join(
        f"- {key}: {value}" for key, value in (event.top_features or {}).items()
    ) or "- No feature weights captured"
    reason_lines = "\n".join(f"- {code}" for code in (event.reason_codes or [])) or "- None"
    return f"""
Create a concise fraud analyst brief for this scored Indian payments transaction.

Transaction overview
- External ID: {txn.external_id}
- Customer ID: {txn.customer_id}
- Customer Name: {txn.customer_name}
- Amount: INR {txn.amount}
- Channel: {txn.channel}
- Merchant: {txn.merchant}
- Merchant Category: {txn.merchant_category}
- Location: {txn.city}, {txn.state}
- International: {bool(txn.is_international)}
- Previous Failed Attempts: {txn.previous_failed_attempts}
- Device ID: {txn.device_id}
- IP Address: {txn.ip_address}
- Status: {txn.status}

Fraud engine outputs
- Risk Band: {_display_risk_band(event.risk_band)}
- Final Score: {event.final_score:.3f}
- ML Probability: {event.ml_probability:.3f}
- Anomaly Score: {event.anomaly_score:.3f}
- Rule Score: {event.rule_score:.3f}
- Ingest Source: {event.get_ingest_source_display()}

Reason codes
{reason_lines}

Top features
{feature_lines}

Return a short report with these exact sections:
1. Verdict:
2. Why It Matters:
3. Analyst Actions:

Keep it under 180 words. Be specific, practical, and avoid generic AI disclaimers.
""".strip()


def generate_ai_analyst_brief(event: FraudScoreEvent) -> dict[str, str]:
    try:
        content = _create_completion(
            (
                "You are a senior fraud analyst copilot for an India-first fraud platform. "
                "Write sharply, use operational language, and focus on payment-risk review."
            ),
            _event_prompt(event),
        )
        return _build_result(content, openai_model_name())
    except OpenAIQuotaExceededError:
        return _fallback_analyst_brief(event)


def generate_ai_csv_ingestion_brief(summary: dict) -> dict[str, str]:
    risk_lines = "\n".join(
        f"- {row.get('label')}: {row.get('count')}" for row in summary.get("risk_breakdown", [])
    ) or "- No risk counts"
    channel_lines = "\n".join(
        f"- {row.get('label')}: count={row.get('count')}, amount=INR {row.get('amount')}"
        for row in summary.get("channel_breakdown", [])
    ) or "- No channel breakdown"
    merchant_lines = "\n".join(
        f"- {row.get('merchant')}: count={row.get('count')}, amount=INR {row.get('amount')}"
        for row in summary.get("top_merchants", [])
    ) or "- No merchant concentration data"

    prompt = f"""
Create a concise AI operations brief for a CSV transaction ingestion into an Indian fraud monitoring system.

Upload overview
- File Name: {summary.get("uploaded_file_name") or "-"}
- Total Rows: {summary.get("total_rows", 0)}
- Processed Rows: {summary.get("processed_rows", 0)}
- Created: {summary.get("created", 0)}
- Updated: {summary.get("updated", 0)}
- Failed Rows: {summary.get("failed_rows", 0)}
- Skipped Blank Rows: {summary.get("skipped_blank_rows", 0)}
- Total Amount: INR {summary.get("ingested_total_amount", 0)}
- Average Amount: INR {summary.get("ingested_avg_amount", 0)}
- Highest Amount: INR {summary.get("ingested_max_amount", 0)}
- Lowest Amount: INR {summary.get("ingested_min_amount", 0)}
- Unique Customers: {summary.get("ingested_unique_customers", 0)}

Risk breakdown
{risk_lines}

Channel breakdown
{channel_lines}

Top merchants
{merchant_lines}

Return a short report with these exact sections:
1. Batch Verdict:
2. Key AI Findings:
3. Recommended Follow-up:

Keep it under 180 words. Focus on what an analyst should notice from this upload.
""".strip()

    try:
        content = _create_completion(
            (
                "You are an AI operations copilot for a fraud detection control tower. "
                "Summarize uploaded payment batches with practical monitoring guidance."
            ),
            prompt,
        )
        return _build_result(content, openai_model_name())
    except OpenAIQuotaExceededError:
        return _fallback_csv_brief(summary)
