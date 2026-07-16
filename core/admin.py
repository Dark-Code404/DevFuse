from django.contrib import admin
from django.contrib import admin
from .models import (
    Skill,
    Interest,
    Profile,
    Project,
    ProjectInvite,
    Task,
    GitHubAccount,
    Repository,
)
# Register your models here.


admin.site.register(Skill)
admin.site.register(Interest)
admin.site.register(Profile)
admin.site.register(Project)
admin.site.register(ProjectInvite)
admin.site.register(Task)
admin.site.register(GitHubAccount)
admin.site.register(Repository)