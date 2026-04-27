from pathlib import Path

from django.core.management.base import BaseCommand

from fraud_engine.dataset import generate_synthetic_transactions
from transactions.models import Transaction


class Command(BaseCommand):
    help = "Generate sample Indian transaction CSV and optionally load it into DB."

    def add_arguments(self, parser):
        parser.add_argument("--rows", type=int, default=1200)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--load-db", action="store_true")

    def handle(self, *args, **options):
        rows = options["rows"]
        seed = options["seed"]
        load_db = options["load_db"]
        df = generate_synthetic_transactions(n=rows, seed=seed)

        data_dir = Path("data")
        data_dir.mkdir(parents=True, exist_ok=True)
        output = data_dir / "sample_transactions_india.csv"
        df.to_csv(output, index=False)
        self.stdout.write(self.style.SUCCESS(f"Sample CSV created: {output} ({len(df)} rows)"))

        if load_db:
            created = 0
            for record in df.to_dict("records"):
                txn, was_created = Transaction.objects.get_or_create(
                    external_id=record["external_id"],
                    defaults={
                        "customer_id": record["customer_id"],
                        "customer_name": record["customer_name"],
                        "amount": record["amount"],
                        "currency": record["currency"],
                        "channel": record["channel"],
                        "merchant": record["merchant"],
                        "merchant_category": record["merchant_category"],
                        "state": record["state"],
                        "city": record["city"],
                        "ip_address": record["ip_address"],
                        "device_id": record["device_id"],
                        "is_international": bool(record["is_international"]),
                        "previous_failed_attempts": record["previous_failed_attempts"],
                        "status": record["status"],
                        "transaction_time": record["transaction_time"],
                        "label_is_fraud": bool(record["label_is_fraud"]),
                    },
                )
                if was_created:
                    created += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"Loaded {created} transactions into database ({len(df) - created} existing skipped)."
                )
            )
