from django.urls import path
from .views import ClockInView, ClockOutView, StartBreakView, EndBreakView, TaskAccomplishedView,MyRecordsView


urlpatterns = [
    path('clock-in/', ClockInView.as_view(), name='clock-in'),
    path('clock-out/', ClockOutView.as_view(), name='clock-out'),
    path('start-break/', StartBreakView.as_view(), name='start-break'),
    path('end-break/', EndBreakView.as_view(), name='end-break'),
    path('task-accomplished/', TaskAccomplishedView.as_view(), name='task-accomplished'),
    path('my-records/', MyRecordsView.as_view(), name='my-records'),
]