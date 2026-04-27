from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("transactions", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="CSVIngestionRun",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file_name", models.CharField(db_index=True, max_length=255)),
                ("file_size", models.PositiveBigIntegerField(default=0)),
                ("total_rows", models.PositiveIntegerField(default=0)),
                ("processed_rows", models.PositiveIntegerField(default=0)),
                ("created_count", models.PositiveIntegerField(default=0)),
                ("updated_count", models.PositiveIntegerField(default=0)),
                ("failed_rows", models.PositiveIntegerField(default=0)),
                ("skipped_blank_rows", models.PositiveIntegerField(default=0)),
                ("error_count", models.PositiveIntegerField(default=0)),
                ("ingested_total_amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("ingested_avg_amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("ingested_max_amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("ingested_min_amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("ingested_unique_customers", models.PositiveIntegerField(default=0)),
                ("unknown_columns", models.JSONField(blank=True, default=list)),
                ("errors_preview", models.JSONField(blank=True, default=list)),
                ("rows_preview", models.JSONField(blank=True, default=list)),
                ("status_breakdown", models.JSONField(blank=True, default=list)),
                ("channel_breakdown", models.JSONField(blank=True, default=list)),
                ("risk_breakdown", models.JSONField(blank=True, default=list)),
                ("top_merchants", models.JSONField(blank=True, default=list)),
                ("ai_brief", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="csv_ingestion_runs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
    ]
