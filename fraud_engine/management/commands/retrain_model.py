from pathlib import Path

import pandas as pd
from django.core.management.base import BaseCommand, CommandError

from fraud_engine.dataset import build_training_features
from fraud_engine.ml import train_models_from_dataframe
from transactions.models import Transaction


class Command(BaseCommand):
    help = "Retrain models from labeled transactions currently in DB."

    def add_arguments(self, parser):
        parser.add_argument("--min-samples", type=int, default=300)

    def handle(self, *args, **options):
        min_samples = options["min_samples"]
        qs = Transaction.objects.exclude(label_is_fraud__isnull=True).values(
            "external_id",
            "customer_id",
            "customer_name",
            "amount",
            "currency",
            "channel",
            "merchant",
            "merchant_category",
            "state",
            "city",
            "ip_address",
            "device_id",
            "is_international",
            "previous_failed_attempts",
            "status",
            "transaction_time",
            "label_is_fraud",
        )
        rows = list(qs)
        if len(rows) < min_samples:
            raise CommandError(
                f"Need at least {min_samples} labeled rows to retrain. Found: {len(rows)}"
            )

        df = pd.DataFrame(rows)
        tmp = Path("data")
        tmp.mkdir(exist_ok=True)
        retrain_csv = tmp / "retrain_snapshot.csv"
        df.to_csv(retrain_csv, index=False)

        train_df = build_training_features(df)
        version = train_models_from_dataframe(train_df, notes=f"Retrained from DB ({len(rows)} rows)")
        self.stdout.write(self.style.SUCCESS(f"Retrained and activated version: {version.name}"))
