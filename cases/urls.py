from django.urls import path

from cases.views import alerts_list, case_detail, cases_list

app_name = "cases"

urlpatterns = [
    path("alerts/", alerts_list, name="alerts"),
    path("", cases_list, name="list"),
    path("<int:case_id>/", case_detail, name="detail"),
]
