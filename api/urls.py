from django.urls import path

from api.views import (
    ActiveModelView,
    AlertDetailView,
    AlertListView,
    CaseDetailView,
    CaseListView,
    TransactionIngestView,
    TransactionScoreView,
    TransactionUploadCSVView,
)

urlpatterns = [
    path("transactions/ingest", TransactionIngestView.as_view(), name="api_transactions_ingest"),
    path("transactions/score", TransactionScoreView.as_view(), name="api_transactions_score"),
    path(
        "transactions/upload-csv",
        TransactionUploadCSVView.as_view(),
        name="api_transactions_upload_csv",
    ),
    path("alerts", AlertListView.as_view(), name="api_alerts"),
    path("alerts/<int:alert_id>", AlertDetailView.as_view(), name="api_alert_detail"),
    path("cases", CaseListView.as_view(), name="api_cases"),
    path("cases/<int:case_id>", CaseDetailView.as_view(), name="api_case_detail"),
    path("models/active", ActiveModelView.as_view(), name="api_active_model"),
]
