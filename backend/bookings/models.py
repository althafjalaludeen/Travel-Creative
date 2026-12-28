from decimal import Decimal
import secrets
import uuid
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


def generate_booking_reference():
    date_part = timezone.localdate().strftime('%Y%m%d')
    random_part = secrets.token_hex(2).upper()
    return f'TC-{date_part}-{random_part}'


class Booking(models.Model):
    """Internal travel agency booking record with embedded customer, travel, hotel, and financial details."""

    class Category(models.TextChoices):
        HOTEL = 'HOTEL', 'Hotel Booking'
        TRIP = 'TRIP', 'Trip / Tour'
        COMBINED = 'COMBINED', 'Combined Booking'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        ONGOING = 'ONGOING', 'Ongoing'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    # A. Booking identification & audit
    sync_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    version = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    booking_reference = models.CharField(
        max_length=32,
        unique=True,
        editable=False,
        db_index=True,
    )
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.COMBINED,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_bookings',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='updated_bookings',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # B. Customer information (stored directly on booking; no customer accounts)
    customer_name = models.CharField(max_length=255)
    customer_phone = models.CharField(max_length=30)
    customer_email = models.EmailField(blank=True)
    customer_alt_phone = models.CharField(max_length=30, blank=True)

    # C. Travel information
    destination = models.CharField(max_length=255, blank=True)
    trip_start_date = models.DateField(null=True, blank=True)
    trip_end_date = models.DateField(null=True, blank=True)
    number_of_travellers = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    travel_notes = models.TextField(blank=True)
    itinerary_description = models.TextField(blank=True)

    # D. Hotel information
    hotel_name = models.CharField(max_length=255, blank=True)
    hotel_location = models.CharField(max_length=255, blank=True)
    hotel_contact_number = models.CharField(max_length=30, blank=True)
    check_in_date = models.DateField(null=True, blank=True)
    check_in_time = models.TimeField(null=True, blank=True)
    check_out_date = models.DateField(null=True, blank=True)
    check_out_time = models.TimeField(null=True, blank=True)
    number_of_rooms = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    room_type = models.CharField(max_length=120, blank=True)
    special_hotel_instructions = models.TextField(blank=True)

    # E. Financial information
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    advance_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    remaining_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'status']),
            models.Index(fields=['organization', 'category']),
            models.Index(fields=['organization', 'trip_start_date']),
            models.Index(fields=['organization', 'check_in_date']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_booking_version_pos',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            candidate = generate_booking_reference()
            while Booking.objects.filter(booking_reference=candidate).exists():
                candidate = generate_booking_reference()
            self.booking_reference = candidate

        total = self.total_amount if self.total_amount is not None else Decimal('0.00')
        advance = self.advance_amount if self.advance_amount is not None else Decimal('0.00')
        self.remaining_amount = max(Decimal('0.00'), total - advance)

        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.booking_reference} - {self.customer_name}'


class Destination(models.Model):
    """Organization-wide shared destination directory."""

    sync_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    version = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='destinations',
    )
    name = models.CharField(max_length=255)
    state = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=120, blank=True, default='India')
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_destinations',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='updated_destinations',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'state']
        constraints = [
            models.UniqueConstraint(
                Lower('name'),
                Lower('state'),
                Lower('country'),
                models.F('organization'),
                name='uniq_destination_org_name_state_country_ci',
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_destination_version_pos',
            ),
        ]

    def __str__(self):
        parts = [self.name, self.state, self.country]
        return ', '.join([p for p in parts if p])


class Hotel(models.Model):
    """Organization-wide shared hotel directory."""

    sync_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    version = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='hotels',
    )
    destination = models.ForeignKey(
        Destination,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='hotels',
    )
    destination_name = models.CharField(max_length=255, blank=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    contact_number = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    available_room_types = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_hotels',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='updated_hotels',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                Lower('name'),
                Lower('destination_name'),
                models.F('organization'),
                name='uniq_hotel_org_name_dest_ci',
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_hotel_version_pos',
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.destination_name})' if self.destination_name else self.name


class ItineraryStop(models.Model):
    """Ordered destination stop and optional hotel stay snapshot belonging to a booking."""

    sync_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name='stops',
    )
    order = models.PositiveIntegerField(default=1)

    # Destination (optional master link + preserved snapshot)
    destination = models.ForeignKey(
        Destination,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='itinerary_stops',
    )
    destination_name = models.CharField(max_length=255, blank=True)
    arrival_date = models.DateField(null=True, blank=True)
    departure_date = models.DateField(null=True, blank=True)

    # Optional Hotel Stay (optional master link + booking-specific snapshot)
    hotel = models.ForeignKey(
        Hotel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='itinerary_stops',
    )
    hotel_name = models.CharField(max_length=255, blank=True)
    hotel_location = models.CharField(max_length=255, blank=True)
    hotel_contact_number = models.CharField(max_length=30, blank=True)
    check_in_date = models.DateField(null=True, blank=True)
    check_in_time = models.TimeField(null=True, blank=True)
    check_out_date = models.DateField(null=True, blank=True)
    check_out_time = models.TimeField(null=True, blank=True)
    number_of_rooms = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    room_type = models.CharField(max_length=120, blank=True)
    hotel_instructions = models.TextField(blank=True)

    notes = models.TextField(blank=True)

    # Migration safety markers: reverse migration only deletes unmodified legacy-migrated stops
    is_migrated_legacy = models.BooleanField(default=False, editable=False)
    migrated_modified = models.BooleanField(default=False, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'arrival_date', 'id']
        indexes = [
            models.Index(fields=['booking', 'order']),
            models.Index(fields=['arrival_date']),
            models.Index(fields=['check_in_date']),
            models.Index(fields=['check_out_date']),
        ]

    def __str__(self):
        label = self.destination_name or self.hotel_name or f'Stop {self.order}'
        return f'{self.booking.booking_reference} #{self.order}: {label}'
