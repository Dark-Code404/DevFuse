from unittest.mock import Mock, patch

from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from django.urls import reverse

from auths.models import User
from core.encryption import encrypt_token
from core.models import GitHubAccount, Profile, Project, Repository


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
