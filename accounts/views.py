from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from accounts.forms import AdminLoginForm, AnalystLoginForm, AnalystRegistrationForm
from accounts.models import User
from accounts.permissions import analyst_required


class AppLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = AnalystLoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        redirect_to = self.get_redirect_url()
        if redirect_to:
            return redirect_to
        if self.request.user.is_superuser or self.request.user.role == User.ROLE_ADMIN:
            return reverse_lazy("dashboard:admin_panel")
        return reverse_lazy("dashboard:home")

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Unable to login from User section. Check credentials or use Admin section.",
        )
        return super().form_invalid(form)


class AdminLoginView(LoginView):
    template_name = "accounts/admin_login.html"
    authentication_form = AdminLoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        redirect_to = self.get_redirect_url()
        if redirect_to:
            return redirect_to
        return reverse_lazy("dashboard:admin_panel")

    def form_invalid(self, form):
        messages.error(self.request, "Admin login failed. Please verify account and password.")
        return super().form_invalid(form)


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    if request.method == "POST":
        form = AnalystRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request,
                f"User account created for {user.username}. Please sign in from User section.",
            )
            return redirect("accounts:login")
    else:
        form = AnalystRegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


@require_POST
@analyst_required
def toggle_theme(request):
    user = request.user
    user.theme_preference = "light" if user.theme_preference == "dark" else "dark"
    user.save(update_fields=["theme_preference"])
    return JsonResponse({"theme": user.theme_preference})


def app_logout(request):
    logout(request)
    return redirect("accounts:login")
