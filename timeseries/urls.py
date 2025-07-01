from django.urls import path
from .views import ClockInView, ClockOutView


urlpatterns = [
    path('clock-in/', ClockInView.as_view(), name='clock-in'),
    path('clock-out/', ClockOutView.as_view(), name='clock-out'),
]