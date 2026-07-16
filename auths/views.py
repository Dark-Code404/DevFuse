import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import View

from auths.forms import CustomUserLoginForm, CustomUserCreationForm, ProfileForm
from auths.mixins import RedirectAuthenticatedUserMixin
from auths.models import User
from core.models import Profile, Project, GitHubAccount

logger = logging.getLogger(__name__)

class LoginView(RedirectAuthenticatedUserMixin, View):
    template_name = "user/login.html"

    def get(self, request):
        form = CustomUserLoginForm()
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = CustomUserLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data.get("email")
            password = form.cleaned_data.get("password")
            user = authenticate(request, email=email, password=password)
            if user:
                login(request, user)
                messages.success(request, "Login successful!")
                return redirect("home")
            else:
                messages.error(request, "Invalid email or password.")
        return render(request, self.template_name, {"form": form})


class RegisterView(RedirectAuthenticatedUserMixin, View):
    template_name = "user/register.html"

    def get(self, request):
        form = CustomUserCreationForm()
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.email = form.cleaned_data["email"]
            user.username = form.cleaned_data["email"]
            user.save()

            Profile.objects.create(user=user, profile_completed=False)

            messages.success(request, "Account created! Please log in.")
            return redirect("login")

        return render(request, self.template_name, {"form": form})


class LogoutView(View):
    def get(self, request):
        logout(request)
        messages.success(request, "You have been logged out.")
        return redirect("login")


class ProfileView(LoginRequiredMixin, View):
    template_name = "user/profile.html"

    def get(self, request, pk=None):
        if pk:
            user = get_object_or_404(User, pk=pk)
        else:
            user = request.user

        profile, _ = Profile.objects.get_or_create(user=user)
        projects = Project.objects.filter(members=user)
        github_account = GitHubAccount.objects.filter(user=user).first()

        return render(request, self.template_name, {
            "profile": profile,
            "projects": projects,
            "is_own_profile": user == request.user,
            "github_account": github_account,
        })

class EditProfileView(LoginRequiredMixin, View):
    template_name = "user/edit_profile.html"

    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        form = ProfileForm(instance=profile)
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        form = ProfileForm(request.POST, instance=profile)
        if form.is_valid():
            profile_form = form.save(commit=False)

            if profile_form.bio and profile_form.skills and profile_form.interests and profile_form.preferred_tech_stack:
                profile_form.profile_completed = True
            else:
                profile_form.profile_completed = False

            profile_form.save()
            messages.success(request, "Profile updated!")
            return redirect("profile")
        return render(request, self.template_name, {"form": form})