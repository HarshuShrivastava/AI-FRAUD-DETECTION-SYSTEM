import csv
import io
import json
import random
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.db.models import Avg, Count, Max, Min, Sum
from django.db.models.functions import TruncDate
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User
from accounts.permissions import admin_required, analyst_required
from cases.models import AuditLog, InvestigationCase
from fraud_engine.models import FraudScoreEvent, ModelVersion
from fraud_engine.openai_service import (
    OpenAIIntegrationError,
    generate_ai_analyst_brief,
    generate_ai_csv_ingestion_brief,
    openai_model_name,
    openai_ready,
)
from fraud_engine.services import score_transaction
from transactions.forms import CSVUploadForm
from transactions.models import CSVIngestionRun, Transaction
from transactions.services import ingest_csv_file, ingest_transaction

SAFE_MERCHANTS = [
    ("FreshBasket", "GROCERY"),
    ("PowerBill", "UTILITY"),
    ("TravelSetGo", "TRAVEL"),
    ("MegaCart", "E_COMMERCE"),
]
RISKY_MERCHANTS = [
    ("BetArena", "GAMBLING"),
    ("CryptoHub", "CRYPTO"),
    ("Giftly", "GIFT_CARDS"),
]
STATES = [
    ("Maharashtra", "Mumbai"),
    ("Karnataka", "Bengaluru"),
    ("Delhi", "New Delhi"),
    ("Tamil Nadu", "Chennai"),
    ("Telangana", "Hyderabad"),
    ("West Bengal", "Kolkata"),
]

QUICK_FORM_BASE = {
    "customer_id": "CUST-QS-2048",
    "customer_name": "Riya Sharma",
    "amount": "4200",
    "channel": "UPI",
    "merchant": "FreshBasket",
    "merchant_category": "GROCERY",
    "state": "Maharashtra",
    "city": "Mumbai",
    "ip_address": "10.10.10.10",
    "device_id": "DEV-MANUAL-1",
    "previous_failed_attempts": "0",
    "is_international": "0",
}


def _new_external_id(prefix: str = "TXN-QS") -> str:
    return f"{prefix}-{timezone.now().strftime('%Y%m%d%H%M%S')}-{random.randint(100, 999)}"


def _quick_form_defaults() -> dict:
    defaults = QUICK_FORM_BASE.copy()
    defaults["external_id"] = _new_external_id()
    defaults["customer_id"] = f"CUST-QS-{random.randint(1000, 9999)}"
    return defaults


def _manual_quick_score_payload(post) -> dict:
    defaults = _quick_form_defaults()
    return {
        "external_id": post.get("external_id") or defaults["external_id"],
        "customer_id": post.get("customer_id") or defaults["customer_id"],
        "customer_name": post.get("customer_name") or defaults["customer_name"],
        "amount": post.get("amount") or defaults["amount"],
        "currency": "INR",
        "channel": post.get("channel") or defaults["channel"],
        "merchant": post.get("merchant") or defaults["merchant"],
        "merchant_category": post.get("merchant_category") or defaults["merchant_category"],
        "state": post.get("state") or defaults["state"],
        "city": post.get("city") or defaults["city"],
        "ip_address": post.get("ip_address") or defaults["ip_address"],
        "device_id": post.get("device_id") or defaults["device_id"],
        "is_international": post.get("is_international") or defaults["is_international"],
        "previous_failed_attempts": post.get("previous_failed_attempts")
        or defaults["previous_failed_attempts"],
        "status": "PENDING",
        "transaction_time": timezone.now().isoformat(),
    }


def _random_low_risk_payload() -> dict:
    state, city = random.choice(STATES)
    merchant, category = random.choice(SAFE_MERCHANTS)
    return {
        "external_id": _new_external_id("TXN-LOW"),
        "customer_id": f"CUST-LOW-{random.randint(1000, 9999)}",
        "customer_name": "Low Risk Demo",
        "amount": round(random.uniform(180, 4200), 2),
        "currency": "INR",
        "channel": random.choice(["UPI", "WALLET"]),
        "merchant": merchant,
        "merchant_category": category,
        "state": state,
        "city": city,
        "ip_address": f"10.{random.randint(1, 254)}.{random.randint(1, 254)}.{random.randint(1, 254)}",
        "device_id": f"DEV-LOW-{random.randint(1100, 2200)}",
        "is_international": 0,
        "previous_failed_attempts": random.choice([0, 0, 1]),
        "status": "SUCCESS",
        "transaction_time": timezone.now().isoformat(),
    }


def _random_high_risk_payload() -> dict:
    state, city = random.choice(STATES)
    merchant, category = random.choice(RISKY_MERCHANTS)
    return {
        "external_id": _new_external_id("TXN-HIGH"),
        "customer_id": f"CUST-HIGH-{random.randint(1000, 9999)}",
        "customer_name": "High Risk Demo",
        "amount": round(random.uniform(22000, 125000), 2),
        "currency": "INR",
        "channel": random.choice(["CARD", "NETBANKING", "UPI"]),
        "merchant": merchant,
        "merchant_category": category,
        "state": state,
        "city": city,
        "ip_address": f"10.{random.randint(1, 254)}.{random.randint(1, 254)}.{random.randint(1, 254)}",
        "device_id": f"DEV-HIGH-{random.randint(8000, 9900)}",
        "is_international": random.choice([1, 1, 1, 0]),
        "previous_failed_attempts": random.randint(3, 7),
        "status": "PENDING",
        "transaction_time": timezone.now().isoformat(),
    }


def _random_balanced_payload() -> dict:
    state, city = random.choice(STATES)
    merchant, category = random.choice(SAFE_MERCHANTS + RISKY_MERCHANTS)
    return {
        "external_id": _new_external_id("TXN-MIX"),
        "customer_id": f"CUST-MIX-{random.randint(1000, 9999)}",
        "customer_name": "Balanced Demo",
        "amount": round(random.uniform(3500, 28000), 2),
        "currency": "INR",
        "channel": random.choice(["UPI", "CARD", "NETBANKING", "WALLET"]),
        "merchant": merchant,
        "merchant_category": category,
        "state": state,
        "city": city,
        "ip_address": f"10.{random.randint(1, 254)}.{random.randint(1, 254)}.{random.randint(1, 254)}",
        "device_id": f"DEV-MIX-{random.randint(3000, 7000)}",
        "is_international": random.choice([0, 0, 1]),
        "previous_failed_attempts": random.randint(0, 4),
        "status": "PENDING",
        "transaction_time": timezone.now().isoformat(),
    }


def _apply_history_filters(request):
    risk = request.GET.get("risk", "").strip()
    channel = request.GET.get("channel", "").strip()
    query = request.GET.get("q", "").strip()
    source = request.GET.get("source", "").strip()

    valid_risk = {"Low", "Medium", "High", "Critical"}
    valid_channel = {"UPI", "CARD", "NETBANKING", "WALLET"}
    valid_source = {
        FraudScoreEvent.SOURCE_CSV_UPLOAD,
        FraudScoreEvent.SOURCE_QUICK_SCORE,
        FraudScoreEvent.SOURCE_API,
    }

    events = FraudScoreEvent.objects.select_related("transaction", "csv_ingestion_run").order_by("-scored_at")
    if risk in valid_risk:
        if risk == "High":
            events = events.filter(risk_band__in=["High", "Critical"])
        else:
            events = events.filter(risk_band=risk)
    if channel in valid_channel:
        events = events.filter(transaction__channel=channel)
    if source in valid_source:
        events = events.filter(ingest_source=source)
    if query:
        events = events.filter(
            Q(transaction__external_id__icontains=query)
            | Q(transaction__customer_id__icontains=query)
            | Q(transaction__customer_name__icontains=query)
        )
    return events, {"risk": risk, "channel": channel, "q": query, "source": source}


@analyst_required
def home(request):
    now = timezone.now()
    lookback_days = 30
    timeline_start = now - timedelta(days=lookback_days - 1)

    total_transactions = Transaction.objects.count()
    total_volume = Transaction.objects.aggregate(total=Sum("amount")).get("total") or 0
    scored_count = FraudScoreEvent.objects.count()
    high_risk_count = FraudScoreEvent.objects.filter(risk_band__in=["High", "Critical"]).count()
    open_cases = (
        Transaction.objects.filter(alerts__case__status__in=["open", "in_progress", "under_review"])
        .distinct()
        .count()
    )

    trend_qs = (
        FraudScoreEvent.objects.filter(scored_at__gte=timeline_start)
        .annotate(day=TruncDate("scored_at"))
        .values("day")
        .annotate(
            total=Count("id"),
            high=Count("id", filter=Q(risk_band__in=["High", "Critical"])),
            csv_upload=Count(
                "id",
                filter=Q(ingest_source=FraudScoreEvent.SOURCE_CSV_UPLOAD),
            ),
        )
        .order_by("day")
    )
    trend_map: dict[str, dict[str, int]] = {}
    for row in trend_qs:
        day = str(row["day"])
        trend_map[day] = {
            "total": int(row["total"]),
            "high": int(row["high"]),
            "csv_upload": int(row["csv_upload"]),
        }

    labels = []
    totals = []
    highs = []
    csv_uploads = []
    for i in range(lookback_days - 1, -1, -1):
        day = (now - timedelta(days=i)).date().isoformat()
        labels.append(day)
        totals.append(trend_map.get(day, {}).get("total", 0))
        highs.append(trend_map.get(day, {}).get("high", 0))
        csv_uploads.append(trend_map.get(day, {}).get("csv_upload", 0))

    channel_stats = (
        Transaction.objects.values("channel")
        .annotate(
            total=Count("id"),
            avg_amount=Avg("amount"),
            high_risk=Count(
                "id",
                filter=Q(scores__risk_band__in=["High", "Critical"]),
                distinct=True,
            ),
        )
        .order_by("-total")
    )
    channel_stats = list(channel_stats)
    channel_labels = [row["channel"] for row in channel_stats]
    channel_totals = [row["total"] for row in channel_stats]
    channel_highs = [row["high_risk"] for row in channel_stats]
    model = ModelVersion.objects.filter(is_active=True).first()
    risk_band_counts = {"Low": 0, "Medium": 0, "High": 0}
    for row in (
        FraudScoreEvent.objects.values("risk_band")
        .annotate(total=Count("id"))
        .order_by()
    ):
        band = "High" if row["risk_band"] == "Critical" else row["risk_band"]
        if band in risk_band_counts:
            risk_band_counts[band] = risk_band_counts.get(band, 0) + row["total"]

    recent_events = list(FraudScoreEvent.objects.select_related("transaction").all()[:8])
    for event in recent_events:
        if event.risk_band == "Critical":
            event.risk_band = "High"

    context = {
        "total_transactions": total_transactions,
        "total_volume": total_volume,
        "scored_count": scored_count,
        "high_risk_count": high_risk_count,
        "open_cases": open_cases,
        "labels_json": json.dumps(labels),
        "totals_json": json.dumps(totals),
        "highs_json": json.dumps(highs),
        "csvs_json": json.dumps(csv_uploads),
        "channel_stats": channel_stats,
        "channel_labels_json": json.dumps(channel_labels),
        "channel_totals_json": json.dumps(channel_totals),
        "channel_highs_json": json.dumps(channel_highs),
        "risk_band_labels_json": json.dumps(list(risk_band_counts.keys())),
        "risk_band_values_json": json.dumps(list(risk_band_counts.values())),
        "active_model": model,
        "recent_events": recent_events,
    }
    return render(request, "dashboard/home.html", context)


def _apply_transaction_filters(request):
    q = (request.GET.get("q") or "").strip()
    channel = (request.GET.get("channel") or "").strip()
    status = (request.GET.get("status") or "").strip()
    sort = (request.GET.get("sort") or "new").strip()

    valid_channels = {"UPI", "CARD", "NETBANKING", "WALLET"}
    valid_statuses = {"PENDING", "SUCCESS", "FAILED"}
    valid_sort = {"new", "old"}

    txns = Transaction.objects.all()
    if q:
        txns = txns.filter(
            Q(external_id__icontains=q)
            | Q(customer_id__icontains=q)
            | Q(customer_name__icontains=q)
            | Q(merchant__icontains=q)
        )
    if channel in valid_channels:
        txns = txns.filter(channel=channel)
    if status in valid_statuses:
        txns = txns.filter(status=status)
    if sort not in valid_sort:
        sort = "new"

    txns = txns.order_by("transaction_time" if sort == "old" else "-transaction_time")
    return txns, {"q": q, "channel": channel, "status": status, "sort": sort}


def _serialize_ingestion_run(run: CSVIngestionRun) -> dict:
    return {
        "id": run.id,
        "total_rows": run.total_rows,
        "processed_rows": run.processed_rows,
        "failed_rows": run.failed_rows,
        "skipped_blank_rows": run.skipped_blank_rows,
        "created": run.created_count,
        "updated": run.updated_count,
        "unknown_columns": run.unknown_columns or [],
        "errors_preview": run.errors_preview or [],
        "error_count": run.error_count,
        "rows_preview": run.rows_preview or [],
        "rows_count": len(run.rows_preview or []),
        "uploaded_file_name": run.file_name,
        "uploaded_file_size": int(run.file_size or 0),
        "uploaded_at": timezone.localtime(run.created_at).strftime("%d %b %Y %H:%M:%S IST"),
        "ingested_total_amount": float(run.ingested_total_amount or 0),
        "ingested_avg_amount": float(run.ingested_avg_amount or 0),
        "ingested_max_amount": float(run.ingested_max_amount or 0),
        "ingested_min_amount": float(run.ingested_min_amount or 0),
        "ingested_unique_customers": int(run.ingested_unique_customers or 0),
        "status_breakdown": run.status_breakdown or [],
        "channel_breakdown": run.channel_breakdown or [],
        "risk_breakdown": run.risk_breakdown or [],
        "top_merchants": run.top_merchants or [],
        "ai_brief": run.ai_brief or {},
    }


@analyst_required
def transactions_page(request):
    form = CSVUploadForm()
    ai_ingestion_brief = None
    latest_ingestion_run = CSVIngestionRun.objects.select_related("uploaded_by").first()
    if request.method == "POST":
        if "upload_csv" in request.POST:
            form = CSVUploadForm(request.POST, request.FILES)
            if form.is_valid():
                uploaded_file = form.cleaned_data["file"]
                result = ingest_csv_file(uploaded_file, actor=request.user, auto_score=True)
                ingestion_run = result.get("ingestion_run")
                all_errors = result.get("errors", [])
                ingested_rows = result.get("rows", [])

                transaction_ids = [
                    row.get("transaction_id") for row in ingested_rows if row.get("transaction_id")
                ]
                ingested_qs = Transaction.objects.filter(id__in=transaction_ids)

                amount_stats = ingested_qs.aggregate(
                    total_amount=Sum("amount"),
                    avg_amount=Avg("amount"),
                    max_amount=Max("amount"),
                    min_amount=Min("amount"),
                    unique_customers=Count("customer_id", distinct=True),
                )

                status_count_map = {"PENDING": 0, "SUCCESS": 0, "FAILED": 0}
                status_amount_map = {"PENDING": 0.0, "SUCCESS": 0.0, "FAILED": 0.0}
                for row in ingested_qs.values("status").annotate(total=Count("id"), amount=Sum("amount")):
                    status_key = str(row["status"]).upper()
                    if status_key in status_count_map:
                        status_count_map[status_key] = int(row.get("total") or 0)
                        status_amount_map[status_key] = float(row.get("amount") or 0)
                status_breakdown = [
                    {
                        "label": "Pending",
                        "count": status_count_map["PENDING"],
                        "amount": status_amount_map["PENDING"],
                    },
                    {
                        "label": "Success",
                        "count": status_count_map["SUCCESS"],
                        "amount": status_amount_map["SUCCESS"],
                    },
                    {
                        "label": "Failed",
                        "count": status_count_map["FAILED"],
                        "amount": status_amount_map["FAILED"],
                    },
                ]

                channel_order = ["UPI", "CARD", "NETBANKING", "WALLET"]
                channel_count_map = {key: 0 for key in channel_order}
                channel_amount_map = {key: 0.0 for key in channel_order}
                for row in ingested_qs.values("channel").annotate(total=Count("id"), amount=Sum("amount")):
                    channel_key = str(row["channel"]).upper()
                    if channel_key in channel_count_map:
                        channel_count_map[channel_key] = int(row.get("total") or 0)
                        channel_amount_map[channel_key] = float(row.get("amount") or 0)
                channel_breakdown = [
                    {
                        "label": channel,
                        "count": channel_count_map[channel],
                        "amount": channel_amount_map[channel],
                    }
                    for channel in channel_order
                ]

                risk_count_map = {"Low": 0, "Medium": 0, "High": 0}
                for row in (
                    FraudScoreEvent.objects.filter(transaction_id__in=transaction_ids)
                    .values("risk_band")
                    .annotate(total=Count("id"))
                ):
                    band = "High" if row["risk_band"] == "Critical" else row["risk_band"]
                    if band in risk_count_map:
                        risk_count_map[band] += int(row.get("total") or 0)
                risk_breakdown = [
                    {"label": "Low", "count": risk_count_map["Low"]},
                    {"label": "Medium", "count": risk_count_map["Medium"]},
                    {"label": "High", "count": risk_count_map["High"]},
                ]

                top_merchants = []
                for row in (
                    ingested_qs.values("merchant")
                    .annotate(total=Count("id"), amount=Sum("amount"))
                    .order_by("-amount")[:5]
                ):
                    top_merchants.append(
                        {
                            "merchant": row.get("merchant") or "-",
                            "count": int(row.get("total") or 0),
                            "amount": float(row.get("amount") or 0),
                        }
                    )

                last_ingest_summary = {
                    "total_rows": result.get("total_rows", 0),
                    "processed_rows": result.get("processed_rows", 0),
                    "failed_rows": result.get("failed_rows", 0),
                    "skipped_blank_rows": result.get("skipped_blank_rows", 0),
                    "created": result.get("created", 0),
                    "updated": result.get("updated", 0),
                    "unknown_columns": result.get("unknown_columns", []),
                    "errors_preview": all_errors[:12],
                    "error_count": len(all_errors),
                    "rows_preview": ingested_rows[:12],
                    "rows_count": len(ingested_rows),
                    "uploaded_file_name": getattr(uploaded_file, "name", ""),
                    "uploaded_file_size": int(getattr(uploaded_file, "size", 0) or 0),
                    "uploaded_at": timezone.localtime().strftime("%d %b %Y %H:%M:%S IST"),
                    "ingested_total_amount": float(amount_stats.get("total_amount") or 0),
                    "ingested_avg_amount": float(amount_stats.get("avg_amount") or 0),
                    "ingested_max_amount": float(amount_stats.get("max_amount") or 0),
                    "ingested_min_amount": float(amount_stats.get("min_amount") or 0),
                    "ingested_unique_customers": int(amount_stats.get("unique_customers") or 0),
                    "status_breakdown": status_breakdown,
                    "channel_breakdown": channel_breakdown,
                    "risk_breakdown": risk_breakdown,
                    "top_merchants": top_merchants,
                }
                if openai_ready():
                    try:
                        last_ingest_summary["ai_brief"] = generate_ai_csv_ingestion_brief(
                            last_ingest_summary
                        )
                    except OpenAIIntegrationError as exc:
                        last_ingest_summary["ai_error"] = str(exc)
                if ingestion_run:
                    ingestion_run.total_rows = last_ingest_summary["total_rows"]
                    ingestion_run.processed_rows = last_ingest_summary["processed_rows"]
                    ingestion_run.created_count = last_ingest_summary["created"]
                    ingestion_run.updated_count = last_ingest_summary["updated"]
                    ingestion_run.failed_rows = last_ingest_summary["failed_rows"]
                    ingestion_run.skipped_blank_rows = last_ingest_summary["skipped_blank_rows"]
                    ingestion_run.error_count = last_ingest_summary["error_count"]
                    ingestion_run.ingested_total_amount = last_ingest_summary["ingested_total_amount"]
                    ingestion_run.ingested_avg_amount = last_ingest_summary["ingested_avg_amount"]
                    ingestion_run.ingested_max_amount = last_ingest_summary["ingested_max_amount"]
                    ingestion_run.ingested_min_amount = last_ingest_summary["ingested_min_amount"]
                    ingestion_run.ingested_unique_customers = last_ingest_summary["ingested_unique_customers"]
                    ingestion_run.unknown_columns = last_ingest_summary["unknown_columns"]
                    ingestion_run.errors_preview = last_ingest_summary["errors_preview"]
                    ingestion_run.rows_preview = last_ingest_summary["rows_preview"]
                    ingestion_run.status_breakdown = last_ingest_summary["status_breakdown"]
                    ingestion_run.channel_breakdown = last_ingest_summary["channel_breakdown"]
                    ingestion_run.risk_breakdown = last_ingest_summary["risk_breakdown"]
                    ingestion_run.top_merchants = last_ingest_summary["top_merchants"]
                    ingestion_run.ai_brief = last_ingest_summary.get("ai_brief") or {}
                    ingestion_run.save(
                        update_fields=[
                            "total_rows",
                            "processed_rows",
                            "created_count",
                            "updated_count",
                            "failed_rows",
                            "skipped_blank_rows",
                            "error_count",
                            "ingested_total_amount",
                            "ingested_avg_amount",
                            "ingested_max_amount",
                            "ingested_min_amount",
                            "ingested_unique_customers",
                            "unknown_columns",
                            "errors_preview",
                            "rows_preview",
                            "status_breakdown",
                            "channel_breakdown",
                            "risk_breakdown",
                            "top_merchants",
                            "ai_brief",
                        ]
                    )
                    last_ingest_summary["id"] = ingestion_run.id
                request.session["last_ingest_summary"] = last_ingest_summary
                if result["errors"]:
                    messages.warning(
                        request,
                        f"Ingest completed with {result.get('failed_rows', len(result['errors']))} failed rows.",
                    )
                messages.success(
                    request,
                    "CSV processed. "
                    f"Total {result.get('total_rows', 0)} | "
                    f"Processed {result.get('processed_rows', result['created'] + result['updated'])} | "
                    f"Created {result['created']} | Updated {result['updated']}.",
                )
                if result.get("unknown_columns"):
                    messages.warning(
                        request,
                        f"Ignored extra columns: {', '.join(result['unknown_columns'])}",
                    )
        return redirect("dashboard:transactions")

    last_ingest_summary = request.session.get("last_ingest_summary")
    if not last_ingest_summary and latest_ingestion_run:
        last_ingest_summary = _serialize_ingestion_run(latest_ingestion_run)
    if last_ingest_summary:
        ai_ingestion_brief = last_ingest_summary.get("ai_brief")
    csv_ingestion_history = list(CSVIngestionRun.objects.select_related("uploaded_by")[:10])
    data_dir = (Path(settings.BASE_DIR) / "data").resolve()
    sample_files = []
    if data_dir.exists():
        for file in sorted(data_dir.glob("sample_transactions*.csv")):
            sample_files.append(
                {
                    "name": file.name,
                    "relative_path": str(file.relative_to(Path(settings.BASE_DIR))).replace("\\", "/"),
                }
            )

    filtered_txns, tx_filters = _apply_transaction_filters(request)
    totals = filtered_txns.aggregate(
        total_count=Count("id"),
        total_volume=Sum("amount"),
        avg_amount=Avg("amount"),
    )
    status_totals = {"pending": 0, "success": 0, "failed": 0}
    for row in filtered_txns.values("status").annotate(total=Count("id")).order_by():
        key = str(row["status"]).lower()
        if key in status_totals:
            status_totals[key] = int(row["total"])

    paginator = Paginator(filtered_txns, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    query_params = request.GET.copy()
    query_params.pop("page", None)
    tx_query_string = query_params.urlencode()

    return render(
        request,
        "dashboard/transactions.html",
        {
            "transactions": page_obj.object_list,
            "page_obj": page_obj,
            "form": form,
            "sample_files": sample_files,
            "last_ingest_summary": last_ingest_summary,
            "ai_ingestion_brief": ai_ingestion_brief,
            "csv_ingestion_history": csv_ingestion_history,
            "openai_enabled": openai_ready(),
            "openai_model": openai_model_name(),
            "tx_filters": tx_filters,
            "tx_query_string": tx_query_string,
            "tx_total_count": totals.get("total_count") or 0,
            "tx_total_volume": totals.get("total_volume") or 0,
            "tx_avg_amount": totals.get("avg_amount") or 0,
            "tx_pending_count": status_totals["pending"],
            "tx_success_count": status_totals["success"],
            "tx_failed_count": status_totals["failed"],
        },
    )

def download_all_sample_csv(request):
    data_dir = (Path(settings.BASE_DIR) / "data").resolve()
    sample_files = sorted(data_dir.glob("sample_transactions*.csv"))
    if not sample_files:
        raise Http404("No sample CSV files found.")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path in sample_files:
            if file_path.is_file():
                archive.write(file_path, arcname=file_path.name)

    response = HttpResponse(buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="sample_transactions_bundle.zip"'
    return response


def download_sample_csv(request, filename):
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name.lower().endswith(".csv"):
        raise Http404("Invalid sample CSV name.")

    if not safe_name.startswith("sample_transactions"):
        raise Http404("Invalid sample CSV name.")

    data_dir = (Path(settings.BASE_DIR) / "data").resolve()
    file_path = (data_dir / safe_name).resolve()
    try:
        file_path.relative_to(data_dir)
    except ValueError:
        raise Http404("Invalid sample CSV path.")

    if not file_path.is_file():
        raise Http404("Sample CSV not found.")

    response = FileResponse(open(file_path, "rb"), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{safe_name}"'
    return response


@analyst_required
def transactions_export_csv(request):
    txns, tx_filters = _apply_transaction_filters(request)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = "attachment; filename=transactions_export.csv"
    writer = csv.writer(response)
    writer.writerow(
        [
            "external_id",
            "customer_id",
            "customer_name",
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
            "label_is_fraud",
            "transaction_time",
            "filters",
        ]
    )

    filter_text = (
        f"q={tx_filters['q']}, channel={tx_filters['channel']}, "
        f"status={tx_filters['status']}, sort={tx_filters['sort']}"
    )

    for txn in txns[:5000]:
        writer.writerow(
            [
                txn.external_id,
                txn.customer_id,
                txn.customer_name,
                txn.amount,
                txn.currency,
                txn.channel,
                txn.merchant,
                txn.merchant_category,
                txn.state,
                txn.city,
                txn.ip_address,
                txn.device_id,
                int(bool(txn.is_international)),
                txn.previous_failed_attempts,
                txn.status,
                "" if txn.label_is_fraud is None else int(bool(txn.label_is_fraud)),
                txn.transaction_time.isoformat() if txn.transaction_time else "",
                filter_text,
            ]
        )
    return response

@analyst_required
def quick_score_page(request):
    form_defaults = _quick_form_defaults()
    latest_result = None
    latest_ai_brief = None
    score_ai_briefs = request.session.get("score_ai_briefs", {})

    if request.method == "POST": 
        action = request.POST.get("action") 
        selected_profile = (request.POST.get("quick_fill_profile") or "").strip().lower() 
        if action == "demo_high": 
            payload = _random_high_risk_payload() 
        elif action == "demo_low": 
            payload = _random_low_risk_payload() 
        elif action == "demo_balanced": 
            payload = _random_balanced_payload() 
        else: 
            payload = _manual_quick_score_payload(request.POST) 
            if selected_profile == "medium": 
                payload.update({ 
                    "amount": "12400.00", 
                    "channel": "CARD", 
                    "merchant": "MegaCart", 
                    "merchant_category": "E_COMMERCE", 
                    "previous_failed_attempts": "1", 
                    "is_international": "0", 
                }) 
        form_defaults.update(
            {
                "external_id": payload.get("external_id") or form_defaults["external_id"],
                "customer_id": payload.get("customer_id") or form_defaults["customer_id"],
                "customer_name": payload.get("customer_name") or form_defaults["customer_name"],
                "amount": str(payload.get("amount") or form_defaults["amount"]),
                "channel": payload.get("channel") or form_defaults["channel"],
                "merchant": payload.get("merchant") or form_defaults["merchant"],
                "merchant_category": payload.get("merchant_category") or form_defaults["merchant_category"],
                "state": payload.get("state") or form_defaults["state"],
                "city": payload.get("city") or form_defaults["city"],
                "ip_address": payload.get("ip_address") or form_defaults["ip_address"],
                "device_id": payload.get("device_id") or form_defaults["device_id"],
                "previous_failed_attempts": str(
                    payload.get("previous_failed_attempts") or form_defaults["previous_failed_attempts"]
                ),
                "is_international": str(
                    payload.get("is_international") or form_defaults["is_international"]
                ),
            }
        )
        try:
            result = ingest_transaction(
                payload,
                actor=request.user,
                auto_score=True,
                score_source=FraudScoreEvent.SOURCE_QUICK_SCORE,
            )
            latest_result = result["score_result"].event
            if openai_ready():
                try:
                    latest_ai_brief = generate_ai_analyst_brief(latest_result)
                    score_ai_briefs[str(latest_result.id)] = latest_ai_brief
                    request.session["score_ai_briefs"] = score_ai_briefs
                except OpenAIIntegrationError as exc:
                    messages.warning(request, f"AI brief unavailable: {exc}")
            messages.success(
                request,
                f"Scored {result['transaction'].external_id}: "
                f"{latest_result.risk_band} ({latest_result.final_score:.2f})",
            )
            form_defaults = _quick_form_defaults()
        except Exception as exc:
            messages.error(request, f"Unable to score transaction: {exc}")

    recent_events = list(
        FraudScoreEvent.objects.select_related("transaction").order_by("-scored_at")[:20]
    )
    if not latest_result and recent_events:
        latest_result = recent_events[0]
    for event in recent_events:
        if event.risk_band == "Critical":
            event.risk_band = "High"
    if latest_result and latest_result.risk_band == "Critical":
        latest_result.risk_band = "High"
    if latest_result and not latest_ai_brief:
        latest_ai_brief = score_ai_briefs.get(str(latest_result.id))
    plot_events = list(reversed(recent_events))
    quick_labels = [e.transaction.external_id[-10:] for e in plot_events]
    quick_scores = [round(e.final_score, 3) for e in plot_events]
    band_counts = {"Low": 0, "Medium": 0, "High": 0}
    for event in plot_events:
        band = "High" if event.risk_band == "Critical" else event.risk_band
        if band in band_counts:
            band_counts[band] = band_counts.get(band, 0) + 1

    recent_preview = recent_events[:6]

    return render(
        request,
        "dashboard/quick_score.html",
        {
            "form_defaults": form_defaults,
            "latest_result": latest_result,
            "latest_ai_brief": latest_ai_brief,
            "openai_enabled": openai_ready(),
            "openai_model": openai_model_name(),
            "recent_preview": recent_preview,
            "quick_labels_json": json.dumps(quick_labels),
            "quick_scores_json": json.dumps(quick_scores),
            "quick_band_labels_json": json.dumps(list(band_counts.keys())),
            "quick_band_values_json": json.dumps(list(band_counts.values())),
        },
    )


@analyst_required
def quick_score_history_page(request):
    events, filters = _apply_history_filters(request)

    high_priority_history = list(events.filter(risk_band__in=["High", "Critical"])[:30])
    for event in high_priority_history:
        if event.risk_band == "Critical":
            event.risk_band = "High"
    other_history = list(events.filter(risk_band__in=["Low", "Medium"])[:30])
    for event in other_history:
        if event.risk_band == "Critical":
            event.risk_band = "High"
    csv_history = list(
        events.filter(ingest_source=FraudScoreEvent.SOURCE_CSV_UPLOAD).order_by("-scored_at")[:30]
    )
    for event in csv_history:
        if event.risk_band == "Critical":
            event.risk_band = "High"
    quick_score_history = list(
        events.filter(ingest_source=FraudScoreEvent.SOURCE_QUICK_SCORE).order_by("-scored_at")[:30]
    )
    for event in quick_score_history:
        if event.risk_band == "Critical":
            event.risk_band = "High"

    source_counts = {
        "csv_upload": 0,
        "quick_score": 0,
        "api": 0,
    }
    for row in events.values("ingest_source").annotate(total=Count("id")).order_by():
        source_key = row["ingest_source"]
        if source_key in source_counts:
            source_counts[source_key] = int(row["total"])

    csv_ingestion_runs = list(CSVIngestionRun.objects.select_related("uploaded_by")[:12])
    history_paginator = Paginator(events, 20)
    history_page = history_paginator.get_page(request.GET.get("page"))
    for event in history_page.object_list:
        if event.risk_band == "Critical":
            event.risk_band = "High"

    query_params = request.GET.copy()
    query_params.pop("page", None)
    history_query_string = query_params.urlencode()

    return render(
        request,
        "dashboard/quick_score_history.html",
        {
            "high_priority_history": high_priority_history,
            "other_history": other_history,
            "csv_history": csv_history,
            "quick_score_history": quick_score_history,
            "csv_ingestion_runs": csv_ingestion_runs,
            "history_page": history_page,
            "history_query_string": history_query_string,
            "filters": filters,
            "source_counts": source_counts,
        },
    )


@analyst_required
def quick_score_history_export(request):
    events, filters = _apply_history_filters(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = "attachment; filename=quick_score_history.csv"
    writer = csv.writer(response)
    writer.writerow(
        [
            "transaction_id",
            "customer_id",
            "customer_name",
            "amount",
            "channel",
            "risk_band",
            "final_score",
            "scored_at",
            "source",
            "filters",
        ]
    )
    filter_text = (
        f"risk={filters['risk']}, channel={filters['channel']}, "
        f"source={filters['source']}, q={filters['q']}"
    )
    for event in events[:500]:
        writer.writerow(
            [
                event.transaction.external_id,
                event.transaction.customer_id,
                event.transaction.customer_name,
                event.transaction.amount,
                event.transaction.channel,
                "High" if event.risk_band == "Critical" else event.risk_band,
                f"{event.final_score:.4f}",
                event.scored_at.isoformat(),
                event.get_ingest_source_display(),
                filter_text,
            ]
        )
    return response


@analyst_required
def score_event_detail(request, event_id: int):
    event = get_object_or_404(
        FraudScoreEvent.objects.select_related("transaction", "model_version"), pk=event_id
    )
    ai_briefs = request.session.get("score_ai_briefs", {})
    if request.method == "POST" and "rescore" in request.POST:
        result = score_transaction(
            event.transaction,
            actor=request.user,
            ingest_source=event.ingest_source or FraudScoreEvent.SOURCE_CSV_UPLOAD,
        )
        messages.success(request, f"Re-scored. New risk: {result.event.risk_band}")
        return redirect("dashboard:score_detail", event_id=result.event.id)
    if request.method == "POST" and "generate_ai_brief" in request.POST:
        try:
            ai_briefs[str(event.id)] = generate_ai_analyst_brief(event)
            request.session["score_ai_briefs"] = ai_briefs
            messages.success(request, "AI analyst brief generated for this transaction.")
        except OpenAIIntegrationError as exc:
            messages.error(request, str(exc))
        return redirect("dashboard:score_detail", event_id=event.id)
    return render(
        request,
        "dashboard/score_detail.html",
        {
            "event": event,
            "ai_brief": ai_briefs.get(str(event.id)),
            "openai_enabled": openai_ready(),
            "openai_model": openai_model_name(),
        },
    )


@admin_required
def admin_panel(request):
    users_total = User.objects.count()
    analysts_total = User.objects.filter(role=User.ROLE_ANALYST).count()
    admins_total = User.objects.filter(role=User.ROLE_ADMIN).count()
    open_cases = InvestigationCase.objects.exclude(
        status__in=[InvestigationCase.STATUS_RESOLVED, InvestigationCase.STATUS_CLOSED]
    ).count()
    recent_audits = AuditLog.objects.select_related("actor").all()[:12]

    active_model = ModelVersion.objects.filter(is_active=True).first()
    model_versions = ModelVersion.objects.order_by("-created_at")[:5]
    ml_models_used = [
        {
            "name": "XGBoostClassifier",
            "purpose": "Supervised fraud probability scoring",
            "role": "Primary model",
        },
        {
            "name": "IsolationForest",
            "purpose": "Anomaly/outlier behavior detection",
            "role": "Anomaly model",
        },
        {
            "name": "Rule Engine",
            "purpose": "Explainable risk rules and reason codes",
            "role": "Decision overlay",
        },
    ]

    context = {
        "users_total": users_total,
        "analysts_total": analysts_total,
        "admins_total": admins_total,
        "open_cases": open_cases,
        "recent_audits": recent_audits,
        "active_model": active_model,
        "model_versions": model_versions,
        "ml_models_used": ml_models_used,
        "scoring_formula": "Final Score = 0.50*ML + 0.20*Anomaly + 0.30*Rules",
        "openai_enabled": openai_ready(),
        "openai_model": openai_model_name(),
    }
    return render(request, "dashboard/admin_panel.html", context)

# Create your views here.
