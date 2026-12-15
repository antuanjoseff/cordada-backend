from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    CompanysCentreListView,
    ElsMeusGrupsView,
    LoginView,
    LogoutView,
    PerfilUsuariView,
    RegistreView,
    SortidaCompanysLatestView,
    SortidaDetailView,
    SortidaPuntsBatchView,
    SortidaTrackEstatView,
    SortidesListView,
)

app_name = 'excursions'

urlpatterns = [
    path('auth/register/', RegistreView.as_view(), name='auth-register'),
    path('auth/login/', LoginView.as_view(), name='auth-login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('auth/logout/', LogoutView.as_view(), name='auth-logout'),
    path('auth/me/', PerfilUsuariView.as_view(), name='auth-me'),
    path('grups/', ElsMeusGrupsView.as_view(), name='grups-list'),
    path('grups/companys/', CompanysCentreListView.as_view(), name='grups-companys'),
    path('sortides/', SortidesListView.as_view(), name='sortides-list'),
    path('sortides/<int:pk>/', SortidaDetailView.as_view(), name='sortides-detail'),
    path('sortides/<int:pk>/punts/', SortidaPuntsBatchView.as_view(), name='sortides-punts'),
    path('sortides/<int:pk>/track/', SortidaTrackEstatView.as_view(), name='sortides-track'),
    path('sortides/<int:pk>/companys/', SortidaCompanysLatestView.as_view(), name='sortides-companys'),
]
