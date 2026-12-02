"""
URL configuration for myproject project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.contrib import admin
from django.urls import path, include
from EntrepriseApp.views import InscriptionView
from .views import homePage, homepagewithname
from rest_framework.routers import DefaultRouter
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from ExpeditionApp.api_views import ExpeditionViewSet
from VehiculesApp.api_views import VehiculeViewSet
from OffreApp.api_views import OffreViewSet
from EntrepriseApp.api_views import EntrepriseViewSet
router=DefaultRouter()
router.register('expeditions',ExpeditionViewSet)
router.register('vehicules',VehiculeViewSet)
router.register('offres',OffreViewSet)
router.register('entreprises',EntrepriseViewSet)
urlpatterns = [
    path('users/register/', InscriptionView.as_view(), name='register'),
    path('users/',include('django.contrib.auth.urls')),
    path("", homePage, name='home'),
    path("home/<str:name>", homepagewithname),
    path('admin/', admin.site.urls),
    path('expeditions/', include('ExpeditionApp.urls')),
    path('vehicules/', include('VehiculesApp.urls')),
    path('offres/', include('OffreApp.urls')),
    path('entreprises/', include('EntrepriseApp.urls')),
    path('api-auth/', include('rest_framework.urls')),
    path('api/auth/token/', obtain_auth_token),
    path('api/auth/jwt/', TokenObtainPairView.as_view()),
    path('api/auth/jwt/refresh/', TokenRefreshView.as_view()),
    path('api/',include(router.urls))
]
