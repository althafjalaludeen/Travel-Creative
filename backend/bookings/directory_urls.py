from django.urls import path
from .views import (
    DestinationDetailView,
    DestinationListCreateView,
    HotelDetailView,
    HotelListCreateView,
)

urlpatterns = [
    path('destinations/', DestinationListCreateView.as_view(), name='destination-list-create'),
    path('destinations/<int:pk>/', DestinationDetailView.as_view(), name='destination-detail'),
    path('hotels/', HotelListCreateView.as_view(), name='hotel-list-create'),
    path('hotels/<int:pk>/', HotelDetailView.as_view(), name='hotel-detail'),
]
