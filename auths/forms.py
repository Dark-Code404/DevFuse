from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.forms import ModelForm
from django.utils.safestring import mark_safe

from auths.models import User
from core.models import Profile


class BaseFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.add_asterisk_required_fields()

    def add_asterisk_required_fields(self) -> None:
        for field in self.fields:
            asterisk_label = self.fields[field]

            if asterisk_label.label is None:
                asterisk_label.label = field.replace("_", " ").title()

            if asterisk_label.required:
                original_label_text = str(asterisk_label.label)
                if '*</span>' not in original_label_text:
                    asterisk_label.label = mark_safe(
                        f"{original_label_text} <span class='text-danger'>*</span>"
                    )

class CustomUserCreationForm(BaseFormMixin, UserCreationForm):
    first_name = forms.CharField(
        max_length=200,
        required=True,
        widget=forms.TextInput(
            attrs={"placeholder": "John", "class": "form-control"}
        ),
    )
    last_name = forms.CharField(
        max_length=200,
        required=True,
        widget=forms.TextInput(
            attrs={"placeholder": "Doe", "class": "form-control"}
        ),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(
            attrs={"placeholder": "your.email@example.com", "class": "form-control"}
        ),
    )
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )
    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "password1", "password2"]


class CustomUserLoginForm(BaseFormMixin, forms.Form):
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    password = forms.CharField(
        label="Password", widget=forms.PasswordInput(attrs={"class": "form-control"})
    )

class ProfileForm(BaseFormMixin, ModelForm):
    class Meta:
        model = Profile
        fields = ["bio", "skills", "preferred_tech_stack", "interests"]
        widgets = {
            "bio": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Tell us about yourself..."
            }),
            "skills": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Python, Django, React"
            }),
            "preferred_tech_stack": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. PostgreSQL, Docker, AWS"
            }),
            "interests": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Open Source, AI, DevOps"
            }),
        }

    REQUIRED_FIELDS = ["bio", "skills", "preferred_tech_stack", "interests"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.REQUIRED_FIELDS:
            self.fields[field].required = True
        self.add_asterisk_required_fields()
