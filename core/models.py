from django.db import models

from auths.models import User


# Create your models here.


# Skill
class Skill(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


# Interest
class Interest(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


# User Profile
class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    bio = models.TextField(blank=True)
    skills = models.TextField(blank=True, help_text="e.g. Python, Django, React")
    preferred_tech_stack = models.TextField(blank=True, help_text="e.g. PostgreSQL, Docker, AWS")
    interests = models.TextField(blank=True, help_text="e.g. Open Source, AI, DevOps")
    profile_completed = models.BooleanField(default=False)

    def get_interests(self):
        return [i.strip() for i in self.interests.split(",") if i.strip()]

    def get_skills(self):
        return [s.strip() for s in self.skills.split(",") if s.strip()]

    def get_tech_stack(self):
        return [t.strip() for t in self.preferred_tech_stack.split(",") if t.strip()]

    def save(self, *args, **kwargs):
        self.profile_completed = bool(
            self.bio and self.skills and self.interests and self.preferred_tech_stack
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return self.user.username


# Project
class Project(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="created_projects")
    tech_stack = models.TextField(blank=True, help_text="e.g. Python, Java, Django, etc")
    members = models.ManyToManyField(User, related_name="projects", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def get_tech_stack(self):
        return [t.strip() for t in self.tech_stack.split(",") if t.strip()]

    def __str__(self):
        return self.title


# Project Invite (Core of your idea)
class ProjectInvite(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
    )

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="invites")
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_invites")
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_invites")

    role = models.CharField(max_length=100)
    message = models.TextField()

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.project.title} -> {self.receiver.username}"


class ProjectLeave(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="leaves")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    reason = models.TextField()
    by_owner = models.BooleanField(default=False)
    seen = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} left {self.project.title}"


# Task (Kanban)
class Task(models.Model):
    STATUS_CHOICES = (
        ('todo', 'To Do'),
        ('doing', 'Doing'),
        ('done', 'Done'),
    )

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='todo')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


# GitHub Account
class GitHubAccount(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    github_username = models.CharField(max_length=255)
    access_token = models.TextField()
    connected_at = models.DateTimeField(auto_now_add=True)
    token_is_valid = models.BooleanField(default=True)
    last_checked = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.github_username


class Repository(models.Model):
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name="repository")
    name = models.CharField(max_length=255)
    url = models.URLField()
    repo_id = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


def get_user_profile(self):
    """Get or create user profile."""
    profile, created = Profile.objects.get_or_create(user=self)
    return profile

User.add_to_class('get_user_profile', get_user_profile)
