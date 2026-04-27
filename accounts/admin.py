from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "role",
        "is_staff",
        "theme_preference",
    )
    fieldsets = UserAdmin.fieldsets + (
        ("Fraud Ops", {"fields": ("role", "theme_preference")}),
    )

# Register your models here.
