from django.conf import settings
from django.db import models
from django.utils import timezone


class CSVIngestionRun(models.Model):
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="csv_ingestion_runs",
    )
    file_name = models.CharField(max_length=255, db_index=True)
    file_size = models.PositiveBigIntegerField(default=0)
    total_rows = models.PositiveIntegerField(default=0)
    processed_rows = models.PositiveIntegerField(default=0)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    failed_rows = models.PositiveIntegerField(default=0)
    skipped_blank_rows = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    ingested_total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    ingested_avg_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    ingested_max_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    ingested_min_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    ingested_unique_customers = models.PositiveIntegerField(default=0)
    unknown_columns = models.JSONField(default=list, blank=True)
    errors_preview = models.JSONField(default=list, blank=True)
    rows_preview = models.JSONField(default=list, blank=True)
    status_breakdown = models.JSONField(default=list, blank=True)
    channel_breakdown = models.JSONField(default=list, blank=True)
    risk_breakdown = models.JSONField(default=list, blank=True)
    top_merchants = models.JSONField(default=list, blank=True)
    ai_brief = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.file_name} ({self.created_at:%d %b %Y %H:%M})"


class Transaction(models.Model):
    CHANNEL_UPI = "UPI"
    CHANNEL_CARD = "CARD"
    CHANNEL_NETBANKING = "NETBANKING"
    CHANNEL_WALLET = "WALLET"
    CHANNEL_CHOICES = [
        (CHANNEL_UPI, "UPI"),
        (CHANNEL_CARD, "Card"),
        (CHANNEL_NETBANKING, "Net Banking"),
        (CHANNEL_WALLET, "Wallet"),
    ]

    STATUS_PENDING = "PENDING"
    STATUS_SUCCESS = "SUCCESS"
    STATUS_FAILED = "FAILED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
    ]

    external_id = models.CharField(max_length=64, unique=True)
    customer_id = models.CharField(max_length=64, db_index=True)
    customer_name = models.CharField(max_length=120, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, db_index=True)
    currency = models.CharField(max_length=3, default="INR")
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES, db_index=True)
    merchant = models.CharField(max_length=120)
    merchant_category = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    device_id = models.CharField(max_length=120, blank=True)
    is_international = models.BooleanField(default=False)
    previous_failed_attempts = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    label_is_fraud = models.BooleanField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    transaction_time = models.DateTimeField(default=timezone.now, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-transaction_time"]
        indexes = [
            models.Index(fields=["customer_id", "transaction_time"]),
            models.Index(fields=["channel", "transaction_time"]),
            models.Index(fields=["merchant", "transaction_time"]),
        ]

    def __str__(self) -> str:
        return f"{self.external_id} ({self.customer_id})"

# Create your models here.
