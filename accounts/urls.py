from django.urls import path

from accounts.views import AdminLoginView, AppLoginView, app_logout, register, toggle_theme

app_name = "accounts"

urlpatterns = [
    path("login/", AppLoginView.as_view(), name="login"),
    path("admin-login/", AdminLoginView.as_view(), name="admin_login"),
    path("register/", register, name="register"),
    path("logout/", app_logout, name="logout"),
    path("toggle-theme/", toggle_theme, name="toggle_theme"),
]
