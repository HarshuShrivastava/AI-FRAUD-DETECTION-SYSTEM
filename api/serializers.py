from rest_framework import serializers

from cases.models import FraudAlert, InvestigationCase
from dashboard.utils import format_inr
from fraud_engine.models import FraudScoreEvent, ModelVersion
from transactions.models import Transaction


class TransactionSerializer(serializers.ModelSerializer):
    amount_inr = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id",
            "external_id",
            "customer_id",
            "customer_name",
            "amount",
            "amount_inr",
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
        ]

    def get_amount_inr(self, obj):
        return format_inr(obj.amount)


class FraudScoreEventSerializer(serializers.ModelSerializer):
    transaction = TransactionSerializer(read_only=True)
    ingest_source_display = serializers.CharField(source="get_ingest_source_display", read_only=True)

    class Meta:
        model = FraudScoreEvent
        fields = [
            "id",
            "transaction",
            "ml_probability",
            "anomaly_score",
            "rule_score",
            "final_score",
            "risk_band",
            "reason_codes",
            "top_features",
            "scored_at",
            "is_alerted",
            "ingest_source",
            "ingest_source_display",
        ]


class FraudAlertSerializer(serializers.ModelSerializer):
    transaction_external_id = serializers.CharField(source="transaction.external_id", read_only=True)

    class Meta:
        model = FraudAlert
        fields = [
            "id",
            "transaction",
            "transaction_external_id",
            "status",
            "severity",
            "title",
            "message",
            "assigned_to",
            "created_at",
            "updated_at",
        ]


class InvestigationCaseSerializer(serializers.ModelSerializer):
    alert_id = serializers.IntegerField(source="alert.id", read_only=True)
    transaction_external_id = serializers.CharField(
        source="alert.transaction.external_id", read_only=True
    )

    class Meta:
        model = InvestigationCase
        fields = [
            "id",
            "case_reference",
            "alert_id",
            "transaction_external_id",
            "status",
            "priority",
            "assigned_to",
            "resolution_outcome",
            "evidence_summary",
            "opened_at",
            "closed_at",
            "updated_at",
        ]


class ModelVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModelVersion
        fields = ["id", "name", "metrics", "is_active", "created_at", "notes"]
