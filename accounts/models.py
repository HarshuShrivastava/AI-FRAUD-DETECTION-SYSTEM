from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ROLE_ADMIN = "admin"
    ROLE_ANALYST = "analyst"
    ROLE_CHOICES = [
        (ROLE_ADMIN, "Admin"),
        (ROLE_ANALYST, "Analyst"),
    ]

    THEME_LIGHT = "light"
    THEME_DARK = "dark"
    THEME_CHOICES = [
        (THEME_LIGHT, "Light"),
        (THEME_DARK, "Dark"),
    ]

    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_ANALYST)
    theme_preference = models.CharField(
        max_length=10, choices=THEME_CHOICES, default=THEME_DARK
    )

    @property
    def is_analyst(self) -> bool:
        return self.role == self.ROLE_ANALYST

# Create your models here.
