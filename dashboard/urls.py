from django.urls import path

from dashboard.views import (
    admin_panel,
    download_all_sample_csv,
    download_sample_csv,
    home,
    quick_score_history_export,
    quick_score_history_page,
    quick_score_page,
    score_event_detail,
    transactions_export_csv,
    transactions_page,
)

app_name = "dashboard"

urlpatterns = [
    path("", home, name="home"),
    path("admin-panel/", admin_panel, name="admin_panel"),
    path("transactions/", transactions_page, name="transactions"),
    path("transactions/export/", transactions_export_csv, name="transactions_export"),
    path("transactions/sample/download-all/", download_all_sample_csv, name="download_all_sample_csv"),
    path(
        "transactions/sample/<str:filename>/download/",
        download_sample_csv,
        name="download_sample_csv",
    ),
    path("quick-score/", quick_score_page, name="quick_score"),
    path("quick-score/history/", quick_score_history_page, name="quick_score_history"),
    path(
        "quick-score/history/export/",
        quick_score_history_export,
        name="quick_score_history_export",
    ),
    path("scores/<int:event_id>/", score_event_detail, name="score_detail"),
]
