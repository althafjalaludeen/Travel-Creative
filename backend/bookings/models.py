from decimal import Decimal
import secrets
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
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
    check_out_date = models.DateField(null=True, blank=True)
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
