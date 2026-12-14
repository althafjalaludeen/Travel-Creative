import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { AlertCircle, ArrowLeft, Save } from 'lucide-react';
import {
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  Input,
  LoadingState,
  PageHeader,
} from '../components/ui';
import { bookingService } from '../services/bookingService';
import {
  BOOKING_CATEGORIES,
  BOOKING_STATUSES,
  formatCurrency,
} from '../utils/bookingFormatters';
import './BookingFormPage.css';

const INITIAL_FORM = {
  category: 'COMBINED',
  status: 'PENDING',
  customer_name: '',
  customer_phone: '',
  customer_email: '',
  customer_alt_phone: '',
  destination: '',
  trip_start_date: '',
  trip_end_date: '',
  number_of_travellers: '',
  itinerary_description: '',
  hotel_name: '',
  hotel_location: '',
  hotel_contact_number: '',
  check_in_date: '',
  check_out_date: '',
  number_of_rooms: '',
  room_type: '',
  special_hotel_instructions: '',
  total_amount: '0.00',
  advance_amount: '0.00',
  travel_notes: '',
};

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function BookingFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();

  const [form, setForm] = useState(INITIAL_FORM);
  const [bookingRef, setBookingRef] = useState('');
  const [isDirty, setIsDirty] = useState(false);
  const [loading, setLoading] = useState(isEdit);
  const [loadError, setLoadError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isEdit) return;
    let active = true;

    async function loadBooking() {
      try {
        const data = await bookingService.get(id);
        if (!active) return;
        setBookingRef(data.booking_reference || '');
        setForm({
          category: data.category || 'COMBINED',
          status: data.status || 'PENDING',
          customer_name: data.customer_name || '',
          customer_phone: data.customer_phone || '',
          customer_email: data.customer_email || '',
          customer_alt_phone: data.customer_alt_phone || '',
          destination: data.destination || '',
          trip_start_date: data.trip_start_date || '',
          trip_end_date: data.trip_end_date || '',
          number_of_travellers:
            data.number_of_travellers != null ? String(data.number_of_travellers) : '',
          itinerary_description: data.itinerary_description || '',
          hotel_name: data.hotel_name || '',
          hotel_location: data.hotel_location || '',
          hotel_contact_number: data.hotel_contact_number || '',
          check_in_date: data.check_in_date || '',
          check_out_date: data.check_out_date || '',
          number_of_rooms: data.number_of_rooms != null ? String(data.number_of_rooms) : '',
          room_type: data.room_type || '',
          special_hotel_instructions: data.special_hotel_instructions || '',
          total_amount: data.total_amount != null ? String(data.total_amount) : '0.00',
          advance_amount: data.advance_amount != null ? String(data.advance_amount) : '0.00',
          travel_notes: data.travel_notes || '',
        });
      } catch (err) {
        if (active) {
          setLoadError(err?.message || 'Unable to load booking.');
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadBooking();
    return () => {
      active = false;
    };
  }, [id, isEdit]);

  useEffect(() => {
    function handleBeforeUnload(e) {
      if (isDirty && !saving) {
        e.preventDefault();
        e.returnValue = '';
      }
    }
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [isDirty, saving]);

  const showTravelSection = form.category === 'TRIP' || form.category === 'COMBINED';
  const showHotelSection = form.category === 'HOTEL' || form.category === 'COMBINED';

  const remainingPreview = useMemo(() => {
    const total = Number(form.total_amount || 0);
    const advance = Number(form.advance_amount || 0);
    if (Number.isNaN(total) || Number.isNaN(advance)) return '0.00';
    return Math.max(0, total - advance).toFixed(2);
  }, [form.total_amount, form.advance_amount]);

  function updateField(name, value) {
    setIsDirty(true);
    setForm((prev) => ({ ...prev, [name]: value }));
    if (fieldErrors[name]) {
      setFieldErrors((prev) => ({ ...prev, [name]: '' }));
    }
  }

  function validate() {
    const errors = {};

    if (!form.customer_name.trim()) {
      errors.customer_name = 'Customer full name is required.';
    }
    if (!form.customer_phone.trim() || form.customer_phone.trim().length < 7) {
      errors.customer_phone = 'Valid mobile number is required.';
    }
    if (form.customer_email.trim() && !EMAIL_REGEX.test(form.customer_email.trim())) {
      errors.customer_email = 'Enter a valid email address.';
    }

    if (showTravelSection) {
      if (!form.destination.trim()) {
        errors.destination = 'Destination is required for Trip and Combined bookings.';
      }
      if (!form.trip_start_date) {
        errors.trip_start_date = 'Trip start date is required.';
      }
      if (form.trip_start_date && form.trip_end_date && form.trip_end_date < form.trip_start_date) {
        errors.trip_end_date = 'Trip end date cannot be earlier than trip start date.';
      }
      if (form.number_of_travellers && Number(form.number_of_travellers) < 1) {
        errors.number_of_travellers = 'Number of travellers must be at least 1.';
      }
    }

    if (showHotelSection) {
      if (!form.hotel_name.trim()) {
        errors.hotel_name = 'Hotel name is required for Hotel and Combined bookings.';
      }
      if (!form.check_in_date) {
        errors.check_in_date = 'Check-in date is required.';
      }
      if (!form.check_out_date) {
        errors.check_out_date = 'Check-out date is required.';
      }
      if (form.check_in_date && form.check_out_date && form.check_out_date < form.check_in_date) {
        errors.check_out_date = 'Check-out date cannot be earlier than check-in date.';
      }
      if (form.number_of_rooms && Number(form.number_of_rooms) < 1) {
        errors.number_of_rooms = 'Number of rooms must be at least 1.';
      }
    }

    const total = Number(form.total_amount || 0);
    const advance = Number(form.advance_amount || 0);
    if (Number.isNaN(total) || total < 0) {
      errors.total_amount = 'Total amount must be 0 or greater.';
    }
    if (Number.isNaN(advance) || advance < 0) {
      errors.advance_amount = 'Advance amount must be 0 or greater.';
    } else if (!Number.isNaN(total) && advance > total) {
      errors.advance_amount = 'Advance amount cannot exceed total booking amount.';
    }

    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitError('');
    if (!validate()) return;

    const payload = {
      category: form.category,
      status: form.status,
      customer_name: form.customer_name.trim(),
      customer_phone: form.customer_phone.trim(),
      customer_email: form.customer_email.trim(),
      customer_alt_phone: form.customer_alt_phone.trim(),
      destination: showTravelSection ? form.destination.trim() : '',
      trip_start_date: showTravelSection && form.trip_start_date ? form.trip_start_date : null,
      trip_end_date: showTravelSection && form.trip_end_date ? form.trip_end_date : null,
      number_of_travellers:
        showTravelSection && form.number_of_travellers
          ? Number(form.number_of_travellers)
          : null,
      itinerary_description: showTravelSection ? form.itinerary_description.trim() : '',
      hotel_name: showHotelSection ? form.hotel_name.trim() : '',
      hotel_location: showHotelSection ? form.hotel_location.trim() : '',
      hotel_contact_number: showHotelSection ? form.hotel_contact_number.trim() : '',
      check_in_date: showHotelSection && form.check_in_date ? form.check_in_date : null,
      check_out_date: showHotelSection && form.check_out_date ? form.check_out_date : null,
      number_of_rooms:
        showHotelSection && form.number_of_rooms ? Number(form.number_of_rooms) : null,
      room_type: showHotelSection ? form.room_type.trim() : '',
      special_hotel_instructions: showHotelSection
        ? form.special_hotel_instructions.trim()
        : '',
      total_amount: Number(form.total_amount || 0).toFixed(2),
      advance_amount: Number(form.advance_amount || 0).toFixed(2),
      travel_notes: form.travel_notes.trim(),
    };

    setSaving(true);
    try {
      const saved = isEdit
        ? await bookingService.update(id, payload)
        : await bookingService.create(payload);
      setIsDirty(false);
      navigate(`/bookings/${saved.id}`, { replace: true });
    } catch (err) {
      if (err?.data && typeof err.data === 'object') {
        const mapped = {};
        Object.entries(err.data).forEach(([key, val]) => {
          mapped[key] = Array.isArray(val) ? String(val[0]) : String(val);
        });
        setFieldErrors((prev) => ({ ...prev, ...mapped }));
      }
      setSubmitError(err?.message || 'Could not save booking. Please review the form.');
    } finally {
      setSaving(false);
    }
  }

  function handleCancel() {
    if (isDirty && !window.confirm('Discard unsaved booking changes?')) {
      return;
    }
    navigate(isEdit ? `/bookings/${id}` : '/bookings');
  }

  if (loading) {
    return (
      <div className="tc-booking-form-page">
        <PageHeader title="Edit Booking" />
        <Card>
          <CardBody>
            <LoadingState rows={6} label="Loading booking details..." />
          </CardBody>
        </Card>
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="tc-booking-form-page">
        <PageHeader title="Edit Booking" />
        <Card>
          <CardBody>
            <EmptyState
              icon={AlertCircle}
              title="Unable to load booking"
              description={loadError}
              action={
                <Button variant="secondary" onClick={() => navigate('/bookings')}>
                  Back to Bookings
                </Button>
              }
            />
          </CardBody>
        </Card>
      </div>
    );
  }

  return (
    <form className="tc-booking-form-page" onSubmit={handleSubmit} noValidate>
      <PageHeader
        title={isEdit ? `Edit Booking ${bookingRef}` : 'Create Booking'}
        subtitle={
          isEdit
            ? 'Update customer, travel, hotel, and payment details.'
            : 'Enter customer, travel, and hotel reservation details manually.'
        }
        actions={
          <Button variant="ghost" onClick={handleCancel}>
            <ArrowLeft size={16} />
            <span>Back</span>
          </Button>
        }
      />

      {submitError && (
        <div className="tc-form-alert" role="alert">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{submitError}</span>
        </div>
      )}

      {/* 1. Customer Information */}
      <Card>
        <CardHeader
          title="1. Customer Information"
          subtitle="Stored directly with this booking record"
        />
        <CardBody>
          <div className="tc-form-grid">
            <Input
              id="customer_name"
              label={
                <>
                  Customer Full Name<span className="tc-required-star">*</span>
                </>
              }
              placeholder="e.g. Amelia Brooks"
              value={form.customer_name}
              onChange={(e) => updateField('customer_name', e.target.value)}
              error={fieldErrors.customer_name}
            />
            <Input
              id="customer_phone"
              label={
                <>
                  Mobile Number<span className="tc-required-star">*</span>
                </>
              }
              placeholder="e.g. +91 98765 43210"
              value={form.customer_phone}
              onChange={(e) => updateField('customer_phone', e.target.value)}
              error={fieldErrors.customer_phone}
            />
            <Input
              id="customer_email"
              label="Email Address"
              type="email"
              placeholder="customer@example.com"
              value={form.customer_email}
              onChange={(e) => updateField('customer_email', e.target.value)}
              error={fieldErrors.customer_email}
            />
            <Input
              id="customer_alt_phone"
              label="Alternate Contact Number"
              placeholder="Optional secondary number"
              value={form.customer_alt_phone}
              onChange={(e) => updateField('customer_alt_phone', e.target.value)}
              error={fieldErrors.customer_alt_phone}
            />
          </div>
        </CardBody>
      </Card>

      {/* 2. Booking Category & Status */}
      <Card>
        <CardHeader
          title="2. Booking Category"
          subtitle="Select reservation type and current status"
        />
        <CardBody>
          <div className="tc-form-grid">
            <div className="tc-select-field">
              <label className="tc-select-field__label" htmlFor="category">
                Booking Category<span className="tc-required-star">*</span>
              </label>
              <select
                id="category"
                className="tc-select"
                value={form.category}
                onChange={(e) => updateField('category', e.target.value)}
              >
                {BOOKING_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="tc-select-field">
              <label className="tc-select-field__label" htmlFor="status">
                Booking Status<span className="tc-required-star">*</span>
              </label>
              <select
                id="status"
                className="tc-select"
                value={form.status}
                onChange={(e) => updateField('status', e.target.value)}
              >
                {BOOKING_STATUSES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
              {fieldErrors.status && (
                <span className="tc-field__error">{fieldErrors.status}</span>
              )}
            </div>
          </div>
        </CardBody>
      </Card>

      {/* 3. Travel Information */}
      {showTravelSection && (
        <Card>
          <CardHeader
            title="3. Travel Information"
            subtitle="Destination, trip dates, and itinerary overview"
          />
          <CardBody>
            <div className="tc-form-grid">
              <Input
                id="destination"
                label={
                  <>
                    Destination<span className="tc-required-star">*</span>
                  </>
                }
                placeholder="e.g. Manali, Himachal Pradesh"
                value={form.destination}
                onChange={(e) => updateField('destination', e.target.value)}
                error={fieldErrors.destination}
              />
              <Input
                id="number_of_travellers"
                label="Number of Travellers"
                type="number"
                min="1"
                placeholder="e.g. 2"
                value={form.number_of_travellers}
                onChange={(e) => updateField('number_of_travellers', e.target.value)}
                error={fieldErrors.number_of_travellers}
              />
              <Input
                id="trip_start_date"
                label={
                  <>
                    Trip Start Date<span className="tc-required-star">*</span>
                  </>
                }
                type="date"
                value={form.trip_start_date}
                onChange={(e) => updateField('trip_start_date', e.target.value)}
                error={fieldErrors.trip_start_date}
              />
              <Input
                id="trip_end_date"
                label="Trip End Date"
                type="date"
                value={form.trip_end_date}
                onChange={(e) => updateField('trip_end_date', e.target.value)}
                error={fieldErrors.trip_end_date}
              />
              <div className="tc-field tc-form-full">
                <label className="tc-field__label" htmlFor="itinerary_description">
                  Itinerary Description
                </label>
                <textarea
                  id="itinerary_description"
                  className="tc-textarea"
                  placeholder="Day-wise plan, flights, transfers, or sightseeing notes..."
                  value={form.itinerary_description}
                  onChange={(e) => updateField('itinerary_description', e.target.value)}
                />
              </div>
            </div>
          </CardBody>
        </Card>
      )}

      {/* 4. Hotel Information */}
      {showHotelSection && (
        <Card>
          <CardHeader
            title="4. Hotel Information"
            subtitle="Accommodation details and check-in/out schedule"
          />
          <CardBody>
            <div className="tc-form-grid">
              <Input
                id="hotel_name"
                label={
                  <>
                    Hotel Name<span className="tc-required-star">*</span>
                  </>
                }
                placeholder="e.g. Taj Fort Aguada Resort"
                value={form.hotel_name}
                onChange={(e) => updateField('hotel_name', e.target.value)}
                error={fieldErrors.hotel_name}
              />
              <Input
                id="hotel_location"
                label="Hotel Location"
                placeholder="e.g. Sinquerim, Goa"
                value={form.hotel_location}
                onChange={(e) => updateField('hotel_location', e.target.value)}
              />
              <Input
                id="hotel_contact_number"
                label="Hotel Contact Number"
                placeholder="e.g. +91 832 664 5858"
                value={form.hotel_contact_number}
                onChange={(e) => updateField('hotel_contact_number', e.target.value)}
                error={fieldErrors.hotel_contact_number}
              />
              <Input
                id="room_type"
                label="Room Type"
                placeholder="e.g. Deluxe Sea View"
                value={form.room_type}
                onChange={(e) => updateField('room_type', e.target.value)}
              />
              <Input
                id="check_in_date"
                label={
                  <>
                    Check-in Date<span className="tc-required-star">*</span>
                  </>
                }
                type="date"
                value={form.check_in_date}
                onChange={(e) => updateField('check_in_date', e.target.value)}
                error={fieldErrors.check_in_date}
              />
              <Input
                id="check_out_date"
                label={
                  <>
                    Check-out Date<span className="tc-required-star">*</span>
                  </>
                }
                type="date"
                value={form.check_out_date}
                onChange={(e) => updateField('check_out_date', e.target.value)}
                error={fieldErrors.check_out_date}
              />
              <Input
                id="number_of_rooms"
                label="Number of Rooms"
                type="number"
                min="1"
                placeholder="e.g. 1"
                value={form.number_of_rooms}
                onChange={(e) => updateField('number_of_rooms', e.target.value)}
                error={fieldErrors.number_of_rooms}
              />
              <div className="tc-field tc-form-full">
                <label className="tc-field__label" htmlFor="special_hotel_instructions">
                  Special Hotel Instructions
                </label>
                <textarea
                  id="special_hotel_instructions"
                  className="tc-textarea"
                  placeholder="Early check-in, extra bed, airport pickup, or dietary requests..."
                  value={form.special_hotel_instructions}
                  onChange={(e) => updateField('special_hotel_instructions', e.target.value)}
                />
              </div>
            </div>
          </CardBody>
        </Card>
      )}

      {/* 5. Payment Information */}
      <Card>
        <CardHeader
          title="5. Payment Information"
          subtitle="Amounts in INR; remaining balance is calculated automatically"
        />
        <CardBody>
          <div className="tc-form-grid tc-form-grid--3">
            <Input
              id="total_amount"
              label="Total Booking Amount"
              type="number"
              step="0.01"
              min="0"
              value={form.total_amount}
              onChange={(e) => updateField('total_amount', e.target.value)}
              error={fieldErrors.total_amount}
            />
            <Input
              id="advance_amount"
              label="Advance Amount"
              type="number"
              step="0.01"
              min="0"
              value={form.advance_amount}
              onChange={(e) => updateField('advance_amount', e.target.value)}
              error={fieldErrors.advance_amount}
            />
            <div className="tc-field">
              <span className="tc-field__label">Remaining Balance</span>
              <div className="tc-readonly-box">{formatCurrency(remainingPreview)}</div>
            </div>
          </div>
        </CardBody>
      </Card>

      {/* 6. Additional Notes */}
      <Card>
        <CardHeader
          title="6. Additional Notes"
          subtitle="Internal agency notes for operations and follow-up"
        />
        <CardBody>
          <div className="tc-field">
            <label className="tc-field__label" htmlFor="travel_notes">
              Travel & Operational Notes
            </label>
            <textarea
              id="travel_notes"
              className="tc-textarea"
              placeholder="Internal remarks, supplier references, or special coordination notes..."
              value={form.travel_notes}
              onChange={(e) => updateField('travel_notes', e.target.value)}
            />
          </div>
        </CardBody>
      </Card>

      <div className="tc-form-actions">
        <Button variant="secondary" onClick={handleCancel} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={saving}>
          <Save size={16} />
          <span>{saving ? 'Saving...' : 'Save Booking'}</span>
        </Button>
      </div>
    </form>
  );
}
