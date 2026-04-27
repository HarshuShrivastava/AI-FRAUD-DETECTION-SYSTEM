from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal

from django.utils import timezone

from fraud_engine.models import FraudScoreEvent
from fraud_engine.services import score_transaction
from transactions.models import CSVIngestionRun, Transaction

REQUIRED_COLUMNS = {
    "external_id",
    "customer_id",
    "amount",
    "currency",
    "channel",
    "merchant",
    "merchant_category",
    "state",
    "city",
    "ip_address",
    "device_id",
    "is_international",
    "previous_failed_attempts",
    "status",
    "transaction_time",
}
OPTIONAL_COLUMNS = {"customer_name", "label_is_fraud", "metadata"}
ALLOWED_COLUMNS = REQUIRED_COLUMNS | OPTIONAL_COLUMNS

VALID_CHANNELS = {choice[0] for choice in Transaction.CHANNEL_CHOICES}
VALID_STATUSES = {choice[0] for choice in Transaction.STATUS_CHOICES}


def parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def parse_datetime(value) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if timezone.is_naive(dt):
        return timezone.make_aware(dt)
    return dt


def _as_clean_str(value) -> str:
    return str(value).strip() if value is not None else ""


def _safe_decode_file(uploaded_file) -> str:
    raw = uploaded_file.read()
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Unable to decode CSV. Please upload UTF-8 encoded file.")


def _normalize_columns(fieldnames) -> list[str]:
    return [_as_clean_str(name).lower() for name in (fieldnames or [])]


def _normalize_row(row: dict) -> dict:
    normalized: dict = {}
    for key, value in row.items():
        if key is None:
            continue
        normalized[_as_clean_str(key).lower()] = _as_clean_str(value)
    return normalized


def _validate_domain_fields(payload: dict):
    if not payload["external_id"]:
        raise ValueError("external_id is required")
    if not payload["customer_id"]:
        raise ValueError("customer_id is required")

    if payload["currency"] != "INR":
        raise ValueError("currency must be INR")

    if payload["channel"] not in VALID_CHANNELS:
        raise ValueError(f"channel must be one of {sorted(VALID_CHANNELS)}")

    if payload["status"] not in VALID_STATUSES:
        raise ValueError(f"status must be one of {sorted(VALID_STATUSES)}")

    if payload["previous_failed_attempts"] < 0:
        raise ValueError("previous_failed_attempts must be 0 or greater")

    if payload["amount"] <= 0:
        raise ValueError("amount must be greater than 0")


def normalize_payload(payload: dict) -> dict:
    normalized = {
        "external_id": _as_clean_str(payload.get("external_id")),
        "customer_id": _as_clean_str(payload.get("customer_id")),
        "customer_name": _as_clean_str(payload.get("customer_name")),
        "amount": Decimal(str(payload["amount"])),
        "currency": _as_clean_str(payload.get("currency", "INR")).upper(),
        "channel": _as_clean_str(payload.get("channel")).upper(),
        "merchant": _as_clean_str(payload.get("merchant")),
        "merchant_category": _as_clean_str(payload.get("merchant_category", "UNKNOWN")).upper(),
        "state": _as_clean_str(payload.get("state")),
        "city": _as_clean_str(payload.get("city")),
        "ip_address": _as_clean_str(payload.get("ip_address")) or None,
        "device_id": _as_clean_str(payload.get("device_id")),
        "is_international": parse_bool(payload.get("is_international", False)),
        "previous_failed_attempts": int(payload.get("previous_failed_attempts", 0)),
        "status": _as_clean_str(payload.get("status", Transaction.STATUS_PENDING)).upper(),
        "transaction_time": parse_datetime(payload.get("transaction_time", timezone.now())),
        "label_is_fraud": (
            parse_bool(payload.get("label_is_fraud"))
            if _as_clean_str(payload.get("label_is_fraud")) != ""
            else None
        ),
        "metadata": payload.get("metadata", {}),
    }
    _validate_domain_fields(normalized)
    return normalized


def ingest_transaction(
    payload: dict,
    actor=None,
    auto_score: bool = True,
    score_source: str = FraudScoreEvent.SOURCE_CSV_UPLOAD,
    csv_ingestion_run: CSVIngestionRun | None = None,
) -> dict:
    normalized = normalize_payload(payload)
    txn, created = Transaction.objects.update_or_create(
        external_id=normalized["external_id"], defaults=normalized
    )
    result = {"transaction": txn, "created": created, "score_result": None}
    if auto_score:
        result["score_result"] = score_transaction(
            txn,
            actor=actor,
            ingest_source=score_source,
            csv_ingestion_run=csv_ingestion_run,
        )
    return result


def ingest_csv_file(uploaded_file, actor=None, auto_score: bool = True) -> dict:
    ingestion_run = CSVIngestionRun.objects.create(
        uploaded_by=actor if getattr(actor, "pk", None) else None,
        file_name=_as_clean_str(getattr(uploaded_file, "name", "")) or "uploaded.csv",
        file_size=int(getattr(uploaded_file, "size", 0) or 0),
    )
    try:
        content = _safe_decode_file(uploaded_file)
    except Exception as exc:
        ingestion_run.error_count = 1
        ingestion_run.failed_rows = 1
        ingestion_run.errors_preview = [str(exc)]
        ingestion_run.save(update_fields=["error_count", "failed_rows", "errors_preview"])
        return {
            "created": 0,
            "updated": 0,
            "errors": [str(exc)],
            "rows": [],
            "total_rows": 0,
            "processed_rows": 0,
            "failed_rows": 0,
            "skipped_blank_rows": 0,
            "unknown_columns": [],
            "ingestion_run": ingestion_run,
        }

    try:
        dialect = csv.Sniffer().sniff(content[:2048], delimiters=",;")
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(io.StringIO(content), dialect=dialect)
    reader.fieldnames = _normalize_columns(reader.fieldnames)
    columns = set(reader.fieldnames or [])
    missing = REQUIRED_COLUMNS - columns
    if missing:
        missing_error = f"Missing columns: {', '.join(sorted(missing))}"
        ingestion_run.error_count = 1
        ingestion_run.failed_rows = 1
        ingestion_run.errors_preview = [missing_error]
        ingestion_run.save(update_fields=["error_count", "failed_rows", "errors_preview"])
        return {
            "created": 0,
            "updated": 0,
            "errors": [missing_error],
            "rows": [],
            "total_rows": 0,
            "processed_rows": 0,
            "failed_rows": 0,
            "skipped_blank_rows": 0,
            "unknown_columns": [],
            "ingestion_run": ingestion_run,
        }

    unknown_columns = sorted(list(columns - ALLOWED_COLUMNS))
    created = 0
    updated = 0
    errors: list[str] = []
    rows: list[dict] = []
    total_rows = 0
    skipped_blank_rows = 0

    for idx, row in enumerate(reader, start=2):
        total_rows += 1
        normalized_row = _normalize_row(row)
        if all(value == "" for value in normalized_row.values()):
            skipped_blank_rows += 1
            continue
        try:
            output = ingest_transaction(
                normalized_row,
                actor=actor,
                auto_score=auto_score,
                score_source=FraudScoreEvent.SOURCE_CSV_UPLOAD,
                csv_ingestion_run=ingestion_run,
            )
            txn = output["transaction"]
            created += int(output["created"])
            updated += int(not output["created"])
            rows.append(
                {
                    "row": idx,
                    "transaction_id": txn.id,
                    "external_id": txn.external_id,
                    "score_event_id": output["score_result"].event.id
                    if output["score_result"]
                    else None,
                    "risk_band": output["score_result"].event.risk_band
                    if output["score_result"]
                    else None,
                }
            )
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    processed_rows = created + updated
    failed_rows = len(errors)
    ingestion_run.total_rows = total_rows
    ingestion_run.processed_rows = processed_rows
    ingestion_run.created_count = created
    ingestion_run.updated_count = updated
    ingestion_run.failed_rows = failed_rows
    ingestion_run.skipped_blank_rows = skipped_blank_rows
    ingestion_run.error_count = failed_rows
    ingestion_run.unknown_columns = unknown_columns
    ingestion_run.errors_preview = errors[:12]
    ingestion_run.rows_preview = rows[:12]
    ingestion_run.save(
        update_fields=[
            "total_rows",
            "processed_rows",
            "created_count",
            "updated_count",
            "failed_rows",
            "skipped_blank_rows",
            "error_count",
            "unknown_columns",
            "errors_preview",
            "rows_preview",
        ]
    )

    return {
        "created": created,
        "updated": updated,
        "errors": errors,
        "rows": rows,
        "total_rows": total_rows,
        "processed_rows": processed_rows,
        "failed_rows": failed_rows,
        "skipped_blank_rows": skipped_blank_rows,
        "unknown_columns": unknown_columns,
        "ingestion_run": ingestion_run,
    }
