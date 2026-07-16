from django.contrib import messages
from django.shortcuts import redirect


class RedirectAuthenticatedUserMixin:

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('home')
        return super().dispatch(request, *args, **kwargs)

class ProfileCompleteMixin:
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            profile = request.user.get_user_profile()

            if not profile.profile_completed:
                return redirect("edit_profile")

        return super().dispatch(request, *args, **kwargs)