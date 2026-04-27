from django.contrib import messages
from django.shortcuts import redirect


def alerts_list(request):
    messages.info(request, "Alerts view moved to Admin. Use Dashboard or Admin Panel.")
    return redirect("dashboard:home")


def cases_list(request):
    messages.info(request, "Cases section was removed from site view.")
    return redirect("dashboard:home")


def case_detail(request, case_id: int):
    messages.info(request, "Cases section was removed from site view.")
    return redirect("dashboard:home")

