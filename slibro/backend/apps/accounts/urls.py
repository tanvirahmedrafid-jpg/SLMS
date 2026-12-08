from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.RegisterView.as_view(), name='auth-register'),
    path('verify-email/', views.VerifyEmailView.as_view(), name='auth-verify-email'),
    path('login/', views.LoginView.as_view(), name='auth-login'),
    path('logout/', views.LogoutView.as_view(), name='auth-logout'),
    path('me/', views.MeView.as_view(), name='auth-me'),
    path('password-change/', views.ChangePasswordView.as_view(), name='auth-password-change'),
    path('password-reset/', views.PasswordResetRequestView.as_view(), name='auth-password-reset'),
    path('password-reset-confirm/', views.PasswordResetConfirmView.as_view(), name='auth-password-reset-confirm'),
    path('users/', views.AdminUserListView.as_view(), name='admin-user-list'),
    path('users/<int:user_id>/toggle-active/', views.AdminToggleUserActiveView.as_view(), name='admin-user-toggle'),
]
