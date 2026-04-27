from pathlib import Path

import pandas as pd
from django.core.management.base import BaseCommand, CommandError

from fraud_engine.dataset import build_training_features
from fraud_engine.ml import train_models_from_dataframe


class Command(BaseCommand):
    help = "Train XGBoost + IsolationForest fraud models from CSV data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv",
            default="data/sample_transactions_india.csv",
            help="Path to source transactions CSV.",
        )

    def handle(self, *args, **options):
        csv_path = Path(options["csv"])
        if not csv_path.exists():
            raise CommandError(f"CSV file not found: {csv_path}")

        raw_df = pd.read_csv(csv_path)
        train_df = build_training_features(raw_df)
        version = train_models_from_dataframe(train_df, notes=f"Training from {csv_path.name}")

        self.stdout.write(self.style.SUCCESS(f"Trained and activated model version: {version.name}"))
        self.stdout.write(self.style.SUCCESS(f"Metrics: {version.metrics}"))
