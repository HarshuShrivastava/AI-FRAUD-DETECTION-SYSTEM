from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User


class ThemeToggleTests(TestCase):
    def test_toggle_theme_endpoint(self):
        user = User.objects.create_user(
            username="analyst1",
            password="Pass12345!",
            role=User.ROLE_ANALYST,
            theme_preference="dark",
        )
        client = Client()
        client.login(username="analyst1", password="Pass12345!")
        response = client.post(reverse("accounts:toggle_theme"))
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.theme_preference, "light")


class AuthPortalTests(TestCase):
    def test_user_registration_creates_analyst(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newanalyst",
                "first_name": "New",
                "last_name": "User",
                "email": "newuser@example.com",
                "password1": "Pass12345!",
                "password2": "Pass12345!",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:login"))
        user = User.objects.get(username="newanalyst")
        self.assertEqual(user.role, User.ROLE_ANALYST)

    def test_registration_rejects_duplicate_username_case_insensitive(self):
        User.objects.create_user(username="TakenUser", password="Pass12345!", role=User.ROLE_ANALYST)
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": " takenuser ",
                "first_name": "Any",
                "last_name": "User",
                "email": "any@example.com",
                "password1": "Pass12345!",
                "password2": "Pass12345!",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already taken")

    def test_admin_cannot_login_from_user_portal(self):
        User.objects.create_user(username="admin1", password="Pass12345!", role=User.ROLE_ADMIN)
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "admin1", "password": "Pass12345!"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Admin section")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_analyst_cannot_login_from_admin_portal(self):
        User.objects.create_user(username="analyst2", password="Pass12345!", role=User.ROLE_ANALYST)
        response = self.client.post(
            reverse("accounts:admin_login"),
            {"username": "analyst2", "password": "Pass12345!"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "admin accounts only")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_login_success(self):
        User.objects.create_user(username="adminok", password="Pass12345!", role=User.ROLE_ADMIN)
        response = self.client.post(
            reverse("accounts:admin_login"),
            {"username": "adminok", "password": "Pass12345!"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("dashboard:admin_panel"), response.url)

    def test_user_login_success(self):
        User.objects.create_user(username="analystok", password="Pass12345!", role=User.ROLE_ANALYST)
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "analystok", "password": "Pass12345!"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("dashboard:home"), response.url)
