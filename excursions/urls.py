from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import LoginView, LogoutView, PerfilUsuariView, RegistreView

app_name = 'excursions'

urlpatterns = [
    path('auth/register/', RegistreView.as_view(), name='auth-register'),
    path('auth/login/', LoginView.as_view(), name='auth-login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('auth/logout/', LogoutView.as_view(), name='auth-logout'),
    path('auth/me/', PerfilUsuariView.as_view(), name='auth-me'),
]
