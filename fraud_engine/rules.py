from datetime import timedelta
from typing import Any

from django.db.models import Avg
from django.utils import timezone

from transactions.models import Transaction

RISKY_CATEGORIES = {"GAMBLING", "CRYPTO", "GIFT_CARDS", "UNKNOWN"}


def evaluate_rules(transaction: Transaction) -> tuple[float, list[dict[str, Any]]]:
    now = transaction.transaction_time or timezone.now()
    hits: list[dict[str, Any]] = []
    score = 0.0

    ten_minutes_ago = now - timedelta(minutes=10)
    velocity_count = Transaction.objects.filter(
        customer_id=transaction.customer_id,
        transaction_time__gte=ten_minutes_ago,
        transaction_time__lte=now,
    ).count()
    if velocity_count >= 4:
        hits.append(
            {
                "rule_key": "HIGH_VELOCITY",
                "description": "High transaction velocity in last 10 minutes",
                "weight": 0.22,
                "value": float(velocity_count),
            }
        )
        score += 0.22

    thirty_days_ago = now - timedelta(days=30)
    avg_amount = (
        Transaction.objects.filter(
            customer_id=transaction.customer_id,
            transaction_time__gte=thirty_days_ago,
            transaction_time__lte=now,
        ).exclude(pk=transaction.pk)
        .aggregate(avg=Avg("amount"))
        .get("avg")
    )
    current_amount = float(transaction.amount)
    baseline = float(avg_amount) if avg_amount else 0.0
    if baseline > 0 and current_amount > baseline * 2.5 and current_amount > 5000:
        hits.append(
            {
                "rule_key": "AMOUNT_SPIKE",
                "description": "Amount is significantly above customer baseline",
                "weight": 0.20,
                "value": round(current_amount / baseline, 2),
            }
        )
        score += 0.20

    previous_devices = Transaction.objects.filter(customer_id=transaction.customer_id).exclude(
        device_id=""
    )
    is_new_device = not previous_devices.filter(device_id=transaction.device_id).exists()
    if transaction.device_id and is_new_device and current_amount > 8000:
        hits.append(
            {
                "rule_key": "NEW_DEVICE_HIGH_AMOUNT",
                "description": "Large amount from unseen device",
                "weight": 0.15,
                "value": current_amount,
            }
        )
        score += 0.15

    frequent_state = (
        Transaction.objects.filter(customer_id=transaction.customer_id)
        .exclude(state="")
        .values_list("state", flat=True)
        .first()
    )
    if frequent_state and transaction.state and frequent_state != transaction.state and current_amount > 7000:
        hits.append(
            {
                "rule_key": "GEO_MISMATCH",
                "description": "State differs from recent customer pattern",
                "weight": 0.15,
                "value": 1.0,
            }
        )
        score += 0.15

    if transaction.previous_failed_attempts >= 3:
        hits.append(
            {
                "rule_key": "REPEATED_FAILURES",
                "description": "Multiple prior failed attempts",
                "weight": 0.10,
                "value": float(transaction.previous_failed_attempts),
            }
        )
        score += 0.10

    if transaction.merchant_category.upper() in RISKY_CATEGORIES:
        hits.append(
            {
                "rule_key": "RISKY_MERCHANT",
                "description": "Transaction in risky merchant category",
                "weight": 0.18,
                "value": 1.0,
            }
        )
        score += 0.18

    if transaction.is_international:
        hits.append(
            {
                "rule_key": "INTERNATIONAL_TRANSACTION",
                "description": "International transaction pattern detected",
                "weight": 0.18,
                "value": 1.0,
            }
        )
        score += 0.18

    return min(score, 1.0), hits
