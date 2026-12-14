from django.contrib import admin
from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'booking_reference',
        'customer_name',
        'category',
        'status',
        'destination',
        'organization',
        'total_amount',
        'created_at',
    )
    list_filter = ('status', 'category', 'organization')
    search_fields = ('booking_reference', 'customer_name', 'customer_phone', 'destination', 'hotel_name')
    readonly_fields = ('booking_reference', 'remaining_amount', 'created_at', 'updated_at')
