from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from transactions.models import Transaction
from transactions.services import ingest_csv_file, ingest_transaction


class TransactionIngestionTests(TestCase):
    def test_ingest_transaction_create(self):
        payload = {
            "external_id": "TXN-INGEST-1",
            "customer_id": "CUST-ING-1",
            "amount": "2499.00",
            "currency": "INR",
            "channel": "UPI",
            "merchant": "FreshBasket",
            "merchant_category": "GROCERY",
            "state": "Maharashtra",
            "city": "Mumbai",
            "ip_address": "10.1.1.1",
            "device_id": "DEV-1",
            "is_international": 0,
            "previous_failed_attempts": 0,
            "status": "SUCCESS",
            "transaction_time": timezone.now().isoformat(),
        }
        result = ingest_transaction(payload, auto_score=False)
        self.assertTrue(result["created"])
        self.assertEqual(Transaction.objects.count(), 1)

    def test_ingest_csv_file_summary_success(self):
        csv_content = (
            "external_id,customer_id,amount,currency,channel,merchant,merchant_category,state,city,ip_address,"
            "device_id,is_international,previous_failed_attempts,status,transaction_time,notes\n"
            "TXN-CSV-001,CUST-CSV-01,2500,INR,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.1.1.1,DEV-01,0,0,SUCCESS,"
            "2026-03-01T10:00:00+05:30,first\n"
            "TXN-CSV-002,CUST-CSV-02,7200,INR,CARD,MegaCart,E_COMMERCE,Delhi,New Delhi,10.1.1.2,DEV-02,0,1,PENDING,"
            "2026-03-01T11:00:00+05:30,second\n"
            "\n"
        )
        uploaded = SimpleUploadedFile("good.csv", csv_content.encode("utf-8"), content_type="text/csv")
        result = ingest_csv_file(uploaded, auto_score=False)

        self.assertEqual(result["created"], 2)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["processed_rows"], 2)
        self.assertEqual(result["failed_rows"], 0)
        self.assertGreaterEqual(result["skipped_blank_rows"], 0)
        self.assertIn("notes", result["unknown_columns"])

    def test_ingest_csv_file_validation_failure(self):
        csv_content = (
            "external_id,customer_id,amount,currency,channel,merchant,merchant_category,state,city,ip_address,"
            "device_id,is_international,previous_failed_attempts,status,transaction_time\n"
            "TXN-ERR-100,CUST-ERR-1,1000,INR,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.1.2.1,DEV-ERR-1,0,0,SUCCESS,"
            "2026-03-01T12:00:00+05:30\n"
            "TXN-ERR-200,CUST-ERR-2,-500,INR,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.1.2.2,DEV-ERR-2,0,0,SUCCESS,"
            "2026-03-01T12:30:00+05:30\n"
            "TXN-ERR-300,CUST-ERR-3,900,USD,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.1.2.3,DEV-ERR-3,0,0,SUCCESS,"
            "2026-03-01T13:00:00+05:30\n"
        )
        uploaded = SimpleUploadedFile("bad.csv", csv_content.encode("utf-8"), content_type="text/csv")
        result = ingest_csv_file(uploaded, auto_score=False)

        self.assertEqual(result["created"], 1)
        self.assertEqual(result["failed_rows"], 2)
        self.assertEqual(len(result["errors"]), 2)
# Create your tests here.
