from django.urls import path
from .views import ClockInView


urlpatterns = [
    path('clock-in/', ClockInView.as_view(), name='clock-in'),
]