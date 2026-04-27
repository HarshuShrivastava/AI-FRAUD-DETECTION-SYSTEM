from __future__ import annotations

import random
from datetime import timedelta

import pandas as pd
from django.utils import timezone

from fraud_engine.ml import CATEGORY_MAP, CHANNEL_MAP

INDIAN_STATES = [
    ("Maharashtra", "Mumbai"),
    ("Karnataka", "Bengaluru"),
    ("Delhi", "New Delhi"),
    ("Tamil Nadu", "Chennai"),
    ("Telangana", "Hyderabad"),
    ("West Bengal", "Kolkata"),
    ("Gujarat", "Ahmedabad"),
    ("Uttar Pradesh", "Lucknow"),
]

MERCHANTS = [
    ("FreshBasket", "GROCERY"),
    ("PowerBill", "UTILITY"),
    ("TravelSetGo", "TRAVEL"),
    ("MegaCart", "E_COMMERCE"),
    ("BetArena", "GAMBLING"),
    ("CryptoHub", "CRYPTO"),
    ("Giftly", "GIFT_CARDS"),
]

CHANNELS = ["UPI", "CARD", "NETBANKING", "WALLET"]


def _weighted_bool(p_true: float) -> bool:
    return random.random() < p_true


def generate_synthetic_transactions(n: int = 2500, seed: int = 42) -> pd.DataFrame:
    random.seed(seed)
    base_time = timezone.now() - timedelta(days=45)
    rows: list[dict] = []
    customer_devices: dict[str, set[str]] = {}
    customer_home_state: dict[str, str] = {}

    for i in range(1, n + 1):
        customer_id = f"CUST-{random.randint(1000, 1450)}"
        customer_devices.setdefault(customer_id, {f"DEV-{random.randint(100, 999)}"})
        customer_home_state.setdefault(customer_id, random.choice(INDIAN_STATES)[0])

        channel = random.choice(CHANNELS)
        merchant, category = random.choice(MERCHANTS)
        state, city = random.choice(INDIAN_STATES)
        home_state = customer_home_state[customer_id]
        is_geo_mismatch = state != home_state
        is_risky_category = category in {"GAMBLING", "CRYPTO", "GIFT_CARDS"}
        is_international = _weighted_bool(0.08)
        failed_attempts = random.randint(0, 6)

        base_amount = random.uniform(150, 7000)
        if is_risky_category:
            base_amount *= random.uniform(1.2, 3.4)
        if is_international:
            base_amount *= random.uniform(1.1, 2.1)
        amount = round(base_amount, 2)

        known_devices = customer_devices[customer_id]
        if _weighted_bool(0.22):
            device_id = f"DEV-{random.randint(1000, 4999)}"
        else:
            device_id = random.choice(list(known_devices))
        known_devices.add(device_id)

        transaction_time = base_time + timedelta(minutes=random.randint(0, 60 * 24 * 45))
        hour = transaction_time.hour
        odd_hour = hour <= 5 or hour >= 23

        fraud_score = 0
        fraud_score += 28 if is_risky_category else 0
        fraud_score += 20 if amount > 12000 else 0
        fraud_score += 16 if failed_attempts >= 3 else 0
        fraud_score += 12 if is_international else 0
        fraud_score += 10 if is_geo_mismatch else 0
        fraud_score += 8 if odd_hour else 0
        fraud_score += 10 if device_id not in list(known_devices)[:1] else 0
        fraud_label = 1 if fraud_score + random.randint(-8, 12) >= 40 else 0

        rows.append(
            {
                "external_id": f"TXN-{i:07d}",
                "customer_id": customer_id,
                "customer_name": f"Customer {customer_id[-3:]}",
                "amount": amount,
                "currency": "INR",
                "channel": channel,
                "merchant": merchant,
                "merchant_category": category,
                "state": state,
                "city": city,
                "ip_address": f"10.{random.randint(1, 254)}.{random.randint(1, 254)}.{random.randint(1, 254)}",
                "device_id": device_id,
                "is_international": int(is_international),
                "previous_failed_attempts": failed_attempts,
                "status": random.choice(["SUCCESS", "SUCCESS", "PENDING", "FAILED"]),
                "transaction_time": transaction_time.isoformat(),
                "label_is_fraud": fraud_label,
            }
        )
    return pd.DataFrame(rows).sort_values(by="transaction_time")


def build_training_features(df_raw: pd.DataFrame) -> pd.DataFrame:
    df = df_raw.copy()
    df["transaction_time"] = pd.to_datetime(df["transaction_time"])
    df = df.sort_values(by=["customer_id", "transaction_time"]).reset_index(drop=True)
    df["amount"] = df["amount"].astype(float)

    df["channel_code"] = df["channel"].map(CHANNEL_MAP).fillna(0).astype(float)
    df["merchant_category_code"] = (
        df["merchant_category"].str.upper().map(CATEGORY_MAP).fillna(CATEGORY_MAP["UNKNOWN"]).astype(float)
    )
    df["hour_of_day"] = df["transaction_time"].dt.hour.astype(float)
    df["is_international"] = df["is_international"].astype(float)
    df["failed_attempts"] = df["previous_failed_attempts"].astype(float)
    df["is_fraud"] = df["label_is_fraud"].astype(int)

    df["customer_txn_count"] = df.groupby("customer_id").cumcount().astype(float)
    df["customer_avg_amount"] = (
        df.groupby("customer_id")["amount"].expanding().mean().shift(1).reset_index(level=0, drop=True)
    )
    df["customer_avg_amount"] = df["customer_avg_amount"].fillna(df["amount"])
    df["amount_deviation"] = (df["amount"] / df["customer_avg_amount"].replace(0, 1)).astype(float)
    first_device = df.groupby("customer_id")["device_id"].transform("first")
    df["is_new_device"] = (df["device_id"] != first_device).astype(float)

    return df[
        [
            "amount",
            "failed_attempts",
            "is_international",
            "channel_code",
            "merchant_category_code",
            "hour_of_day",
            "customer_txn_count",
            "amount_deviation",
            "is_new_device",
            "is_fraud",
        ]
    ].copy()
