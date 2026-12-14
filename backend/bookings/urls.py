from django.urls import path
from .views import BookingDetailView, BookingListCreateView, BookingStatsView

urlpatterns = [
    path('stats/', BookingStatsView.as_view(), name='booking-stats'),
    path('', BookingListCreateView.as_view(), name='booking-list-create'),
    path('<int:pk>/', BookingDetailView.as_view(), name='booking-detail'),
]
