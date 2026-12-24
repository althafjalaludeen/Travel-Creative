from django.contrib import admin
from .models import Booking, Destination, Hotel, ItineraryStop


class ItineraryStopInline(admin.TabularInline):
    model = ItineraryStop
    extra = 0
    fields = (
        'order',
        'destination_name',
        'arrival_date',
        'departure_date',
        'hotel_name',
        'check_in_date',
        'check_out_date',
        'number_of_rooms',
    )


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
    inlines = [ItineraryStopInline]


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ('name', 'state', 'country', 'organization', 'is_active')
    list_filter = ('is_active', 'organization')
    search_fields = ('name', 'state', 'country')


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ('name', 'destination_name', 'contact_number', 'organization', 'is_active')
    list_filter = ('is_active', 'organization')
    search_fields = ('name', 'destination_name', 'address')
