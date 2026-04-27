from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from cases.models import FraudAlert, InvestigationCase
from fraud_engine.services import score_transaction
from transactions.models import Transaction


class CaseWorkflowTests(TestCase):
    def test_case_created_for_high_risk_and_can_be_closed(self):
        analyst = User.objects.create_user(username="analystx", password="abc", role="analyst")
        tx = Transaction.objects.create(
            external_id="TXN-CASE-1",
            customer_id="CUST-CASE",
            amount=52000,
            currency="INR",
            channel="NETBANKING",
            merchant="BetArena",
            merchant_category="GAMBLING",
            state="Delhi",
            city="New Delhi",
            device_id="DEV-CASE-NEW",
            is_international=True,
            previous_failed_attempts=5,
            transaction_time=timezone.now(),
            status="PENDING",
        )
        scored = score_transaction(tx, actor=analyst)
        case = tx.alerts.first().case
        self.assertIn(scored.event.risk_band, ["High", "Critical"])
        self.assertEqual(case.status, InvestigationCase.STATUS_OPEN)

        case.status = InvestigationCase.STATUS_RESOLVED
        case.resolution_outcome = InvestigationCase.OUTCOME_CONFIRMED
        case.closed_at = timezone.now()
        case.save()

        case.refresh_from_db()
        self.assertEqual(case.resolution_outcome, InvestigationCase.OUTCOME_CONFIRMED)
        self.assertIsNotNone(case.closed_at)

    def test_rescore_updates_same_alert_and_case_for_same_transaction(self):
        analyst = User.objects.create_user(username="analystx2", password="abc", role="analyst")
        tx = Transaction.objects.create(
            external_id="TXN-CASE-2",
            customer_id="CUST-CASE-2",
            amount=70000,
            currency="INR",
            channel="CARD",
            merchant="BetArena",
            merchant_category="GAMBLING",
            state="Delhi",
            city="New Delhi",
            device_id="DEV-CASE-2",
            is_international=True,
            previous_failed_attempts=6,
            transaction_time=timezone.now(),
            status="PENDING",
        )

        first = score_transaction(tx, actor=analyst)
        first_alert_id = tx.alerts.first().id
        first_case_id = tx.alerts.first().case.id

        tx.amount = 91000
        tx.previous_failed_attempts = 7
        tx.save(update_fields=["amount", "previous_failed_attempts", "updated_at"])
        second = score_transaction(tx, actor=analyst)

        tx.refresh_from_db()
        alerts = tx.alerts.all()
        self.assertEqual(alerts.count(), 1)
        self.assertEqual(alerts.first().id, first_alert_id)
        self.assertEqual(alerts.first().case.id, first_case_id)
        self.assertEqual(alerts.first().score_event_id, second.event.id)


class CaseViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="analyst_view",
            password="safe-pass-123",
            role=User.ROLE_ANALYST,
        )
        self.client.login(username="analyst_view", password="safe-pass-123")

        tx = Transaction.objects.create(
            external_id="TXN-CASE-VIEW-1",
            customer_id="CUST-VIEW",
            customer_name="View User",
            amount=88000,
            currency="INR",
            channel="CARD",
            merchant="BetArena",
            merchant_category="GAMBLING",
            state="Delhi",
            city="New Delhi",
            device_id="DEV-VIEW-1",
            is_international=True,
            previous_failed_attempts=4,
            transaction_time=timezone.now(),
            status="PENDING",
        )
        score_transaction(tx, actor=self.user)
        self.alert = FraudAlert.objects.get(transaction=tx)
        self.case = self.alert.case

    def test_alerts_route_redirects_to_dashboard(self):
        response = self.client.get(reverse("cases:alerts"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:home"))

    def test_cases_route_redirects_to_dashboard(self):
        response = self.client.get(reverse("cases:list"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:home"))

    def test_case_detail_route_redirects_to_dashboard(self):
        response = self.client.get(reverse("cases:detail", args=[self.case.id]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:home"))
