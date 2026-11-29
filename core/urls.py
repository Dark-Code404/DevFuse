

from django.contrib import admin
from django.urls import path

from core.views import (
    HomeView,
    ProjectListView,
    ProjectDetailView,
    CreateProjectView,
    LinkRepoView,
    CreateRepoView,
    ConnectGitHubView,
    InviteView,
    SendInviteView,
    QuickInviteView,
    EditProjectView,
    DeleteProjectView,
    EditLinkRepoView, EditConnectGitHubView, DeleteRepoView, UnlinkRepoView, OpenRepoView,
    GitHubOAuthStartView, GitHubOAuthCallbackView, RemoveMemberView, LeaveProjectView,
)

urlpatterns = [

    path("", HomeView.as_view(), name="home"),
    path("projects/", ProjectListView.as_view(), name="list_project"),
    path("projects/create/", CreateProjectView.as_view(), name="create_project"),
    path("projects/<int:pk>/", ProjectDetailView.as_view(), name="project_detail"),

]

urlpatterns +=[

    path("projects/<int:pk>/create-repo/", CreateRepoView.as_view(), name="create_repo"),
    path("projects/<int:pk>/edit-repo/", EditLinkRepoView.as_view(), name="edit_repo"),
    path("projects/<int:pk>/delete-repo/", DeleteRepoView.as_view(), name="delete_repo"),
    path("projects/<int:pk>/unlink-repo/", UnlinkRepoView.as_view(), name="unlink_repo"),
    path("projects/<int:pk>/open-repo/", OpenRepoView.as_view(), name="open_repo"),
    path('projects/<int:pk>/edit/', EditProjectView.as_view(), name='edit_project'),
    path('projects/<int:pk>/delete/', DeleteProjectView.as_view(), name='delete_project'),
    path("projects/<int:pk>/link-repo/", LinkRepoView.as_view(), name="link_repo"),
    path("github/connect/", ConnectGitHubView.as_view(), name="connect_github"),
    path("github/edit/", EditConnectGitHubView.as_view(), name="edit_connect_github"),
    path("github/oauth/start/", GitHubOAuthStartView.as_view(), name="github_oauth_start"),
    path("github/callback/", GitHubOAuthCallbackView.as_view(), name="github_callback"),

]


urlpatterns +=[

    path("invites/", InviteView.as_view(), name="invites"),

    path("projects/<int:pk>/invite/", SendInviteView.as_view(), name="send_invite"),

    path("projects/<int:project_pk>/quick-invite/<int:user_pk>/", QuickInviteView.as_view(), name="quick_invite"),
    path("projects/<int:pk>/members/<int:user_pk>/remove/", RemoveMemberView.as_view(), name="remove_member"),
    path("projects/<int:pk>/leave/", LeaveProjectView.as_view(), name="leave_project"),

]
