from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fraud_engine", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="fraudscoreevent",
            name="ingest_source",
            field=models.CharField(
                choices=[
                    ("csv_upload", "CSV Upload"),
                    ("quick_score", "Quick Score"),
                    ("api", "API"),
                ],
                db_index=True,
                default="csv_upload",
                max_length=20,
            ),
        ),
    ]

