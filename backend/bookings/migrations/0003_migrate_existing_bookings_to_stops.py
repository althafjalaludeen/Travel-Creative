from django.db import migrations


def forwards_migrate_bookings(apps, schema_editor):
    Booking = apps.get_model('bookings', 'Booking')
    ItineraryStop = apps.get_model('bookings', 'ItineraryStop')

    stops_to_create = []
    for booking in Booking.objects.all():
        if ItineraryStop.objects.filter(booking_id=booking.id).exists():
            continue

        has_data = any([
            booking.destination,
            booking.hotel_name,
            booking.trip_start_date,
            booking.trip_end_date,
            booking.check_in_date,
            booking.check_out_date,
        ])
        if not has_data:
            continue

        stops_to_create.append(
            ItineraryStop(
                booking_id=booking.id,
                order=1,
                destination_name=(booking.destination or booking.hotel_location or '').strip(),
                arrival_date=booking.trip_start_date or booking.check_in_date,
                departure_date=booking.trip_end_date or booking.check_out_date,
                hotel_name=(booking.hotel_name or '').strip(),
                hotel_location=(booking.hotel_location or '').strip(),
                hotel_contact_number=(booking.hotel_contact_number or '').strip(),
                check_in_date=booking.check_in_date,
                check_out_date=booking.check_out_date,
                number_of_rooms=booking.number_of_rooms,
                room_type=(booking.room_type or '').strip(),
                hotel_instructions=(booking.special_hotel_instructions or '').strip(),
                notes=(booking.itinerary_description or '').strip(),
                is_migrated_legacy=True,
                migrated_modified=False,
            )
        )

    if stops_to_create:
        ItineraryStop.objects.bulk_create(stops_to_create)


def backwards_remove_unmodified_legacy_stops(apps, schema_editor):
    ItineraryStop = apps.get_model('bookings', 'ItineraryStop')
    ItineraryStop.objects.filter(
        is_migrated_legacy=True,
        migrated_modified=False,
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0002_destination_hotel_itinerarystop_and_more'),
    ]

    operations = [
        migrations.RunPython(
            forwards_migrate_bookings,
            backwards_remove_unmodified_legacy_stops,
        ),
    ]
