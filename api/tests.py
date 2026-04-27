from django.conf import settings
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from fraud_engine.models import FraudScoreEvent
from transactions.models import Transaction


class ApiFlowTests(TestCase):
    def setUp(self):
        self.analyst = User.objects.create_user(
            username="analyst-api", password="pass12345", role="analyst"
        )
        self.guest_user = User.objects.create_user(
            username="guest", password="pass12345", role="analyst"
        )
        self.guest_user.role = "guest"
        self.guest_user.save(update_fields=["role"])

    def login_analyst(self):
        self.client.login(username="analyst-api", password="pass12345")

    def test_ingest_and_score_flow(self):
        self.login_analyst()
        payload = {
            "external_id": "TXN-API-1",
            "customer_id": "CUST-API-1",
            "amount": "45000",
            "currency": "INR",
            "channel": "CARD",
            "merchant": "CryptoHub",
            "merchant_category": "CRYPTO",
            "state": "Delhi",
            "city": "New Delhi",
            "ip_address": "10.5.5.5",
            "device_id": "DEV-API-1",
            "is_international": True,
            "previous_failed_attempts": 4,
            "status": "PENDING",
            "transaction_time": timezone.now().isoformat(),
        }
        res = self.client.post(
            reverse("api_transactions_ingest"),
            data=payload,
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Transaction.objects.count(), 1)
        self.assertEqual(FraudScoreEvent.objects.count(), 1)

    def test_csv_upload_validation(self):
        self.login_analyst()
        bad_csv = "external_id,customer_id,amount\nTXN-1,CUST-1,100\n"
        uploaded = SimpleUploadedFile("bad.csv", bad_csv.encode("utf-8"), content_type="text/csv")
        res = self.client.post(reverse("api_transactions_upload_csv"), data={"file": uploaded})
        self.assertEqual(res.status_code, 207)
        self.assertIn("Missing columns", res.json()["errors"][0])

    def test_unauthenticated_blocked(self):
        res = self.client.get(reverse("api_alerts"))
        self.assertEqual(res.status_code, 403)

    def test_role_based_access_denied_for_guest(self):
        self.client.login(username="guest", password="pass12345")
        res = self.client.get(reverse("api_alerts"))
        self.assertEqual(res.status_code, 403)

    def test_api_key_can_access_ingest_endpoint(self):
        payload = {
            "external_id": "TXN-API-KEY-1",
            "customer_id": "CUST-API-KEY-1",
            "amount": "3200",
            "currency": "INR",
            "channel": "UPI",
            "merchant": "FreshBasket",
            "merchant_category": "GROCERY",
            "state": "Maharashtra",
            "city": "Mumbai",
            "ip_address": "10.25.25.25",
            "device_id": "DEV-API-KEY-1",
            "is_international": False,
            "previous_failed_attempts": 0,
            "status": "SUCCESS",
            "transaction_time": timezone.now().isoformat(),
        }
        res = self.client.post(
            reverse("api_transactions_ingest"),
            data=payload,
            content_type="application/json",
            HTTP_X_API_KEY=settings.PROJECT_API_KEY,
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Transaction.objects.filter(external_id="TXN-API-KEY-1").count(), 1)

    def test_invalid_api_key_is_rejected(self):
        res = self.client.get(reverse("api_alerts"), HTTP_X_API_KEY="wrong-key")
        self.assertEqual(res.status_code, 403)
# Create your tests here.
