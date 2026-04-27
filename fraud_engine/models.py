from django.db import models
from django.conf import settings


class ModelVersion(models.Model):
    name = models.CharField(max_length=100)
    supervised_model_path = models.CharField(max_length=255)
    anomaly_model_path = models.CharField(max_length=255)
    feature_order = models.JSONField(default=list)
    metrics = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False, db_index=True)
    notes = models.TextField(blank=True)
    trained_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="trained_models",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({'active' if self.is_active else 'inactive'})"


class FraudScoreEvent(models.Model):
    RISK_LOW = "Low"
    RISK_MEDIUM = "Medium"
    RISK_HIGH = "High"
    RISK_CRITICAL = "Critical"
    RISK_CHOICES = [
        (RISK_LOW, "Low"),
        (RISK_MEDIUM, "Medium"),
        (RISK_HIGH, "High"),
        (RISK_CRITICAL, "Critical"),
    ]

    SOURCE_CSV_UPLOAD = "csv_upload"
    SOURCE_QUICK_SCORE = "quick_score"
    SOURCE_API = "api"
    SOURCE_CHOICES = [
        (SOURCE_CSV_UPLOAD, "CSV Upload"),
        (SOURCE_QUICK_SCORE, "Quick Score"),
        (SOURCE_API, "API"),
    ]

    transaction = models.ForeignKey(
        "transactions.Transaction", on_delete=models.CASCADE, related_name="scores"
    )
    csv_ingestion_run = models.ForeignKey(
        "transactions.CSVIngestionRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="score_events",
    )
    model_version = models.ForeignKey(
        ModelVersion, on_delete=models.SET_NULL, null=True, blank=True, related_name="scores"
    )
    ml_probability = models.FloatField(default=0.0)
    anomaly_score = models.FloatField(default=0.0)
    rule_score = models.FloatField(default=0.0)
    final_score = models.FloatField(default=0.0, db_index=True)
    risk_band = models.CharField(max_length=20, choices=RISK_CHOICES, db_index=True)
    reason_codes = models.JSONField(default=list)
    top_features = models.JSONField(default=dict)
    scored_at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_alerted = models.BooleanField(default=False)
    ingest_source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default=SOURCE_CSV_UPLOAD,
        db_index=True,
    )

    class Meta:
        ordering = ["-scored_at"]


class RuleHit(models.Model):
    score_event = models.ForeignKey(
        FraudScoreEvent, on_delete=models.CASCADE, related_name="rule_hits"
    )
    rule_key = models.CharField(max_length=80)
    description = models.CharField(max_length=255)
    weight = models.FloatField(default=0.0)
    value = models.FloatField(default=0.0)

# Create your models here.
