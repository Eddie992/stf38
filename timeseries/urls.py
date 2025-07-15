from django.urls import path
from .views import ClockInView, ClockOutView, TaskAccomplishedView


urlpatterns = [
    path('clock-in/', ClockInView.as_view(), name='clock-in'),
    path('clock-out/', ClockOutView.as_view(), name='clock-out'),
    path('task-accomplished/', TaskAccomplishedView.as_view(), name='task-accomplished'),
]