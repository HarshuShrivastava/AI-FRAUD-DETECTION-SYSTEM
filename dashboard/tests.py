import io
import zipfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse

from accounts.models import User
from dashboard.utils import format_inr
from fraud_engine.models import FraudScoreEvent
from transactions.models import Transaction
from transactions.services import ingest_transaction


class DashboardUtilityTests(TestCase):
    def test_inr_format(self):
        self.assertEqual(format_inr(1234567), "₹12,34,567.00")
        self.assertEqual(format_inr(95.5), "₹95.50")


class DashboardViewTests(TestCase):
    def test_home_requires_auth(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertIn(response.status_code, [302, 403])

    def test_home_loads_for_analyst(self):
        user = User.objects.create_user(username="dashuser", password="pass12345", role="analyst")
        self.client.login(username="dashuser", password="pass12345")
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fraud Command Dashboard")
        self.assertContains(response, "csvs:")

    def test_admin_panel_requires_admin_role(self):
        analyst = User.objects.create_user(
            username="analyst-only", password="pass12345", role="analyst"
        )
        self.client.login(username="analyst-only", password="pass12345")
        response = self.client.get(reverse("dashboard:admin_panel"))
        self.assertEqual(response.status_code, 403)

        admin = User.objects.create_user(username="admin-ok", password="pass12345", role="admin")
        self.client.login(username="admin-ok", password="pass12345")
        response = self.client.get(reverse("dashboard:admin_panel"))
        self.assertEqual(response.status_code, 200)

    def test_download_all_sample_csv_bundle(self):
        response = self.client.get(reverse("dashboard:download_all_sample_csv"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn("sample_transactions_bundle.zip", response["Content-Disposition"])

        with zipfile.ZipFile(io.BytesIO(response.content), "r") as archive:
            names = archive.namelist()

        self.assertTrue(any(name.startswith("sample_transactions") for name in names))
        self.assertIn("sample_transactions_project_ready.csv", names)

    def test_sample_csv_download_without_auth(self):
        response = self.client.get(
            reverse(
                "dashboard:download_sample_csv",
                kwargs={"filename": "sample_transactions_project_ready.csv"},
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("attachment;", response["Content-Disposition"])

    def test_sample_csv_download_for_analyst(self):
        user = User.objects.create_user(username="csvuser", password="pass12345", role="analyst")
        self.client.login(username="csvuser", password="pass12345")

        response = self.client.get(
            reverse(
                "dashboard:download_sample_csv",
                kwargs={"filename": "sample_transactions_mixed_batch.csv"},
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("attachment;", response["Content-Disposition"])

        missing = self.client.get(
            reverse(
                "dashboard:download_sample_csv",
                kwargs={"filename": "not_found.csv"},
            )
        )
        self.assertEqual(missing.status_code, 404)

    def test_last_ingestion_summary_shows_row_details(self):
        user = User.objects.create_user(username="txsum", password="pass12345", role="analyst")
        self.client.login(username="txsum", password="pass12345")

        csv_text = (
            "external_id,customer_id,customer_name,amount,currency,channel,merchant,merchant_category,state,city,ip_address,device_id,is_international,previous_failed_attempts,status,transaction_time,label_is_fraud\n"
            "TXN-SUM-001,CUST-SUM-001,Summary User,2500,INR,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.10.20.20,DEV-SUM-01,0,0,SUCCESS,2026-04-13T10:00:00+05:30,0\n"
        )
        uploaded = SimpleUploadedFile("summary_test.csv", csv_text.encode("utf-8"), content_type="text/csv")

        post = self.client.post(reverse("dashboard:transactions"), {"file": uploaded, "upload_csv": "1"})
        self.assertEqual(post.status_code, 302)

        response = self.client.get(reverse("dashboard:transactions"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Uploaded File:")
        self.assertContains(response, "summary_test.csv")
        self.assertContains(response, "Processed Rows Preview")
        self.assertContains(response, "TXN-SUM-001")
        self.assertContains(response, "Total Money")
        self.assertContains(response, "Status Breakdown")
        self.assertContains(response, "Channel Breakdown")
        self.assertContains(response, "CSV Upload History")

    def test_csv_upload_history_shows_in_score_history_and_admin(self):
        analyst = User.objects.create_user(
            username="csvhistory",
            password="pass12345",
            role="analyst",
        )
        self.client.login(username="csvhistory", password="pass12345")

        csv_text = (
            "external_id,customer_id,customer_name,amount,currency,channel,merchant,merchant_category,state,city,ip_address,device_id,is_international,previous_failed_attempts,status,transaction_time,label_is_fraud\n"
            "TXN-HISTORY-FILE-001,CUST-HISTORY-001,History User,6400,INR,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.10.20.20,DEV-HISTORY-01,0,0,SUCCESS,2026-04-13T10:00:00+05:30,0\n"
        )
        uploaded = SimpleUploadedFile(
            "history_visible.csv",
            csv_text.encode("utf-8"),
            content_type="text/csv",
        )
        post = self.client.post(reverse("dashboard:transactions"), {"file": uploaded, "upload_csv": "1"})
        self.assertEqual(post.status_code, 302)

        history_response = self.client.get(reverse("dashboard:quick_score_history"))
        self.assertEqual(history_response.status_code, 200)
        self.assertContains(history_response, "CSV File History")
        self.assertContains(history_response, "history_visible.csv")

        admin = User.objects.create_user(
            username="csvadmin",
            password="pass12345",
            role="admin",
            is_staff=True,
            is_superuser=True,
        )
        self.client.login(username="csvadmin", password="pass12345")
        admin_response = self.client.get("/admin/transactions/csvingestionrun/")
        self.assertEqual(admin_response.status_code, 200)
        self.assertContains(admin_response, "history_visible.csv")

    @patch("dashboard.views.generate_ai_csv_ingestion_brief")
    def test_transactions_page_shows_ai_batch_brief(self, mock_generate_batch_brief):
        user = User.objects.create_user(username="txaibrief", password="pass12345", role="analyst")
        self.client.login(username="txaibrief", password="pass12345")
        mock_generate_batch_brief.return_value = {
            "text": "Batch Verdict: Medium concern.\nKey AI Findings: Wallet traffic is concentrated.\nRecommended Follow-up: Review failed rows and top merchants.",
            "model": "gpt-5.4-mini",
            "generated_at": "25 Apr 2026 16:05:00 IST",
        }

        csv_text = (
            "external_id,customer_id,customer_name,amount,currency,channel,merchant,merchant_category,state,city,ip_address,device_id,is_international,previous_failed_attempts,status,transaction_time,label_is_fraud\n"
            "TXN-AI-BATCH-001,CUST-AI-BATCH-001,CSV AI User,4600,INR,UPI,FreshBasket,GROCERY,Maharashtra,Mumbai,10.10.20.20,DEV-AI-BATCH-01,0,0,SUCCESS,2026-04-13T10:00:00+05:30,0\n"
        )
        uploaded = SimpleUploadedFile("ai_batch_test.csv", csv_text.encode("utf-8"), content_type="text/csv")

        post = self.client.post(reverse("dashboard:transactions"), {"file": uploaded, "upload_csv": "1"})
        self.assertEqual(post.status_code, 302)

        response = self.client.get(reverse("dashboard:transactions"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AI Batch Intelligence")
        self.assertContains(response, "Medium concern")
        self.assertContains(response, "Open AI Detail")
        mock_generate_batch_brief.assert_called_once()

    def test_transactions_export_for_analyst(self):
        user = User.objects.create_user(username="txexport", password="pass12345", role="analyst")
        self.client.login(username="txexport", password="pass12345")

        response = self.client.get(reverse("dashboard:transactions_export"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("transactions_export.csv", response["Content-Disposition"])
        self.assertIn(
            "external_id,customer_id,customer_name,amount,currency,channel,merchant,merchant_category,state,city,ip_address,device_id,is_international,previous_failed_attempts,status,label_is_fraud,transaction_time",
            response.content.decode("utf-8"),
        )

    def test_transactions_page_shows_full_details_columns(self):
        user = User.objects.create_user(username="txfull", password="pass12345", role="analyst")
        self.client.login(username="txfull", password="pass12345")

        Transaction.objects.create(
            external_id="TXN-FULL-001",
            customer_id="CUST-FULL-001",
            customer_name="Full View User",
            amount=9850,
            currency="INR",
            channel="NETBANKING",
            merchant="MegaCart",
            merchant_category="E_COMMERCE",
            state="Maharashtra",
            city="Mumbai",
            ip_address="10.10.10.99",
            device_id="DEV-FULL-01",
            is_international=False,
            previous_failed_attempts=2,
            status="PENDING",
            label_is_fraud=False,
            transaction_time=timezone.now(),
        )

        response = self.client.get(reverse("dashboard:transactions"), {"q": "TXN-FULL-001"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "E_COMMERCE")
        self.assertContains(response, "DEV-FULL-01")
        self.assertContains(response, "10.10.10.99")

    def test_transactions_filters_and_export_follow_filters(self):
        user = User.objects.create_user(username="txfilter", password="pass12345", role="analyst")
        self.client.login(username="txfilter", password="pass12345")

        Transaction.objects.create(
            external_id="TXN-FLT-001",
            customer_id="CUST-FLT-001",
            customer_name="Filter User 1",
            amount=1500,
            currency="INR",
            channel="UPI",
            merchant="FreshBasket",
            status="SUCCESS",
            transaction_time=timezone.now(),
        )
        Transaction.objects.create(
            external_id="TXN-FLT-002",
            customer_id="CUST-FLT-002",
            customer_name="Filter User 2",
            amount=4500,
            currency="INR",
            channel="CARD",
            merchant="MegaCart",
            status="FAILED",
            transaction_time=timezone.now(),
        )

        page_response = self.client.get(
            reverse("dashboard:transactions"),
            {"channel": "UPI", "status": "SUCCESS", "q": "TXN-FLT-001"},
        )
        self.assertEqual(page_response.status_code, 200)
        self.assertContains(page_response, "TXN-FLT-001")
        self.assertNotContains(page_response, "TXN-FLT-002")

        export_response = self.client.get(
            reverse("dashboard:transactions_export"),
            {"channel": "UPI", "status": "SUCCESS", "q": "TXN-FLT-001"},
        )
        self.assertEqual(export_response.status_code, 200)
        csv_text = export_response.content.decode("utf-8")
        self.assertIn("TXN-FLT-001", csv_text)
        self.assertNotIn("TXN-FLT-002", csv_text)

    def test_quick_score_page_and_demo_flow(self):
        user = User.objects.create_user(username="quickuser", password="pass12345", role="analyst")
        self.client.login(username="quickuser", password="pass12345")
        response = self.client.get(reverse("dashboard:quick_score"))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(reverse("dashboard:quick_score"), {"action": "demo_high"})
        self.assertEqual(response.status_code, 200)
        self.assertGreater(FraudScoreEvent.objects.count(), 0)

        history_response = self.client.get(reverse("dashboard:quick_score_history"))
        self.assertEqual(history_response.status_code, 200)

        export_response = self.client.get(reverse("dashboard:quick_score_history_export"))
        self.assertEqual(export_response.status_code, 200)
        self.assertEqual(export_response["Content-Type"], "text/csv")

    def test_quick_score_events_show_in_score_history_and_previous_history(self):
        user = User.objects.create_user(username="quickhistory", password="pass12345", role="analyst")
        self.client.login(username="quickhistory", password="pass12345")

        ingest_transaction(
            {
                "external_id": "TXN-QH-001",
                "customer_id": "CUST-QH-001",
                "customer_name": "Quick History User",
                "amount": "18400",
                "currency": "INR",
                "channel": "CARD",
                "merchant": "MegaCart",
                "merchant_category": "E_COMMERCE",
                "state": "Maharashtra",
                "city": "Mumbai",
                "ip_address": "10.21.21.21",
                "device_id": "DEV-QH-01",
                "is_international": "0",
                "previous_failed_attempts": "1",
                "status": "PENDING",
                "transaction_time": timezone.now().isoformat(),
            },
            actor=user,
            auto_score=True,
            score_source=FraudScoreEvent.SOURCE_QUICK_SCORE,
        )

        response = self.client.get(reverse("dashboard:quick_score_history"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Quick Score History")
        self.assertContains(response, "Previous History")
        self.assertContains(response, "TXN-QH-001")

    @patch("dashboard.views.generate_ai_analyst_brief")
    def test_quick_score_page_shows_ai_insight(self, mock_generate_ai_brief):
        user = User.objects.create_user(username="quickinsight", password="pass12345", role="analyst")
        self.client.login(username="quickinsight", password="pass12345")
        mock_generate_ai_brief.return_value = {
            "text": "Verdict: Elevated review needed.\nWhy It Matters: Device and merchant profile increased risk.\nAnalyst Actions: Confirm identity and hold payout.",
            "model": "gpt-5.4-mini",
            "generated_at": "25 Apr 2026 16:07:00 IST",
        }

        response = self.client.post(reverse("dashboard:quick_score"), {"action": "demo_high"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AI Quick Score Insight")
        self.assertContains(response, "Elevated review needed")
        self.assertContains(response, "Open Full AI Detail")
        mock_generate_ai_brief.assert_called_once()

    @patch("dashboard.views.generate_ai_analyst_brief")
    def test_score_detail_generates_ai_brief(self, mock_generate):
        user = User.objects.create_user(username="aibrief", password="pass12345", role="analyst")
        self.client.login(username="aibrief", password="pass12345")

        result = ingest_transaction(
            {
                "external_id": "TXN-AI-001",
                "customer_id": "CUST-AI-001",
                "customer_name": "AI Brief User",
                "amount": "52000",
                "currency": "INR",
                "channel": "CARD",
                "merchant": "BetArena",
                "merchant_category": "GAMBLING",
                "state": "Delhi",
                "city": "New Delhi",
                "ip_address": "10.9.9.9",
                "device_id": "DEV-AI-01",
                "is_international": "1",
                "previous_failed_attempts": "4",
                "status": "PENDING",
                "transaction_time": timezone.now().isoformat(),
            },
            actor=user,
            auto_score=True,
            score_source=FraudScoreEvent.SOURCE_API,
        )
        mock_generate.return_value = {
            "text": "Verdict: Review immediately.\nWhy It Matters: Velocity and merchant risk are elevated.\nAnalyst Actions: Freeze and verify device ownership.",
            "model": "gpt-5.4-mini",
            "generated_at": "25 Apr 2026 15:44:00 IST",
        }

        response = self.client.post(
            reverse("dashboard:score_detail", kwargs={"event_id": result["score_result"].event.id}),
            {"generate_ai_brief": "1"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AI Analyst Brief")
        self.assertContains(response, "Review immediately")
        self.assertContains(response, "gpt-5.4-mini")
        mock_generate.assert_called_once()

    def test_history_source_filter_shows_csv_upload_events(self):
        user = User.objects.create_user(
            username="historysource",
            password="pass12345",
            role="analyst",
        )
        self.client.login(username="historysource", password="pass12345")

        ingest_transaction(
            {
                "external_id": "TXN-HIST-CSV-001",
                "customer_id": "CUST-HIST-CSV",
                "customer_name": "CSV Event",
                "amount": "3000",
                "currency": "INR",
                "channel": "UPI",
                "merchant": "FreshBasket",
                "merchant_category": "GROCERY",
                "state": "Maharashtra",
                "city": "Mumbai",
                "ip_address": "10.10.10.10",
                "device_id": "DEV-HIST-CSV-1",
                "is_international": "0",
                "previous_failed_attempts": "0",
                "status": "SUCCESS",
                "transaction_time": timezone.now().isoformat(),
            },
            actor=user,
            auto_score=True,
            score_source=FraudScoreEvent.SOURCE_CSV_UPLOAD,
        )
        ingest_transaction(
            {
                "external_id": "TXN-HIST-QUICK-001",
                "customer_id": "CUST-HIST-QUICK",
                "customer_name": "Quick Event",
                "amount": "24000",
                "currency": "INR",
                "channel": "CARD",
                "merchant": "BetArena",
                "merchant_category": "GAMBLING",
                "state": "Delhi",
                "city": "New Delhi",
                "ip_address": "10.11.11.11",
                "device_id": "DEV-HIST-QUICK-1",
                "is_international": "1",
                "previous_failed_attempts": "4",
                "status": "PENDING",
                "transaction_time": timezone.now().isoformat(),
            },
            actor=user,
            auto_score=True,
            score_source=FraudScoreEvent.SOURCE_QUICK_SCORE,
        )

        response = self.client.get(
            reverse("dashboard:quick_score_history"),
            {"source": FraudScoreEvent.SOURCE_CSV_UPLOAD},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "TXN-HIST-CSV-001")
        self.assertNotContains(response, "TXN-HIST-QUICK-001")
# Create your tests here.
