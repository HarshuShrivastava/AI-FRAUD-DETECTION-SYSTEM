from django.contrib import admin

from fraud_engine.models import FraudScoreEvent, ModelVersion, RuleHit


@admin.register(ModelVersion)
class ModelVersionAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)


class RuleHitInline(admin.TabularInline):
    model = RuleHit
    extra = 0
    readonly_fields = ("rule_key", "description", "weight", "value")


@admin.register(FraudScoreEvent)
class FraudScoreEventAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "transaction",
        "ingest_source",
        "csv_file_name",
        "risk_band",
        "final_score",
        "ml_probability",
        "rule_score",
        "scored_at",
    )
    list_filter = ("risk_band", "is_alerted", "ingest_source")
    search_fields = ("transaction__external_id", "transaction__customer_id")
    inlines = [RuleHitInline]
    list_select_related = ("transaction", "csv_ingestion_run")

    @admin.display(description="CSV File")
    def csv_file_name(self, obj):
        if obj.csv_ingestion_run:
            return obj.csv_ingestion_run.file_name
        return "-"

# Register your models here.
