from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("transactions", "0002_csvingestionrun"),
        ("fraud_engine", "0002_fraudscoreevent_ingest_source"),
    ]

    operations = [
        migrations.AddField(
            model_name="fraudscoreevent",
            name="csv_ingestion_run",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="score_events",
                to="transactions.csvingestionrun",
            ),
        ),
    ]
