from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import IsAnalystOrAdmin
from api.serializers import (
    FraudAlertSerializer,
    FraudScoreEventSerializer,
    InvestigationCaseSerializer,
    ModelVersionSerializer,
    TransactionSerializer,
)
from cases.models import FraudAlert, InvestigationCase
from cases.services import log_audit, mark_case_closed
from fraud_engine.models import FraudScoreEvent, ModelVersion
from fraud_engine.services import score_transaction
from transactions.models import Transaction
from transactions.services import ingest_csv_file, ingest_transaction


class TransactionIngestView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def post(self, request):
        payload = request.data
        auto_score = bool(payload.get("auto_score", True)) if isinstance(payload, dict) else True
        records = payload.get("transactions") if isinstance(payload, dict) else None

        if records is None:
            records = [payload]

        output = []
        for item in records:
            result = ingest_transaction(
                item,
                actor=request.user,
                auto_score=auto_score,
                score_source=FraudScoreEvent.SOURCE_API,
            )
            txn = result["transaction"]
            score_event = result["score_result"].event if result["score_result"] else None
            output.append(
                {
                    "transaction": TransactionSerializer(txn).data,
                    "created": result["created"],
                    "score_event": FraudScoreEventSerializer(score_event).data if score_event else None,
                    "case_reference": result["score_result"].case_reference if result["score_result"] else None,
                }
            )
        return Response({"items": output}, status=status.HTTP_201_CREATED)


class TransactionScoreView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def post(self, request):
        transaction_id = request.data.get("transaction_id")
        if transaction_id:
            try:
                txn = Transaction.objects.get(pk=transaction_id)
            except Transaction.DoesNotExist:
                return Response({"detail": "Transaction not found."}, status=status.HTTP_404_NOT_FOUND)
        else:
            ingest_result = ingest_transaction(
                request.data,
                actor=request.user,
                auto_score=False,
                score_source=FraudScoreEvent.SOURCE_API,
            )
            txn = ingest_result["transaction"]

        scored = score_transaction(
            txn,
            actor=request.user,
            ingest_source=FraudScoreEvent.SOURCE_API,
        )
        return Response(
            {
                "transaction": TransactionSerializer(txn).data,
                "score_event": FraudScoreEventSerializer(scored.event).data,
                "alert_created": scored.alert_created,
                "case_reference": scored.case_reference,
            },
            status=status.HTTP_200_OK,
        )


class TransactionUploadCSVView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def post(self, request):
        csv_file = request.FILES.get("file")
        if not csv_file:
            return Response({"detail": "CSV file is required."}, status=status.HTTP_400_BAD_REQUEST)
        result = ingest_csv_file(csv_file, actor=request.user, auto_score=True)
        code = status.HTTP_207_MULTI_STATUS if result["errors"] else status.HTTP_201_CREATED
        return Response(result, status=code)


class AlertListView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def get(self, request):
        qs = FraudAlert.objects.select_related("transaction", "assigned_to").all()[:200]
        return Response(FraudAlertSerializer(qs, many=True).data)


class AlertDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def patch(self, request, alert_id: int):
        try:
            alert = FraudAlert.objects.get(pk=alert_id)
        except FraudAlert.DoesNotExist:
            return Response({"detail": "Alert not found."}, status=status.HTTP_404_NOT_FOUND)

        before = {"status": alert.status, "assigned_to": alert.assigned_to_id}
        if "status" in request.data:
            alert.status = request.data["status"]
        if "assigned_to" in request.data:
            alert.assigned_to_id = request.data["assigned_to"] or None
        alert.save(update_fields=["status", "assigned_to", "updated_at"])
        log_audit(
            "FraudAlert",
            alert.id,
            "updated",
            actor=request.user,
            before=before,
            after={"status": alert.status, "assigned_to": alert.assigned_to_id},
        )
        return Response(FraudAlertSerializer(alert).data)


class CaseListView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def get(self, request):
        qs = InvestigationCase.objects.select_related("alert__transaction", "assigned_to").all()[:200]
        return Response(InvestigationCaseSerializer(qs, many=True).data)


class CaseDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def patch(self, request, case_id: int):
        try:
            case = InvestigationCase.objects.get(pk=case_id)
        except InvestigationCase.DoesNotExist:
            return Response({"detail": "Case not found."}, status=status.HTTP_404_NOT_FOUND)

        before = {
            "status": case.status,
            "priority": case.priority,
            "assigned_to": case.assigned_to_id,
            "resolution_outcome": case.resolution_outcome,
        }

        for field in ["status", "priority", "assigned_to", "resolution_outcome", "evidence_summary"]:
            if field not in request.data:
                continue
            if field == "assigned_to":
                case.assigned_to_id = request.data[field] or None
            else:
                setattr(case, field, request.data[field])
        if case.status in {InvestigationCase.STATUS_CLOSED, InvestigationCase.STATUS_RESOLVED}:
            if not case.closed_at:
                case.closed_at = timezone.now()
        case.save(
            update_fields=[
                "status",
                "priority",
                "assigned_to",
                "resolution_outcome",
                "evidence_summary",
                "closed_at",
                "updated_at",
            ]
        )
        if case.status == InvestigationCase.STATUS_CLOSED:
            mark_case_closed(case, actor=request.user)
        else:
            log_audit(
                "InvestigationCase",
                case.case_reference,
                "updated",
                actor=request.user,
                before=before,
                after={
                    "status": case.status,
                    "priority": case.priority,
                    "assigned_to": case.assigned_to_id,
                    "resolution_outcome": case.resolution_outcome,
                },
            )
        return Response(InvestigationCaseSerializer(case).data)


class ActiveModelView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    def get(self, request):
        model = ModelVersion.objects.filter(is_active=True).first()
        if not model:
            return Response({"detail": "No active model found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ModelVersionSerializer(model).data)

# Create your views here.
