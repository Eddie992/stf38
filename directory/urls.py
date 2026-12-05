from django.urls import path

from . import views

urlpatterns = [
    path('branches/', views.BranchListView.as_view(), name='branch-list'),
    path('branches/<int:pk>/', views.BranchDetailView.as_view(), name='branch-detail'),
    path('branches/<int:pk>/extensions/', views.BranchExtensionListView.as_view(), name='branch-extension-list'),
    path('branches/<int:pk>/extensions/order/', views.BranchExtensionOrderView.as_view(), name='branch-extension-order'),
    path('branches/<int:pk>/extensions/<int:ext_id>/', views.BranchExtensionDetailView.as_view(), name='branch-extension-detail'),
    path('branches/<int:pk>/import/', views.BranchImportView.as_view(), name='branch-import'),
    path('branches/<int:pk>/export/', views.BranchExportView.as_view(), name='branch-export'),
    path('branches/<int:pk>/officers/', views.BranchOfficersView.as_view(), name='branch-officers'),
    path('template/', views.TemplateView.as_view(), name='extension-template'),
    path('formats/', views.SupportedFormatsView.as_view(), name='extension-formats'),
]
