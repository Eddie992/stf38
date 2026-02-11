from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from .views import UserRegistrationView, UserDetailView, LoginView, MeView

urlpatterns = [
    path('token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('register/', UserRegistrationView.as_view(), name='user-register'),
    path('login/', LoginView.as_view(), name='user-login'),
    path('me/', MeView.as_view(), name='user-me'),
    path('getuser/<int:user_id>/', UserDetailView.as_view(), name='user-detail'),

    path('update-user/<int:user_id>/', UserDetailView.as_view(), name='user-update'),
    path('delete-user/<int:user_id>/', UserDetailView.as_view(), name='user-delete'),
]