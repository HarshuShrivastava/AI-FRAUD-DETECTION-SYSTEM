from django.contrib import admin

from transactions.models import CSVIngestionRun, Transaction


@admin.register(CSVIngestionRun)
class CSVIngestionRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "file_name",
        "uploaded_by",
        "processed_rows",
        "failed_rows",
        "ingested_total_amount",
        "created_at",
    )
    list_filter = ("created_at",)
    search_fields = ("file_name", "uploaded_by__username")
    readonly_fields = (
        "created_at",
        "unknown_columns",
        "errors_preview",
        "rows_preview",
        "status_breakdown",
        "channel_breakdown",
        "risk_breakdown",
        "top_merchants",
        "ai_brief",
    )


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "external_id",
        "customer_id",
        "amount",
        "currency",
        "channel",
        "status",
        "label_is_fraud",
        "latest_csv_file",
        "transaction_time",
    )
    search_fields = ("external_id", "customer_id", "merchant", "device_id")
    list_filter = ("channel", "status", "label_is_fraud", "is_international")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Latest CSV File")
    def latest_csv_file(self, obj):
        latest_score = (
            obj.scores.filter(
                ingest_source="csv_upload",
                csv_ingestion_run__isnull=False,
            )
            .select_related("csv_ingestion_run")
            .first()
        )
        if latest_score and latest_score.csv_ingestion_run:
            return latest_score.csv_ingestion_run.file_name
        return "-"

# Register your models here.
