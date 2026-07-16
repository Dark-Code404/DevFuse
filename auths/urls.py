

from django.urls import path


from auths.views import ProfileView, LogoutView, LoginView, RegisterView, EditProfileView

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),

    path("profile/", ProfileView.as_view(), name="profile"),
    path("profile/<int:pk>/", ProfileView.as_view(), name="profile_view"),
    path("profile/edit/", EditProfileView.as_view(), name="edit_profile"),

]
