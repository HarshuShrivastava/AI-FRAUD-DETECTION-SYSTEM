from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import shutil
import warnings

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.db.models import Avg, Count
from sklearn.ensemble import IsolationForest
from sklearn.exceptions import InconsistentVersionWarning
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

try:
    from xgboost import XGBClassifier
except Exception:  # pragma: no cover - fallback when xgboost is unavailable
    from sklearn.ensemble import GradientBoostingClassifier as XGBClassifier  # type: ignore

from fraud_engine.models import ModelVersion
from transactions.models import Transaction

CHANNEL_MAP = {"UPI": 0, "CARD": 1, "NETBANKING": 2, "WALLET": 3}
CATEGORY_MAP = {
    "GROCERY": 0,
    "UTILITY": 1,
    "E_COMMERCE": 2,
    "TRAVEL": 3,
    "GAMBLING": 4,
    "CRYPTO": 5,
    "GIFT_CARDS": 6,
    "UNKNOWN": 7,
}


@dataclass
class FeatureBundle:
    feature_order: list[str]
    vector: dict[str, float]


def ensure_model_store() -> Path:
    configured_store = Path(settings.FRAUD_MODEL_STORE)
    try:
        configured_store.mkdir(parents=True, exist_ok=True)
        probe = configured_store / ".model_store_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return configured_store
    except OSError:
        fallback_store = Path(settings.BASE_DIR) / ".runtime" / "model_store"
        fallback_store.mkdir(parents=True, exist_ok=True)
        if configured_store.exists() and not any(fallback_store.iterdir()):
            for item in configured_store.glob("*"):
                if item.is_file():
                    try:
                        shutil.copy2(item, fallback_store / item.name)
                    except OSError:
                        pass
        return fallback_store


def _safe_float(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def extract_features(transaction: Transaction) -> FeatureBundle:
    customer_qs = Transaction.objects.filter(customer_id=transaction.customer_id)
    customer_avg = customer_qs.aggregate(avg=Avg("amount")).get("avg")
    customer_txn_count = customer_qs.aggregate(cnt=Count("id")).get("cnt") or 0
    first_device_seen = customer_qs.exclude(device_id="").filter(device_id=transaction.device_id).exists()

    amount = _safe_float(transaction.amount)
    avg_amount = _safe_float(customer_avg, fallback=amount if amount > 0 else 1.0)
    amount_deviation = amount / avg_amount if avg_amount else amount

    feature_dict = {
        "amount": amount,
        "failed_attempts": float(transaction.previous_failed_attempts),
        "is_international": 1.0 if transaction.is_international else 0.0,
        "channel_code": float(CHANNEL_MAP.get(transaction.channel, 0)),
        "merchant_category_code": float(
            CATEGORY_MAP.get(transaction.merchant_category.upper(), CATEGORY_MAP["UNKNOWN"])
        ),
        "hour_of_day": float(transaction.transaction_time.hour),
        "customer_txn_count": float(customer_txn_count),
        "amount_deviation": float(amount_deviation),
        "is_new_device": 0.0 if first_device_seen else 1.0,
    }
    feature_order = list(feature_dict.keys())
    return FeatureBundle(feature_order=feature_order, vector=feature_dict)


def _build_xgb(random_state: int = 42):
    if XGBClassifier.__name__ == "XGBClassifier":
        return XGBClassifier(
            n_estimators=180,
            max_depth=5,
            learning_rate=0.08,
            subsample=0.9,
            colsample_bytree=0.9,
            eval_metric="logloss",
            random_state=random_state,
        )
    return XGBClassifier(random_state=random_state)


def train_models_from_dataframe(
    df: pd.DataFrame, trained_by=None, notes: str = "CSV bootstrap training"
) -> ModelVersion:
    expected = {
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
    }
    missing = expected - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns for training: {sorted(missing)}")

    feature_order = [c for c in df.columns if c != "is_fraud"]
    X = df[feature_order]
    y = df["is_fraud"].astype(int)
    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    supervised_model = _build_xgb()
    supervised_model.fit(X_train, y_train)

    anomaly_model = IsolationForest(
        n_estimators=120,
        contamination=0.08,
        random_state=42,
    )
    anomaly_model.fit(X_train)

    val_scores = supervised_model.predict_proba(X_val)[:, 1]
    metrics = {
        "roc_auc": float(roc_auc_score(y_val, val_scores)),
        "pr_auc": float(average_precision_score(y_val, val_scores)),
        "sample_size": int(len(df)),
    }
    if metrics["roc_auc"] < 0.65 or metrics["pr_auc"] < 0.30:
        raise ValueError(
            f"Model quality gate failed: roc_auc={metrics['roc_auc']:.3f}, pr_auc={metrics['pr_auc']:.3f}"
        )

    model_store = ensure_model_store()
    version_name = f"fraud-hybrid-{ModelVersion.objects.count() + 1}"
    sup_path = model_store / f"{version_name}-xgb.joblib"
    ano_path = model_store / f"{version_name}-iso.joblib"
    joblib.dump(supervised_model, sup_path)
    joblib.dump(anomaly_model, ano_path)

    ModelVersion.objects.filter(is_active=True).update(is_active=False)
    version = ModelVersion.objects.create(
        name=version_name,
        supervised_model_path=str(sup_path),
        anomaly_model_path=str(ano_path),
        feature_order=feature_order,
        metrics=metrics,
        notes=notes,
        trained_by=trained_by,
        is_active=True,
    )
    return version


def _auto_rebuild_incompatible_model(reason: str) -> tuple[ModelVersion | None, Any | None, Any | None]:
    from fraud_engine.dataset import build_training_features

    sample_csv = Path(settings.BASE_DIR) / "data" / "sample_transactions_india.csv"
    if not sample_csv.exists():
        return None, None, None

    raw_df = pd.read_csv(sample_csv)
    train_df = build_training_features(raw_df)
    version = train_models_from_dataframe(
        train_df,
        notes=f"Auto-rebuilt for sklearn compatibility: {reason[:180]}",
    )
    supervised = joblib.load(version.supervised_model_path)
    anomaly = joblib.load(version.anomaly_model_path)
    return version, supervised, anomaly


def load_active_models() -> tuple[ModelVersion | None, Any | None, Any | None]:
    version = ModelVersion.objects.filter(is_active=True).first()
    if not version:
        return None, None, None
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("error", category=InconsistentVersionWarning)
            supervised = joblib.load(version.supervised_model_path)
            anomaly = joblib.load(version.anomaly_model_path)
        return version, supervised, anomaly
    except InconsistentVersionWarning as exc:
        rebuilt_version, rebuilt_supervised, rebuilt_anomaly = _auto_rebuild_incompatible_model(
            str(exc)
        )
        if rebuilt_version and rebuilt_supervised and rebuilt_anomaly:
            return rebuilt_version, rebuilt_supervised, rebuilt_anomaly
        return None, None, None


def row_from_feature_bundle(bundle: FeatureBundle) -> pd.DataFrame:
    return pd.DataFrame([[bundle.vector[f] for f in bundle.feature_order]], columns=bundle.feature_order)


def anomaly_to_risk(anomaly_model, row: pd.DataFrame) -> float:
    raw = float(anomaly_model.decision_function(row)[0])
    risk = 1 / (1 + np.exp(raw * 3.2))
    return float(np.clip(risk, 0.0, 1.0))
