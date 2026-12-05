from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from .views import (
    UserRegistrationView, UserDetailView, LoginView, MeView, 
    SupervisorListView, UserProfileUpdateView, PendingSubordinatesView, ApproveUserView, RejectUserView,
    MyServiceCentreView,
)
urlpatterns = [
    path('token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('register/', UserRegistrationView.as_view(), name='user-register'),
    path('login/', LoginView.as_view(), name='user-login'),
    path('me/', MeView.as_view(), name='user-me'),
    path('profile/', UserProfileUpdateView.as_view(), name='user-profile-update'),
    path('service-centre/', MyServiceCentreView.as_view(), name='user-service-centre'),
    path('getuser/<int:user_id>/', UserDetailView.as_view(), name='user-detail'),
    path('supervisors/', SupervisorListView.as_view(), name='supervisor-list'),
    path('supervisors/pending/', PendingSubordinatesView.as_view(), name='supervisor-pending-list'),
    path('approve-user/<int:user_id>/', ApproveUserView.as_view(), name='approve-user'),
    path('reject-user/<int:user_id>/', RejectUserView.as_view(), name='reject-user'),
]