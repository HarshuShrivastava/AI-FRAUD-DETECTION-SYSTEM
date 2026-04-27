from __future__ import annotations

import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed


class ProjectAPIKeyAuthentication(authentication.BaseAuthentication):
    """
    Authenticate API requests with a single project-level key from `.env`.
    """

    keyword = "Api-Key"

    def authenticate(self, request):
        configured_key = (settings.PROJECT_API_KEY or "").strip()
        if not configured_key:
            return None

        provided_key = self._extract_key(request)
        if not provided_key:
            return None

        if not secrets.compare_digest(provided_key, configured_key):
            raise AuthenticationFailed("Invalid API key.")

        user = self._get_or_create_service_user()
        return (user, None)

    def _extract_key(self, request) -> str:
        header_name = (settings.PROJECT_API_KEY_HEADER or "X-API-Key").upper().replace("-", "_")
        direct_header = request.META.get(f"HTTP_{header_name}", "")
        if direct_header:
            return direct_header.strip()

        auth_header = authentication.get_authorization_header(request).decode("utf-8").strip()
        if not auth_header:
            return ""

        if auth_header.startswith(f"{self.keyword} "):
            return auth_header[len(self.keyword) + 1 :].strip()

        if auth_header.startswith("Bearer "):
            return auth_header[len("Bearer ") :].strip()

        return ""

    def _get_or_create_service_user(self):
        user_model = get_user_model()
        username = settings.PROJECT_API_SERVICE_USERNAME
        role = settings.PROJECT_API_SERVICE_ROLE

        user, created = user_model.objects.get_or_create(
            username=username,
            defaults={
                "role": role,
                "is_active": True,
            },
        )
        update_fields: list[str] = []
        if getattr(user, "role", None) != role:
            user.role = role
            update_fields.append("role")
        if not user.is_active:
            user.is_active = True
            update_fields.append("is_active")
        if created:
            user.set_unusable_password()
            user.save()
        elif update_fields:
            user.save(update_fields=update_fields)
        return user
