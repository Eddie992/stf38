from django.urls import path
from .views import (
    CommunicationListCreateView,
    CommunicationDetailView,
    CommunicationAudiencesView,
    EmployeeDirectoryView,
    DepartmentExtensionListCreateView,
    DepartmentExtensionDetailView,
)

urlpatterns = [
    # Communications
    path('communications/',        CommunicationListCreateView.as_view(), name='communication-list-create'),
    path('communications/audiences/', CommunicationAudiencesView.as_view(), name='communication-audiences'),
    path('communications/<int:pk>/', CommunicationDetailView.as_view(),    name='communication-detail'),

    # Employee Directory
    path('directory/employees/',          EmployeeDirectoryView.as_view(), name='employee-directory-list'),
    path('directory/employees/<int:pk>/', EmployeeDirectoryView.as_view(), name='employee-directory-detail'),

    # Department Extensions
    path('directory/extensions/',          DepartmentExtensionListCreateView.as_view(), name='extension-list-create'),
    path('directory/extensions/<int:pk>/', DepartmentExtensionDetailView.as_view(),     name='extension-detail'),
]