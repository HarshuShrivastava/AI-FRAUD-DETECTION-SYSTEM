from django.contrib import admin

from cases.models import AuditLog, CaseNote, FraudAlert, InvestigationCase


class CaseNoteInline(admin.TabularInline):
    model = CaseNote
    extra = 0


@admin.register(FraudAlert)
class FraudAlertAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "transaction",
        "severity",
        "status",
        "assigned_to",
        "created_at",
    )
    list_filter = ("severity", "status")
    search_fields = ("transaction__external_id", "transaction__customer_id")


@admin.register(InvestigationCase)
class InvestigationCaseAdmin(admin.ModelAdmin):
    list_display = (
        "case_reference",
        "alert",
        "priority",
        "status",
        "assigned_to",
        "opened_at",
        "closed_at",
    )
    list_filter = ("priority", "status", "resolution_outcome")
    search_fields = ("case_reference", "alert__transaction__external_id")
    inlines = [CaseNoteInline]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "entity_type", "entity_id", "action", "actor", "created_at")
    list_filter = ("entity_type", "action")
    search_fields = ("entity_id", "action")
    readonly_fields = ("created_at",)

# Register your models here.
