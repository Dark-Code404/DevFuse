from core.models import ProjectInvite

class NotificationMixin:
    def get_notifications(self):
        if self.request.user.is_authenticated:
            return {
                'pending_invite_count': ProjectInvite.objects.filter(
                    receiver=self.request.user, status='pending'
                ).count()
            }
        return {'pending_invite_count': 0}