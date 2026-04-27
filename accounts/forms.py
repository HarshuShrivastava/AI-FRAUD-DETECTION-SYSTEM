from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from accounts.models import User


class AnalystLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"placeholder": "Username"})
        self.fields["password"].widget.attrs.update({"placeholder": "Password"})

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_superuser or user.role == User.ROLE_ADMIN:
            raise ValidationError(
                "This account belongs to Admin section. Please use Admin Login.",
                code="admin_account",
            )


class AdminLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"placeholder": "Admin username"})
        self.fields["password"].widget.attrs.update({"placeholder": "Admin password"})

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not (user.is_superuser or user.role == User.ROLE_ADMIN):
            raise ValidationError(
                "This portal is for admin accounts only.",
                code="not_admin",
            )


class AnalystRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"placeholder": "Choose username"})
        self.fields["first_name"].widget.attrs.update({"placeholder": "First name"})
        self.fields["last_name"].widget.attrs.update({"placeholder": "Last name"})
        self.fields["email"].widget.attrs.update({"placeholder": "Email (optional)"})
        self.fields["password1"].widget.attrs.update({"placeholder": "Create password"})
        self.fields["password2"].widget.attrs.update({"placeholder": "Confirm password"})

        self.fields["username"].help_text = "Use letters, digits and @/./+/-/_ only."
        self.fields["password1"].help_text = "Use at least 8 characters with letters and numbers."
        self.fields["password2"].help_text = "Enter the same password again."

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not username:
            raise ValidationError("Username is required.")
        if " " in username:
            raise ValidationError("Username cannot contain spaces.")
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "")
        return email.lower().strip()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.ROLE_ANALYST
        user.theme_preference = User.THEME_DARK
        if commit:
            user.save()
        return user
