from django.urls import path
from .views import OrganizationDetailView, OrganizationSetupView

urlpatterns = [
    path('setup/', OrganizationSetupView.as_view(), name='organization-setup'),
    path('', OrganizationDetailView.as_view(), name='organization-detail'),
]
