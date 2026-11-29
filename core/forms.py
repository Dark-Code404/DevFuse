from django import forms
from django.forms.models import ModelForm

from .models import Project, GitHubAccount


class CreateProjectForm(ModelForm):

    class Meta:
        model = Project
        fields = ['title', 'description', 'tech_stack']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter project title'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Describe your project'
            }),
            'tech_stack': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Python, Java, Django, etc'
            }),
        }


class LinkRepoForm(forms.Form):
    repo_url = forms.URLField(
        widget=forms.URLInput(attrs={
            "class": "form-control",
            "placeholder": "https://github.com/username/repo",
        })
    )



class InviteForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "teammate@example.com",
        })
    )
    role = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Backend Developer",
        }),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "placeholder": "Describe their role or why you're inviting them...",
            "rows": 3,
        })
    )