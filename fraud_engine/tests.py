import os
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from config.env import load_env_file
from fraud_engine.dataset import build_training_features, generate_synthetic_transactions
from fraud_engine.openai_service import OpenAIIntegrationError, _validate_openai_api_key
from fraud_engine.rules import evaluate_rules
from fraud_engine.ml import load_active_models
from fraud_engine.models import ModelVersion
from fraud_engine.services import score_transaction
from transactions.models import Transaction
from sklearn.exceptions import InconsistentVersionWarning


class RuleEngineTests(TestCase):
    def test_velocity_rule_triggers(self):
        now = timezone.now()
        for i in range(4):
            Transaction.objects.create(
                external_id=f"TXN-V-{i}",
                customer_id="CUST-VEL",
                amount=1200,
                currency="INR",
                channel="UPI",
                merchant="FreshBasket",
                merchant_category="GROCERY",
                state="Maharashtra",
                city="Mumbai",
                device_id="DEV-11",
                transaction_time=now,
                status="SUCCESS",
            )

        tx = Transaction.objects.create(
            external_id="TXN-V-NEW",
            customer_id="CUST-VEL",
            amount=1800,
            currency="INR",
            channel="UPI",
            merchant="FreshBasket",
            merchant_category="GROCERY",
            state="Maharashtra",
            city="Mumbai",
            device_id="DEV-11",
            transaction_time=now,
            status="SUCCESS",
        )
        score, hits = evaluate_rules(tx)
        self.assertGreater(score, 0.2)
        self.assertIn("HIGH_VELOCITY", [h["rule_key"] for h in hits])

    def test_score_band_high_or_critical_for_risky_transaction(self):
        user = User.objects.create_user(username="ops1", password="x", role="analyst")
        tx = Transaction.objects.create(
            external_id="TXN-RISK-1",
            customer_id="CUST-RISK",
            amount=85000,
            currency="INR",
            channel="CARD",
            merchant="CryptoHub",
            merchant_category="CRYPTO",
            state="Delhi",
            city="New Delhi",
            device_id="DEV-NEW",
            is_international=True,
            previous_failed_attempts=5,
            transaction_time=timezone.now(),
            status="PENDING",
        )
        result = score_transaction(tx, actor=user)
        self.assertIn(result.event.risk_band, ["High", "Critical"])
        self.assertTrue(result.event.reason_codes)


class DatasetPrepTests(TestCase):
    def test_training_feature_generation(self):
        raw = generate_synthetic_transactions(n=50, seed=12)
        features = build_training_features(raw)
        expected_columns = {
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
        self.assertEqual(set(features.columns), expected_columns)
        self.assertFalse(features.isna().any().any())


class OpenAIConfigTests(TestCase):
    def test_load_env_file_overrides_conflicting_system_value(self):
        temp_dir = Path(settings.BASE_DIR) / ".runtime" / "test_env_loader"
        temp_dir.mkdir(parents=True, exist_ok=True)
        env_path = temp_dir / ".env"
        try:
            env_path.write_text("OPENAI_API_KEY=sk-test-from-dotenv\n", encoding="utf-8")

            with patch.dict(os.environ, {"OPENAI_API_KEY": "AIza-conflicting-system-key"}):
                load_env_file(Path(temp_dir))
                self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-test-from-dotenv")
        finally:
            if env_path.exists():
                env_path.unlink()

    def test_google_style_key_is_rejected_before_request(self):
        with self.assertRaises(OpenAIIntegrationError) as ctx:
            _validate_openai_api_key("AIzaSyConflictingGoogleKey")

        self.assertIn("Google API key", str(ctx.exception))

    @patch("fraud_engine.openai_service._create_completion")
    def test_quota_error_falls_back_for_analyst_brief(self, mock_create_completion):
        from fraud_engine.openai_service import (
            OpenAIQuotaExceededError,
            generate_ai_analyst_brief,
        )

        user = User.objects.create_user(username="quotaanalyst", password="x", role="analyst")
        tx = Transaction.objects.create(
            external_id="TXN-QUOTA-1",
            customer_id="CUST-QUOTA",
            amount=42000,
            currency="INR",
            channel="CARD",
            merchant="CryptoHub",
            merchant_category="CRYPTO",
            state="Delhi",
            city="New Delhi",
            device_id="DEV-QUOTA",
            is_international=True,
            previous_failed_attempts=3,
            transaction_time=timezone.now(),
            status="PENDING",
        )
        event = score_transaction(tx, actor=user).event
        mock_create_completion.side_effect = OpenAIQuotaExceededError("quota")

        result = generate_ai_analyst_brief(event)

        self.assertEqual(result["model"], "Local Fraud Copilot Fallback")
        self.assertIn("Verdict:", result["text"])

    @patch("fraud_engine.openai_service._create_completion")
    def test_quota_error_falls_back_for_csv_brief(self, mock_create_completion):
        from fraud_engine.openai_service import (
            OpenAIQuotaExceededError,
            generate_ai_csv_ingestion_brief,
        )

        mock_create_completion.side_effect = OpenAIQuotaExceededError("quota")
        summary = {
            "processed_rows": 18,
            "failed_rows": 2,
            "risk_breakdown": [
                {"label": "Low", "count": 10},
                {"label": "Medium", "count": 5},
                {"label": "High", "count": 3},
            ],
            "channel_breakdown": [
                {"label": "UPI", "count": 8, "amount": 25000},
                {"label": "CARD", "count": 6, "amount": 48000},
            ],
            "top_merchants": [
                {"merchant": "BetArena", "count": 2, "amount": 30000},
                {"merchant": "MegaCart", "count": 4, "amount": 18000},
            ],
        }

        result = generate_ai_csv_ingestion_brief(summary)

        self.assertEqual(result["model"], "Local Fraud Copilot Fallback")
        self.assertIn("Batch Verdict:", result["text"])


class ModelCompatibilityTests(TestCase):
    @patch("fraud_engine.ml._auto_rebuild_incompatible_model")
    @patch("fraud_engine.ml.joblib.load")
    def test_load_active_models_auto_rebuilds_on_sklearn_version_warning(
        self,
        mock_joblib_load,
        mock_auto_rebuild,
    ):
        active_version = ModelVersion.objects.create(
            name="legacy-model",
            supervised_model_path="legacy-xgb.joblib",
            anomaly_model_path="legacy-iso.joblib",
            feature_order=["amount"],
            metrics={"roc_auc": 0.81, "pr_auc": 0.63},
            is_active=True,
        )

        rebuilt_version = ModelVersion(
            name="rebuilt-model",
            supervised_model_path="rebuilt-xgb.joblib",
            anomaly_model_path="rebuilt-iso.joblib",
            feature_order=["amount"],
            metrics={"roc_auc": 0.85, "pr_auc": 0.68},
            is_active=True,
        )
        mock_joblib_load.side_effect = InconsistentVersionWarning(
            estimator_name="IsolationForest",
            current_sklearn_version="1.7.1",
            original_sklearn_version="1.8.0",
        )
        mock_auto_rebuild.return_value = (rebuilt_version, object(), object())

        version, supervised, anomaly = load_active_models()

        self.assertEqual(active_version.name, "legacy-model")
        self.assertEqual(version.name, "rebuilt-model")
        self.assertIsNotNone(supervised)
        self.assertIsNotNone(anomaly)
        mock_auto_rebuild.assert_called_once()
# Create your tests here.
