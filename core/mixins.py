from core.models import ProjectInvite

class NotificationMixin:
    def get_notifications(self):
        return pending_invites_context(self.request)


def pending_invites_context(request):
    if request.user.is_authenticated:
        return {
            'pending_invite_count': ProjectInvite.objects.filter(
                receiver=request.user, status='pending'
            ).count()
        }
    return {'pending_invite_count': 0}