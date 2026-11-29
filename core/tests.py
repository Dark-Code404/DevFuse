from unittest.mock import Mock, patch

from cryptography.fernet import Fernet
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse

from auths.models import User
from core.encryption import encrypt_token
from core.models import GitHubAccount, Profile, Project, ProjectInvite, ProjectLeave, Repository


@override_settings(GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class DeleteRepoViewTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="pw")
        Profile.objects.create(
            user=self.owner, bio="b", skills="py", interests="oss", preferred_tech_stack="dj"
        )
        GitHubAccount.objects.create(
            user=self.owner, github_username="octo", access_token=encrypt_token("ghp_test")
        )
        self.project = Project.objects.create(
            title="Demo", description="desc", created_by=self.owner
        )
        self.repo = Repository.objects.create(
            project=self.project, name="demo", url="https://github.com/octo/demo", repo_id="1"
        )
        self.url = reverse("delete_repo", args=[self.project.pk])

    @patch("core.views.requests.delete", return_value=Mock(status_code=204))
    def test_owner_deletes_github_repo(self, mock_delete):
        self.client.force_login(self.owner)
        resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("project_detail", args=[self.project.pk]))
        mock_delete.assert_called_once()
        self.assertEqual(mock_delete.call_args.args[0], "https://api.github.com/repos/octo/demo")
        self.assertFalse(Repository.objects.filter(pk=self.repo.pk).exists())

    @patch("core.views.requests.delete", return_value=Mock(status_code=403))
    def test_403_keeps_local_repo(self, mock_delete):
        self.client.force_login(self.owner)
        self.client.post(self.url)
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())

    def test_non_owner_cannot_delete(self):
        other = User.objects.create_user(email="other@example.com", password="pw")
        Profile.objects.create(
            user=other, bio="b", skills="py", interests="oss", preferred_tech_stack="dj"
        )
        self.client.force_login(other)
        resp = self.client.post(self.url)
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())


@override_settings(GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class GitHubTokenWarningTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner2@example.com", password="pw")
        Profile.objects.create(
            user=self.owner, bio="b", skills="py", interests="oss", preferred_tech_stack="dj"
        )
        self.gh = GitHubAccount.objects.create(
            user=self.owner, github_username="octo", access_token=encrypt_token("ghp_test")
        )
        self.project = Project.objects.create(
            title="Demo", description="desc", created_by=self.owner
        )
        self.repo = Repository.objects.create(
            project=self.project, name="demo", url="https://github.com/octo/demo", repo_id="1"
        )

    @patch("core.utils.requests.get", return_value=Mock(status_code=401))
    def test_revoked_token_warns_on_home_and_project_detail(self, mock_get):
        self.client.force_login(self.owner)
        home_resp = self.client.get(reverse("home"))
        self.assertContains(home_resp, "GitHub token expired or invalid.")
        self.gh.refresh_from_db()
        self.assertFalse(self.gh.token_is_valid)

        detail_resp = self.client.get(reverse("project_detail", args=[self.project.pk]))
        self.assertContains(detail_resp, "GitHub access token is missing, deleted, or expired.")

    def test_deleted_github_account_warns_on_open_repo(self):
        self.gh.delete()
        self.client.force_login(self.owner)
        resp = self.client.get(reverse("open_repo", args=[self.project.pk]), follow=True)
        self.assertRedirects(resp, reverse("project_detail", args=[self.project.pk]))
        self.assertContains(resp, "Your GitHub access token is missing, deleted, or expired.")

    @patch("core.utils.requests.get", return_value=Mock(status_code=200, json=lambda: {"id": 1}))
    def test_valid_token_redirects_to_github(self, mock_get):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse("open_repo", args=[self.project.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, "https://github.com/octo/demo")

    @patch("core.utils.requests.get", return_value=Mock(status_code=200))
    def test_ttl_skips_repeat_get_checks_but_open_repo_checks_live(self, mock_get):
        self.client.force_login(self.owner)
        self.client.get(reverse("home"))
        self.client.get(reverse("project_detail", args=[self.project.pk]))
        self.assertEqual(mock_get.call_count, 1)

        self.client.get(reverse("open_repo", args=[self.project.pk]))
        self.assertEqual(mock_get.call_count, 3)  # live token check + repo check


@override_settings(
    GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    GITHUB_CLIENT_ID="cid_123",
    GITHUB_CLIENT_SECRET="csec_456",
)
class GitHubOAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="oauth@example.com", password="pw")
        Profile.objects.create(
            user=self.user, bio="b", skills="py", interests="oss", preferred_tech_stack="dj"
        )
        self.client.force_login(self.user)

    def test_oauth_start_sets_state_and_redirects_to_github(self):
        resp = self.client.get(reverse("github_oauth_start"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.url.startswith("https://github.com/login/oauth/authorize?"))
        self.assertIn("client_id=cid_123", resp.url)
        self.assertIn("scope=repo+delete_repo", resp.url)
        self.assertTrue(self.client.session.get("github_oauth_state"))

    def test_callback_rejects_bad_state(self):
        session = self.client.session
        session["github_oauth_state"] = "expected"
        session.save()

        resp = self.client.get(reverse("github_callback"), {"code": "abc", "state": "wrong"})
        self.assertRedirects(resp, reverse("connect_github"))
        self.assertFalse(GitHubAccount.objects.filter(user=self.user).exists())

    @patch("core.views.requests.get", return_value=Mock(status_code=200, json=lambda: {"login": "octocat"}))
    @patch("core.views.requests.post", return_value=Mock(status_code=200, json=lambda: {"access_token": "gho_secret"}))
    def test_callback_exchanges_code_and_saves_encrypted_account(self, mock_post, mock_get):
        session = self.client.session
        session["github_oauth_state"] = "good_state"
        session.save()

        resp = self.client.get(reverse("github_callback"), {"code": "abc", "state": "good_state"})
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        account = GitHubAccount.objects.get(user=self.user)
        self.assertEqual(account.github_username, "octocat")
        self.assertNotEqual(account.access_token, "gho_secret")
        self.assertTrue(account.token_is_valid)


@override_settings(GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class LinkOwnRepoOnlyTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="linker@example.com", password="pw")
        Profile.objects.create(
            user=self.owner, bio="b", skills="py", interests="oss", preferred_tech_stack="dj"
        )
        GitHubAccount.objects.create(
            user=self.owner, github_username="octo", access_token=encrypt_token("gho_test")
        )
        self.project = Project.objects.create(
            title="Demo", description="desc", created_by=self.owner
        )
        self.client.force_login(self.owner)

    @patch("core.utils.requests.get", return_value=Mock(status_code=200, json=lambda: []))
    def test_rejects_other_users_repo_without_calling_github(self, mock_get):
        resp = self.client.post(
            reverse("link_repo", args=[self.project.pk]),
            {"repo_url": "https://github.com/other/repo"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "You can only link repositories owned by octo.")
        self.assertEqual(mock_get.call_args.args[0], "https://api.github.com/user/repos")
        self.assertFalse(Repository.objects.filter(project=self.project).exists())

    @patch(
        "core.utils.requests.get",
        return_value=Mock(status_code=200, json=lambda: {"id": 9, "owner": {"login": "other"}}),
    )
    def test_rejects_redirected_repo_owned_by_someone_else(self, mock_get):
        resp = self.client.post(
            reverse("link_repo", args=[self.project.pk]),
            {"repo_url": "https://github.com/octo/transferred-repo"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "You can only link repositories owned by octo.")
        self.assertFalse(Repository.objects.filter(project=self.project).exists())

    @patch(
        "core.utils.requests.get",
        return_value=Mock(status_code=200, json=lambda: {"id": 42, "owner": {"login": "octo"}}),
    )
    def test_links_and_edits_own_repo(self, mock_get):
        resp = self.client.post(
            reverse("link_repo", args=[self.project.pk]),
            {"repo_url": "https://github.com/octo/my-repo"},
        )
        self.assertRedirects(resp, reverse("project_detail", args=[self.project.pk]))
        self.assertEqual(self.project.repository.name, "my-repo")

        resp = self.client.post(
            reverse("edit_repo", args=[self.project.pk]),
            {"repo_url": "https://github.com/other/repo"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "You can only link repositories owned by octo.")
        self.project.repository.refresh_from_db()
        self.assertEqual(self.project.repository.name, "my-repo")

    @patch("core.views.requests.delete")
    def test_unlink_repo_removes_local_link_without_calling_github(self, mock_delete):
        repo = Repository.objects.create(
            project=self.project, name="alpha", url="https://github.com/octo/alpha", repo_id="1"
        )
        resp = self.client.post(reverse("unlink_repo", args=[self.project.pk]))
        self.assertRedirects(resp, reverse("project_detail", args=[self.project.pk]))
        mock_delete.assert_not_called()
        self.assertFalse(Repository.objects.filter(pk=repo.pk).exists())

    @patch(
        "core.utils.requests.get",
        return_value=Mock(status_code=200, json=lambda: {"id": 42, "owner": {"login": "octo"}}),
    )
    @patch("core.views.Repository.objects.create", side_effect=IntegrityError)
    def test_concurrent_link_repo_handles_integrity_error(self, mock_create, mock_get):
        resp = self.client.post(
            reverse("link_repo", args=[self.project.pk]),
            {"repo_url": "https://github.com/octo/my-repo"},
        )
        self.assertRedirects(resp, reverse("project_detail", args=[self.project.pk]))

    @patch(
        "core.utils.requests.get",
        return_value=Mock(
            status_code=200,
            json=lambda: [{"name": "alpha", "html_url": "https://github.com/octo/alpha", "private": True}],
        ),
    )
    def test_link_repo_get_shows_owned_repos_and_url_input(self, mock_get):
        resp = self.client.get(reverse("link_repo", args=[self.project.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "alpha")
        self.assertContains(resp, "Private")
        self.assertContains(resp, 'name="repo_url"')
        self.assertEqual(mock_get.call_args.kwargs["params"]["affiliation"], "owner")

        Repository.objects.create(
            project=self.project, name="alpha", url="https://github.com/octo/alpha", repo_id="1"
        )
        edit_resp = self.client.get(reverse("edit_repo", args=[self.project.pk]))
        self.assertEqual(edit_resp.status_code, 200)
        self.assertContains(edit_resp, "alpha")
        self.assertContains(edit_resp, 'id="id_repo_url"')


@override_settings(GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class InviteMemberFlowTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="lead@example.com", password="pw", first_name="Lead")
        self.teammate = User.objects.create_user(email="dev@example.com", password="pw", first_name="Dev")
        for u in (self.owner, self.teammate):
            Profile.objects.create(user=u, bio="b", skills="py", interests="oss", preferred_tech_stack="dj")
        self.project = Project.objects.create(title="Demo", description="desc", created_by=self.owner)
        self.project.members.add(self.owner)

    def test_send_accept_and_prevent_reinvite_existing_member(self):
        self.client.force_login(self.owner)
        detail = self.client.get(reverse("project_detail", args=[self.project.pk]))
        self.assertContains(detail, reverse("send_invite", args=[self.project.pk]))

        resp = self.client.post(
            reverse("send_invite", args=[self.project.pk]),
            {"email": "dev@example.com", "role": "Backend", "message": "Join us"},
        )
        self.assertRedirects(resp, reverse("project_detail", args=[self.project.pk]))
        invite = ProjectInvite.objects.get(project=self.project, receiver=self.teammate)

        self.client.force_login(self.teammate)
        invites_page = self.client.get(reverse("invites"))
        self.assertContains(invites_page, "1 new")

        self.client.post(reverse("invites"), {"invite_id": invite.pk, "action": "accept"})
        self.assertTrue(self.project.members.filter(pk=self.teammate.pk).exists())

        self.client.force_login(self.owner)
        self.client.post(
            reverse("send_invite", args=[self.project.pk]),
            {"email": "dev@example.com", "role": "Backend", "message": "Again"},
        )
        self.assertEqual(ProjectInvite.objects.filter(project=self.project, receiver=self.teammate).count(), 1)

    def test_owner_can_remove_member_but_not_self_and_non_owner_blocked(self):
        self.project.members.add(self.teammate)

        self.client.force_login(self.teammate)
        resp = self.client.post(reverse("remove_member", args=[self.project.pk, self.owner.pk]))
        self.assertEqual(resp.status_code, 404)

        self.client.force_login(self.owner)
        self.client.post(reverse("remove_member", args=[self.project.pk, self.owner.pk]), {"reason": "x"})
        self.assertTrue(self.project.members.filter(pk=self.owner.pk).exists())

        self.client.post(reverse("remove_member", args=[self.project.pk, self.teammate.pk]), {"reason": "   "})
        self.assertTrue(self.project.members.filter(pk=self.teammate.pk).exists())

        self.client.post(
            reverse("remove_member", args=[self.project.pk, self.teammate.pk]),
            {"reason": "Inactive on project"},
        )
        self.assertFalse(self.project.members.filter(pk=self.teammate.pk).exists())
        self.assertTrue(
            ProjectLeave.objects.filter(project=self.project, user=self.teammate, by_owner=True).exists()
        )

        self.client.force_login(self.teammate)
        home_once = self.client.get(reverse("home"))
        self.assertContains(home_once, "Inactive on project")
        home_twice = self.client.get(reverse("home"))
        self.assertNotContains(home_twice, "Inactive on project")

    def test_member_must_give_reason_to_leave_and_owner_sees_it(self):
        self.project.members.add(self.teammate)

        self.client.force_login(self.owner)
        self.client.post(reverse("leave_project", args=[self.project.pk]), {"reason": "bye"})
        self.assertTrue(self.project.members.filter(pk=self.owner.pk).exists())

        self.client.force_login(self.teammate)
        self.client.post(reverse("leave_project", args=[self.project.pk]), {"reason": "   "})
        self.assertTrue(self.project.members.filter(pk=self.teammate.pk).exists())

        resp = self.client.post(
            reverse("leave_project", args=[self.project.pk]),
            {"reason": "Switching teams"},
        )
        self.assertRedirects(resp, reverse("list_project"))
        self.assertFalse(self.project.members.filter(pk=self.teammate.pk).exists())
        self.assertTrue(ProjectLeave.objects.filter(project=self.project, user=self.teammate).exists())

        self.client.force_login(self.owner)
        detail = self.client.get(reverse("project_detail", args=[self.project.pk]))
        self.assertContains(detail, "Switching teams")
