from django.urls import path
from .views import UserRegistrationView, UserDetailView

urlpatterns = [
    path('register/', UserRegistrationView.as_view(), name='user-register'),
    path('getuser/<int:user_id>/', UserDetailView.as_view(), name='user-detail'),
    path('update-user/<int:user_id>/', UserDetailView.as_view(), name='user-update'),
    path('delete-user/<int:user_id>/', UserDetailView.as_view(), name='user-delete'),
] 