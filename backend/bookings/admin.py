from django.contrib import admin
from .models import Booking, Destination, Hotel, ItineraryStop


class ReadOnlyAdminMixin:
    """Enforce read-only access in Django Admin so synchronized writes cannot bypass services."""

    actions = None

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ItineraryStopInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = ItineraryStop
    extra = 0
    can_delete = False
    readonly_fields = ('sync_id',)
    fields = (
        'sync_id',
        'order',
        'destination_name',
        'arrival_date',
        'departure_date',
        'hotel_name',
        'check_in_date',
        'check_in_time',
        'check_out_date',
        'check_out_time',
        'number_of_rooms',
    )


@admin.register(Booking)
class BookingAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'booking_reference',
        'sync_id',
        'version',
        'customer_name',
        'category',
        'status',
        'destination',
        'organization',
        'deleted_at',
        'created_at',
    )
    list_filter = ('status', 'category', 'organization')
    search_fields = ('booking_reference', 'customer_name', 'customer_phone', 'destination', 'hotel_name')
    inlines = [ItineraryStopInline]


@admin.register(Destination)
class DestinationAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('name', 'sync_id', 'version', 'state', 'country', 'organization', 'is_active', 'deleted_at')
    list_filter = ('is_active', 'organization')
    search_fields = ('name', 'state', 'country')


@admin.register(Hotel)
class HotelAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('name', 'sync_id', 'version', 'destination_name', 'contact_number', 'organization', 'is_active', 'deleted_at')
    list_filter = ('is_active', 'organization')
    search_fields = ('name', 'destination_name', 'address')
