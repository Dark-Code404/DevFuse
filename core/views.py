import hmac
import logging
import secrets
from urllib.parse import urlencode

import requests
from celery.result import AsyncResult
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError
from django.db.models import Q, ProtectedError
from django.dispatch import receiver
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.generic import View

from auths.forms import ProfileForm
from auths.mixins import ProfileCompleteMixin
from auths.models import User
from core.encryption import encrypt_token, decrypt_token
from core.forms import CreateProjectForm, LinkRepoForm, InviteForm
from core.mixins import NotificationMixin
from core.models import Project, GitHubAccount, ProjectInvite, ProjectLeave, Repository, Profile
from core.utils import get_github_repo, get_owned_github_repos, parse_github_repo_url, sync_github_token_status

logger = logging.getLogger(__name__)
# Create your views here.
class HomeView(LoginRequiredMixin, ProfileCompleteMixin, NotificationMixin, View):
    template_name = 'core/dashboard.html'

    def get(self, request):
        projects = Project.objects.filter(
            Q(created_by=request.user) | Q(members=request.user)
        ).distinct()

        pending_invites = ProjectInvite.objects.filter(
            receiver=request.user, status="pending"
        )

        # 5-min TTL on GET page loads (see sync_github_token_status); action views check live
        expired_projects = []
        owned_with_repo = Project.objects.filter(created_by=request.user, repository__isnull=False)
        if owned_with_repo.exists() and not sync_github_token_status(request.user):
            expired_projects = list(owned_with_repo.values_list("title", flat=True))

        removal_qs = ProjectLeave.objects.filter(
            user=request.user, by_owner=True, seen=False
        ).select_related("project")
        removal_notices = list(removal_qs)
        if removal_notices:
            removal_qs.update(seen=True)

        context = {
            "projects": projects,
            "pending_invites": pending_invites,
            "expired_projects": expired_projects,
            "removal_notices": removal_notices,
        }
        context.update(self.get_notifications())
        return render(request, self.template_name, context)

class CreateProjectView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = 'core/create_project.html'

    def get(self, request):

        form = CreateProjectForm()

        context= {"form": form}

        return  render(request, self.template_name, context)

    def post(self, request):

        form = CreateProjectForm(request.POST)

        if form.is_valid():
            project = form.save(commit=False)

            project.created_by = request.user

            project.save()

            project.members.add(request.user)

            return redirect('home')

        context = {"form": form}
        return  render(request, self.template_name, context)


class EditProjectView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = 'core/edit_project.html'

    def get(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        form = CreateProjectForm(instance=project)
        context = {"form": form, "project": project}
        return render(request, self.template_name, context)

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        form = CreateProjectForm(request.POST, instance=project)

        if form.is_valid():
            form.save()
            messages.success(request, "Project updated successfully.")
            return redirect('project_detail', pk=pk)

        context = {"form": form, "project": project}
        return render(request, self.template_name, context)

class DeleteProjectView(LoginRequiredMixin, ProfileCompleteMixin, View):
    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)

        project_title = project.title

        try:
            project.delete()
            messages.success(request, f'"{project_title}" has been deleted.')
            return redirect('list_project')

        except ProtectedError:
            messages.error(request, f'"{project_title}" cannot be deleted because it has protected related data.')
            return redirect('project_detail', pk=pk)

        except Exception as e:
            logger.error(f"Failed to delete project {pk}: {e}")
            messages.error(request, "Something went wrong while deleting the project. Please try again.")
            return redirect('project_detail', pk=pk)




class ProjectListView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = 'core/project_list.html'

    def get(self, request):
        projects = Project.objects.filter(
            Q(created_by=request.user) | Q(members=request.user)
        ).distinct().order_by('-created_at')

        context = {"projects": projects}
        return  render(request, self.template_name, context)

class ProjectDetailView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = 'core/project_detail.html'


    def get(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        project = get_object_or_404(Project, pk=pk)

        if request.user != project.created_by and request.user not in project.members.all():
            messages.error(request, "You don't have access to this project.")
            return redirect('home')

        project_tech_stack = project.get_tech_stack()

        if not project_tech_stack:
            selected_users = []
        else:
            half = len(project_tech_stack) / 2

            already_member_ids = set(project.members.values_list('pk', flat=True))
            already_invited_ids = set(
                ProjectInvite.objects.filter(project=project).values_list('receiver_id', flat=True)
            )

            selected_users = []

            users = User.objects.select_related('profile').all()

            for user in users:

                if user.pk in already_member_ids:
                    continue

                if user.pk in already_invited_ids:
                    continue

                if user == project.created_by:
                    continue

                try:
                    user_tech_stack = user.profile.get_tech_stack()
                except Profile.DoesNotExist:
                    continue

                matched = 0
                for tech in user_tech_stack:
                    if tech.lower() in [t.lower() for t in project_tech_stack]:
                        matched += 1

                if matched > half:
                    selected_users.append(user)

        token_invalid = False
        if hasattr(project, "repository") and request.user == project.created_by:
            token_invalid = not sync_github_token_status(request.user)

        leaves = (
            project.leaves.select_related("user").order_by("-created_at")
            if request.user == project.created_by
            else []
        )

        context = {
            "project": project,
            "recommended_users": selected_users,
            "token_invalid": token_invalid,
            "leaves": leaves,
        }
        return render(request, self.template_name, context)


class ConnectGitHubView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = "github/connect_github.html"

    def get(self, request):
        account = GitHubAccount.objects.filter(user=request.user).first()
        return render(
            request,
            self.template_name,
            {"github_username": account.github_username if account else None},
        )


class EditConnectGitHubView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = "github/connect_github.html"

    def get(self, request):
        account = GitHubAccount.objects.filter(user=request.user).first()
        if account is None:
            messages.error(request, "No GitHub account connected yet.")
            return redirect("connect_github")
        return render(request, self.template_name, {"github_username": account.github_username})


class GitHubOAuthStartView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Redirects the user to GitHub's OAuth consent screen."""

    def get(self, request):
        if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
            messages.error(request, "GitHub OAuth is not configured on this server.")
            return redirect("connect_github")

        state = secrets.token_urlsafe(32)
        request.session["github_oauth_state"] = state
        params = urlencode({
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": request.build_absolute_uri(reverse("github_callback")),
            "scope": "repo delete_repo",
            "state": state,
        })
        return redirect(f"https://github.com/login/oauth/authorize?{params}")


class GitHubOAuthCallbackView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Handles GitHub's OAuth callback and stores the encrypted access token."""

    def get(self, request):
        if request.GET.get("error"):
            messages.warning(request, "GitHub authorization was cancelled.")
            return redirect("connect_github")

        expected_state = request.session.pop("github_oauth_state", None)
        returned_state = request.GET.get("state", "")
        if not expected_state or not hmac.compare_digest(expected_state, returned_state):
            messages.error(request, "Invalid OAuth state. Please try again.")
            return redirect("connect_github")

        code = request.GET.get("code")
        if not code:
            messages.error(request, "Missing authorization code from GitHub.")
            return redirect("connect_github")

        try:
            token_resp = requests.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.GITHUB_CLIENT_ID,
                    "client_secret": settings.GITHUB_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": request.build_absolute_uri(reverse("github_callback")),
                },
                timeout=5,
            )
            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            if token_resp.status_code != 200 or not access_token:
                messages.error(request, token_data.get("error_description") or "Could not obtain GitHub access token.")
                return redirect("connect_github")

            user_resp = requests.get(
                "https://api.github.com/user",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=5,
            )
            username = user_resp.json().get("login") if user_resp.status_code == 200 else None
            if not username:
                messages.error(request, "Could not fetch your GitHub profile.")
                return redirect("connect_github")
        except (requests.RequestException, ValueError):
            messages.error(request, "Could not reach GitHub. Please try again.")
            return redirect("connect_github")

        GitHubAccount.objects.update_or_create(
            user=request.user,
            defaults={
                "github_username": username,
                "access_token": encrypt_token(access_token),
                "token_is_valid": True,
                "last_checked": timezone.now(),
            },
        )
        messages.success(request, f"GitHub connected as {username}!")
        return redirect("home")


class CreateRepoView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Creates a new GitHub repo and links it to the project."""

    def post(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        project = get_object_or_404(Project, pk=pk, created_by=request.user)

        try:
            gh = request.user.githubaccount
            plain_token = decrypt_token(gh.access_token)
        except (GitHubAccount.DoesNotExist, ValueError):
            messages.error(request, "Connect GitHub first.")
            return redirect("project_detail", pk=pk)

        if hasattr(project, "repository"):
            messages.info(request, "A repository is already linked.")
            return redirect("project_detail", pk=pk)

        repo_name = project.title.lower().replace(" ", "-")
        resp = requests.post(
            "https://api.github.com/user/repos",
            json={"name": repo_name, "private": False, "auto_init": True},
            headers={"Authorization": f"token {plain_token}"},
            timeout=5,
        )

        if resp.status_code == 201:
            data = resp.json()
            try:
                Repository.objects.create(
                    project=project,
                    name=data["name"],
                    url=data["html_url"],
                    repo_id=str(data["id"]),
                )
                messages.success(request, f'Repository "{data["name"]}" created!')
            except IntegrityError:
                messages.info(request, "A repository is already linked.")
        else:
            error_msg = resp.json().get("message", "Unknown error")
            messages.error(request, f"GitHub error: {error_msg}")

        return redirect("project_detail", pk=pk)



class LinkRepoView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = "github/link_repo.html"

    def _render(self, request, form, project):
        return render(
            request,
            self.template_name,
            {"form": form, "project": project, "repos": get_owned_github_repos(request.user)},
        )

    def get(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        if hasattr(project, "repository"):
            messages.info(request, "A repository is already linked.")
            return redirect("project_detail", pk=pk)
        return self._render(request, LinkRepoForm(), project)

    def post(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        project = get_object_or_404(Project, pk=pk, created_by=request.user)

        if hasattr(project, "repository"):
            messages.info(request, "A repository is already linked.")
            return redirect("project_detail", pk=pk)

        form = LinkRepoForm(request.POST)

        if not form.is_valid():
            return self._render(request, form, project)

        repo_url = form.cleaned_data["repo_url"]

        owner, repo_name = parse_github_repo_url(repo_url)
        if owner is None:
            form.add_error(
                "repo_url",
                "Enter a valid GitHub repository URL (e.g. https://github.com/owner/repo).",
            )
            messages.error(request, "Enter a valid GitHub repository URL")
            return self._render(request, form, project)

        try:
            gh = request.user.githubaccount
            plain_token = decrypt_token(gh.access_token)
        except (GitHubAccount.DoesNotExist, ValueError):
            messages.error(request, "No GitHub account connected. Please connect your GitHub account first.")
            return redirect("project_detail", pk=pk)

        data, error = get_github_repo(plain_token, owner, repo_name, expected_owner=gh.github_username)
        if error:
            form.add_error("repo_url", error)
            messages.error(request, error)
            return self._render(request, form, project)

        try:
            Repository.objects.create(
                project=project,
                name=repo_name,
                url=repo_url,
                repo_id=str(data.get("id", "")),
            )
        except IntegrityError:
            messages.info(request, "A repository is already linked.")
            return redirect("project_detail", pk=pk)
        messages.success(request, "Repository linked successfully!")
        return redirect("project_detail", pk=pk)

class EditLinkRepoView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = "github/edit_repo.html"

    def _render(self, request, form, project):
        return render(
            request,
            self.template_name,
            {"form": form, "project": project, "repos": get_owned_github_repos(request.user)},
        )

    def get(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)

        if not hasattr(project, 'repository'):
            messages.error(request, "No repository linked to this project.")
            return redirect('project_detail', pk=pk)

        form = LinkRepoForm(initial={'repo_url': project.repository.url})
        return self._render(request, form, project)

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)

        if not hasattr(project, 'repository'):
            messages.error(request, "No repository linked to this project.")
            return redirect('project_detail', pk=pk)

        form = LinkRepoForm(request.POST)

        if not form.is_valid():
            return self._render(request, form, project)

        repo_url = form.cleaned_data['repo_url']

        owner, repo_name = parse_github_repo_url(repo_url)
        if owner is None:
            form.add_error(
                'repo_url',
                'Enter a valid GitHub repository URL (e.g. https://github.com/owner/repo).',
            )
            return self._render(request, form, project)

        try:
            gh = request.user.githubaccount
            plain_token = decrypt_token(gh.access_token)
        except (GitHubAccount.DoesNotExist, ValueError):
            messages.error(request, "GitHub account error. Please reconnect.")
            return redirect('project_detail', pk=pk)

        data, error = get_github_repo(plain_token, owner, repo_name, expected_owner=gh.github_username)
        if error:
            form.add_error('repo_url', error)
            return self._render(request, form, project)

        try:
            repo = project.repository
            repo.name = repo_name
            repo.url = repo_url
            repo.repo_id = str(data.get('id', ''))
            repo.save()
            messages.success(request, "Repository updated successfully!")
            return redirect('project_detail', pk=pk)

        except Exception as e:
            logger.error(f"Failed to update repository for project {pk}: {e}")
            messages.error(request, "Something went wrong while updating the repository. Please try again.")
            return redirect('project_detail', pk=pk)


class DeleteRepoView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Deletes the linked GitHub repo and removes its Repository record."""

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        repo = getattr(project, "repository", None)
        if not repo:
            messages.error(request, "No repository linked to this project.")
            return redirect("project_detail", pk=pk)

        try:
            plain_token = decrypt_token(request.user.githubaccount.access_token)
        except (GitHubAccount.DoesNotExist, ValueError):
            messages.error(request, "Connect GitHub first.")
            return redirect("project_detail", pk=pk)

        owner, repo_name = parse_github_repo_url(repo.url)
        if owner is None:
            messages.error(request, "Invalid repository URL.")
            return redirect("project_detail", pk=pk)

        try:
            resp = requests.delete(
                f"https://api.github.com/repos/{owner}/{repo_name}",
                headers={"Authorization": f"Bearer {plain_token}"},
                timeout=5,
            )
        except requests.RequestException as exc:
            logger.warning("GitHub delete repo failed for project %s: %s", pk, exc)
            messages.error(request, "Could not reach GitHub. Please try again.")
            return redirect("project_detail", pk=pk)

        if resp.status_code == 204:
            repo.delete()
            messages.success(request, f'Repository "{repo_name}" was deleted from GitHub.')
        elif resp.status_code == 404:
            repo.delete()
            messages.warning(
                request,
                f'"{repo_name}" was no longer found on GitHub, so it has been unlinked from this project.',
            )
        elif resp.status_code == 401:
            gh = request.user.githubaccount
            gh.token_is_valid = False
            gh.last_checked = timezone.now()
            gh.save(update_fields=["token_is_valid", "last_checked"])
            messages.error(request, "Your GitHub token has expired or been revoked. Please reconnect GitHub.")
        elif resp.status_code == 403:
            messages.error(
                request,
                "Your GitHub token can't delete repositories. Enable delete_repo on your token in GitHub and update it here.",
            )
        else:
            try:
                error_msg = resp.json().get("message", "Unknown error")
            except ValueError:
                error_msg = f"HTTP {resp.status_code}"
            messages.error(request, f"Could not delete repository on GitHub: {error_msg}")

        return redirect("project_detail", pk=pk)


class UnlinkRepoView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Unlinks the repository from the project without deleting it on GitHub."""

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        repo = getattr(project, "repository", None)
        if not repo:
            messages.error(request, "No repository linked to this project.")
            return redirect("project_detail", pk=pk)

        repo_name = repo.name
        repo.delete()
        messages.success(request, f'Repository "{repo_name}" unlinked from this project.')
        return redirect("project_detail", pk=pk)


class OpenRepoView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Checks owner GitHub token and repo access before redirecting to GitHub."""

    def get(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        if request.user != project.created_by and request.user not in project.members.all():
            messages.error(request, "You don't have access to this project.")
            return redirect("home")

        repo = getattr(project, "repository", None)
        if not repo:
            messages.error(request, "No repository linked to this project.")
            return redirect("project_detail", pk=pk)

        owner, repo_name = parse_github_repo_url(repo.url)
        if owner is None:
            messages.error(request, "Invalid repository URL.")
            return redirect("project_detail", pk=pk)

        if request.user == project.created_by:
            if not sync_github_token_status(request.user, max_age_seconds=0):
                messages.warning(
                    request,
                    "Your GitHub access token is missing, deleted, or expired. Reconnect GitHub to manage this repository.",
                )
                return redirect("project_detail", pk=pk)

            plain_token = decrypt_token(request.user.githubaccount.access_token)
            _, error = get_github_repo(plain_token, owner, repo_name)
            if error:
                messages.warning(request, error)
                return redirect("project_detail", pk=pk)

        return redirect(repo.url)


class InviteView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = "user/invites.html"
    def get(self,request):
        received_invite = ProjectInvite.objects.filter(receiver=request.user, status='pending')
        context = {"invites": received_invite}
        return render(request, self.template_name, context)

    def post(self, request):
        invite_id = request.POST.get('invite_id')
        action = request.POST.get('action')
        invite = get_object_or_404(ProjectInvite, pk=invite_id, receiver=request.user, status='pending')

        if action == "accept":
            invite.status = "accepted"
            invite.save()
            invite.project.members.add(request.user)
            messages.success(request, f'You joined "{invite.project.title}"!')
        elif action == "reject":
            invite.status = "rejected"
            invite.save()
            messages.info(request, "Invite rejected.")

        return redirect("invites")


class SendInviteView(LoginRequiredMixin, ProfileCompleteMixin, View):
    template_name = 'core/send_invite.html'
    def get(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        prefill_email = request.GET.get('email', '')

        form = InviteForm(initial={'email': prefill_email})
        context = {"form": form, "project": project}
        return  render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        form = InviteForm(request.POST)

        if form.is_valid():
            email = form.cleaned_data['email']
            role = form.cleaned_data['role']
            message = form.cleaned_data['message']

            try:
                receiver = User.objects.get(email=email)
            except User.DoesNotExist:
                messages.error(request, "No user found with that email.")
                return render(request, self.template_name, {"form": form, "project": project})

            if receiver == request.user:
                messages.error(request, "You can't invite yourself.")
                context = {"form": form, "project": project}
                return render(request, self.template_name, context)

            if project.members.filter(pk=receiver.pk).exists():
                messages.warning(request, "This user is already a member of this project.")
                return redirect("project_detail", pk=pk)

            already_exist = ProjectInvite.objects.filter(project=project, receiver=receiver, status="pending").exists()
            if already_exist:
                messages.warning(request, "An invite is already pending for this user.")
                return redirect("project_detail", pk=pk)



            ProjectInvite.objects.create(project=project, sender=request.user, receiver=receiver, role= role,
                                         message=message)
            messages.success(request, f"Invite sent to {email}!")
            return redirect("project_detail", pk=pk)
        context = {"form": form, "project": project}
        return render(request, self.template_name, context)


class QuickInviteView(LoginRequiredMixin, View):
    def post(self, request, project_pk, user_pk):
        project = get_object_or_404(Project, pk=project_pk)
        receiver = get_object_or_404(User, pk=user_pk)

        if request.user != project.created_by:
            messages.error(request, "Only project owner can invite.")
            return redirect('project_detail', pk=project_pk)

        if project.members.filter(pk=receiver.pk).exists():
            messages.warning(request, f"{receiver.first_name or receiver.email} is already a member.")
            return redirect('project_detail', pk=project_pk)

        already_invited = ProjectInvite.objects.filter(project=project, receiver=receiver, status="pending").exists()
        if already_invited:
            messages.warning(request, f"{receiver.first_name or receiver.email} already has a pending invite.")
            return redirect('project_detail', pk=project_pk)

        url = reverse('send_invite', kwargs={'pk': project_pk})
        return redirect(f"{url}?email={receiver.email}")


class RemoveMemberView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Removes a member from a project (project owner only)."""

    def post(self, request, pk, user_pk):
        project = get_object_or_404(Project, pk=pk, created_by=request.user)
        member = get_object_or_404(User, pk=user_pk)

        if member == project.created_by:
            messages.error(request, "Project owner cannot be removed.")
        elif not project.members.filter(pk=member.pk).exists():
            messages.info(request, "User is not a member of this project.")
        else:
            reason = request.POST.get("reason", "").strip()
            if not reason:
                messages.error(request, "Please provide a reason for removing this member.")
                return redirect("project_detail", pk=pk)
            ProjectLeave.objects.create(project=project, user=member, reason=reason, by_owner=True)
            project.members.remove(member)
            messages.success(request, f"{member.first_name or member.email} removed from project.")

        return redirect("project_detail", pk=pk)


class LeaveProjectView(LoginRequiredMixin, ProfileCompleteMixin, View):
    """Allows a non-owner member to leave a project with a mandatory reason."""

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        if request.user == project.created_by:
            messages.error(request, "Project owner cannot leave the project.")
            return redirect("project_detail", pk=pk)

        if not project.members.filter(pk=request.user.pk).exists():
            messages.error(request, "You are not a member of this project.")
            return redirect("home")

        reason = request.POST.get("reason", "").strip()
        if not reason:
            messages.error(request, "Please provide a reason for leaving.")
            return redirect("project_detail", pk=pk)

        ProjectLeave.objects.create(project=project, user=request.user, reason=reason)
        project.members.remove(request.user)
        messages.success(request, f'You left "{project.title}".')
        return redirect("list_project")

