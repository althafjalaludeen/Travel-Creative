import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  MapPin,
  Plus,
  Save,
  Trash2,
} from 'lucide-react';
import {
  Badge,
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
import { destinationService } from '../services/destinationService';
import { hotelService } from '../services/hotelService';
import { reminderService } from '../services/reminderService';
import {
  BOOKING_CATEGORIES,
  BOOKING_STATUSES,
  formatCurrency,
} from '../utils/bookingFormatters';
import './BookingFormPage.css';

function createEmptyStop(includeHotel = true) {
  return {
    id: undefined,
    destination: '',
    destination_name: '',
    arrival_date: '',
    departure_date: '',
    include_hotel: includeHotel,
    hotel: '',
    hotel_name: '',
    hotel_location: '',
    hotel_contact_number: '',
    check_in_date: '',
    check_in_time: '14:00',
    check_out_date: '',
    check_out_time: '11:00',
    number_of_rooms: '',
    room_type: '',
    hotel_instructions: '',
    notes: '',
    save_destination_to_directory: false,
    save_hotel_to_directory: false,
    two_hour_checkout_reminder: false,
  };
}

function isShortStayDuration(ciDate, ciTime, coDate, coTime) {
  if (!ciDate || !ciTime || !coDate || !coTime) return false;
  const start = new Date(`${ciDate}T${ciTime}`);
  const end = new Date(`${coDate}T${coTime}`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end <= start) return false;
  return (end - start) / (1000 * 60 * 60) <= 36;
}

const INITIAL_FORM = {
  category: 'COMBINED',
  status: 'PENDING',
  customer_name: '',
  customer_phone: '',
  customer_email: '',
  customer_alt_phone: '',
  number_of_travellers: '',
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
  const [stops, setStops] = useState([createEmptyStop(true)]);
  const [directoryDestinations, setDirectoryDestinations] = useState([]);
  const [directoryHotels, setDirectoryHotels] = useState([]);

  const [bookingRef, setBookingRef] = useState('');
  const [isDirty, setIsDirty] = useState(false);
  const [loading, setLoading] = useState(isEdit);
  const [loadError, setLoadError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [stopErrors, setStopErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadDirectory() {
      try {
        const [dests, hotels] = await Promise.all([
          destinationService.list({ is_active: 'true' }),
          hotelService.list({ is_active: 'true' }),
        ]);
        if (!active) return;
        setDirectoryDestinations(Array.isArray(dests) ? dests : []);
        setDirectoryHotels(Array.isArray(hotels) ? hotels : []);
      } catch {
        // Non-blocking: manual entry still works if directory fails
      }
    }

    loadDirectory();
    return () => {
      active = false;
    };
  }, []);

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
          number_of_travellers:
            data.number_of_travellers != null ? String(data.number_of_travellers) : '',
          total_amount: data.total_amount != null ? String(data.total_amount) : '0.00',
          advance_amount: data.advance_amount != null ? String(data.advance_amount) : '0.00',
          travel_notes: data.travel_notes || '',
        });

        if (Array.isArray(data.stops) && data.stops.length > 0) {
          setStops(
            data.stops.map((s) => ({
              id: s.id,
              destination: s.destination ? String(s.destination) : '',
              destination_name: s.destination_name || '',
              arrival_date: s.arrival_date || '',
              departure_date: s.departure_date || '',
              include_hotel: Boolean(s.hotel_name || s.check_in_date || s.hotel),
              hotel: s.hotel ? String(s.hotel) : '',
              hotel_name: s.hotel_name || '',
              hotel_location: s.hotel_location || '',
              hotel_contact_number: s.hotel_contact_number || '',
              check_in_date: s.check_in_date || '',
              check_in_time: s.check_in_time ? s.check_in_time.slice(0, 5) : '14:00',
              check_out_date: s.check_out_date || '',
              check_out_time: s.check_out_time ? s.check_out_time.slice(0, 5) : '11:00',
              number_of_rooms: s.number_of_rooms != null ? String(s.number_of_rooms) : '',
              room_type: s.room_type || '',
              hotel_instructions: s.hotel_instructions || '',
              notes: s.notes || '',
              save_destination_to_directory: false,
              save_hotel_to_directory: false,
              two_hour_checkout_reminder: false,
            }))
          );
          try {
            const rules = await reminderService.getBookingRules(id);
            if (active && Array.isArray(rules)) {
              setStops((prev) =>
                prev.map((st) => {
                  const shortRule = rules.find(
                    (r) =>
                      r.stop === st.id &&
                      r.event_type === 'HOTEL_CHECK_OUT' &&
                      r.rule_type === 'HOURS_BEFORE' &&
                      r.offset_value === 2
                  );
                  return shortRule ? { ...st, two_hour_checkout_reminder: shortRule.is_enabled } : st;
                })
              );
            }
          } catch {
            // Non-blocking
          }
        } else {
          setStops([
            {
              ...createEmptyStop(Boolean(data.hotel_name || data.check_in_date)),
              destination_name: data.destination || '',
              arrival_date: data.trip_start_date || '',
              departure_date: data.trip_end_date || '',
              hotel_name: data.hotel_name || '',
              hotel_location: data.hotel_location || '',
              hotel_contact_number: data.hotel_contact_number || '',
              check_in_date: data.check_in_date || '',
              check_out_date: data.check_out_date || '',
              number_of_rooms:
                data.number_of_rooms != null ? String(data.number_of_rooms) : '',
              room_type: data.room_type || '',
              hotel_instructions: data.special_hotel_instructions || '',
              notes: data.itinerary_description || '',
            },
          ]);
        }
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

  function updateStop(index, patch) {
    setIsDirty(true);
    setStops((prev) =>
      prev.map((stop, i) => (i === index ? { ...stop, ...patch } : stop))
    );
    setStopErrors((prev) => {
      if (!prev[index]) return prev;
      const next = { ...prev };
      delete next[index];
      return next;
    });
  }

  function handleSelectDirectoryDestination(index, destId) {
    if (!destId) {
      updateStop(index, { destination: '' });
      return;
    }
    const found = directoryDestinations.find((d) => String(d.id) === destId);
    if (found) {
      updateStop(index, {
        destination: String(found.id),
        destination_name: found.name,
        save_destination_to_directory: false,
      });
    }
  }

  function handleSelectDirectoryHotel(index, hotelId) {
    if (!hotelId) {
      updateStop(index, { hotel: '' });
      return;
    }
    const found = directoryHotels.find((h) => String(h.id) === hotelId);
    if (found) {
      updateStop(index, {
        hotel: String(found.id),
        hotel_name: found.name || '',
        hotel_location: found.address || found.destination_name || '',
        hotel_contact_number: found.contact_number || '',
        room_type: found.available_room_types ? found.available_room_types.split(',')[0].trim() : '',
        hotel_instructions: found.notes || '',
        save_hotel_to_directory: false,
      });
    }
  }

  function addStop() {
    setIsDirty(true);
    setStops((prev) => [...prev, createEmptyStop(form.category !== 'TRIP')]);
  }

  function removeStop(index) {
    if (stops.length <= 1) return;
    setIsDirty(true);
    setStops((prev) => prev.filter((_, i) => i !== index));
    setStopErrors({});
  }

  function moveStop(index, direction) {
    const target = index + direction;
    if (target < 0 || target >= stops.length) return;
    setIsDirty(true);
    setStops((prev) => {
      const copy = [...prev];
      const [moved] = copy.splice(index, 1);
      copy.splice(target, 0, moved);
      return copy;
    });
    setStopErrors({});
  }

  function validate() {
    const errors = {};
    const sErrors = {};

    if (!form.customer_name.trim()) {
      errors.customer_name = 'Customer full name is required.';
    }
    if (!form.customer_phone.trim() || form.customer_phone.trim().length < 7) {
      errors.customer_phone = 'Valid mobile number is required.';
    }
    if (form.customer_email.trim() && !EMAIL_REGEX.test(form.customer_email.trim())) {
      errors.customer_email = 'Enter a valid email address.';
    }
    if (form.number_of_travellers && Number(form.number_of_travellers) < 1) {
      errors.number_of_travellers = 'Number of travellers must be at least 1.';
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

    let prevEnd = null;
    let hasAnyHotel = false;

    stops.forEach((stop, idx) => {
      const se = {};
      if (!stop.destination_name.trim() && !(stop.include_hotel && stop.hotel_name.trim())) {
        se.destination_name = 'Destination or hotel name is required.';
      }
      if (stop.arrival_date && stop.departure_date && stop.departure_date < stop.arrival_date) {
        se.departure_date = 'Departure date cannot precede arrival date.';
      }

      if (stop.include_hotel) {
        if (stop.hotel_name.trim()) {
          hasAnyHotel = true;
        } else if (form.category === 'HOTEL') {
          se.hotel_name = 'Hotel name is required.';
        }
        if (stop.check_in_date && stop.check_out_date) {
          if (stop.check_out_date < stop.check_in_date) {
            se.check_out_date = 'Check-out cannot precede check-in.';
          } else if (
            stop.check_out_date === stop.check_in_date &&
            stop.check_in_time &&
            stop.check_out_time &&
            stop.check_out_time <= stop.check_in_time
          ) {
            se.check_out_time = 'Check-out time must be after check-in time on the same day.';
          }
        }
        if (stop.arrival_date && stop.check_in_date && stop.check_in_date < stop.arrival_date) {
          se.check_in_date = 'Check-in cannot precede stop arrival date.';
        }
        if (stop.departure_date && stop.check_out_date && stop.check_out_date > stop.departure_date) {
          se.check_out_date = 'Check-out cannot be after stop departure date.';
        }
        if (stop.number_of_rooms && Number(stop.number_of_rooms) < 1) {
          se.number_of_rooms = 'Must be at least 1.';
        }
      }

      const effStart = stop.arrival_date || (stop.include_hotel ? stop.check_in_date : '');
      const effEnd = stop.departure_date || (stop.include_hotel ? stop.check_out_date : '') || effStart;
      if (prevEnd && effStart && effStart < prevEnd) {
        se.arrival_date = `Stop #${idx + 1} cannot start before the previous stop ends (${prevEnd}).`;
      }
      if (effEnd) {
        prevEnd = effEnd;
      }

      if (Object.keys(se).length > 0) {
        sErrors[idx] = se;
      }
    });

    if ((form.category === 'HOTEL' || form.category === 'COMBINED') && !hasAnyHotel) {
      errors.stops = 'At least one itinerary stop must include hotel details for this category.';
    }

    setFieldErrors(errors);
    setStopErrors(sErrors);
    return Object.keys(errors).length === 0 && Object.keys(sErrors).length === 0;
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
      number_of_travellers: form.number_of_travellers ? Number(form.number_of_travellers) : null,
      total_amount: Number(form.total_amount || 0).toFixed(2),
      advance_amount: Number(form.advance_amount || 0).toFixed(2),
      travel_notes: form.travel_notes.trim(),
      stops: stops.map((s, idx) => ({
        ...(s.id ? { id: s.id } : {}),
        order: idx + 1,
        destination: s.destination ? Number(s.destination) : null,
        destination_name: s.destination_name.trim(),
        arrival_date: s.arrival_date || null,
        departure_date: s.departure_date || null,
        hotel: s.include_hotel && s.hotel ? Number(s.hotel) : null,
        hotel_name: s.include_hotel ? s.hotel_name.trim() : '',
        hotel_location: s.include_hotel ? s.hotel_location.trim() : '',
        hotel_contact_number: s.include_hotel ? s.hotel_contact_number.trim() : '',
        check_in_date: s.include_hotel && s.check_in_date ? s.check_in_date : null,
        check_in_time: s.include_hotel && s.check_in_time ? `${s.check_in_time}:00` : null,
        check_out_date: s.include_hotel && s.check_out_date ? s.check_out_date : null,
        check_out_time: s.include_hotel && s.check_out_time ? `${s.check_out_time}:00` : null,
        number_of_rooms:
          s.include_hotel && s.number_of_rooms ? Number(s.number_of_rooms) : null,
        room_type: s.include_hotel ? s.room_type.trim() : '',
        hotel_instructions: s.include_hotel ? s.hotel_instructions.trim() : '',
        notes: s.notes.trim(),
        save_destination_to_directory: Boolean(s.save_destination_to_directory && !s.destination),
        save_hotel_to_directory: Boolean(s.include_hotel && s.save_hotel_to_directory && !s.hotel),
      })),
    };

    setSaving(true);
    try {
      const saved = isEdit
        ? await bookingService.update(id, payload)
        : await bookingService.create(payload);

      // Sync explicit 2-hour checkout reminder preferences per stop if toggled
      const wantsShortStaySync = stops.some(
        (s) => s.include_hotel && (s.two_hour_checkout_reminder || isEdit)
      );
      if (wantsShortStaySync && Array.isArray(saved.stops)) {
        try {
          const existingRules = await reminderService.getBookingRules(saved.id);
          const nextRules = Array.isArray(existingRules) ? [...existingRules] : [];

          saved.stops.forEach((savedStop, idx) => {
            const formStop = stops[idx];
            if (!formStop || !formStop.include_hotel) return;
            const ruleIdx = nextRules.findIndex(
              (r) =>
                r.stop === savedStop.id &&
                r.event_type === 'HOTEL_CHECK_OUT' &&
                r.rule_type === 'HOURS_BEFORE' &&
                r.offset_value === 2
            );
            if (ruleIdx >= 0) {
              nextRules[ruleIdx] = {
                ...nextRules[ruleIdx],
                is_enabled: Boolean(formStop.two_hour_checkout_reminder),
              };
            } else if (formStop.two_hour_checkout_reminder) {
              nextRules.push({
                stop: savedStop.id,
                event_type: 'HOTEL_CHECK_OUT',
                rule_type: 'HOURS_BEFORE',
                offset_value: 2,
                delivery_time: null,
                is_enabled: true,
              });
            }
          });

          await reminderService.updateBookingRules(saved.id, nextRules);
        } catch {
          // Non-blocking: booking itself saved cleanly
        }
      }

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
            ? 'Update customer, multi-stop itinerary, hotel stays, and payment details.'
            : 'Enter customer details and build a single or multi-destination itinerary.'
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
              placeholder="e.g. Rohan Kapoor"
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
            />
          </div>
        </CardBody>
      </Card>

      {/* 2. Booking Category & Status */}
      <Card>
        <CardHeader
          title="2. Booking Category & Travellers"
          subtitle="Reservation type, status, and total group size"
        />
        <CardBody>
          <div className="tc-form-grid tc-form-grid--3">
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
          </div>
        </CardBody>
      </Card>

      {/* 3. Multi-Stop Itinerary & Hotel Stays */}
      <Card>
        <CardHeader
          title="3. Itinerary Stops & Hotels"
          subtitle="Add one or more destinations in chronological order; hotels are optional per stop"
          action={
            <Button type="button" variant="secondary" size="sm" onClick={addStop}>
              <Plus size={14} />
              <span>Add Stop</span>
            </Button>
          }
        />
        <CardBody>
          {fieldErrors.stops && (
            <div className="tc-form-alert" style={{ marginBottom: 'var(--space-4)' }}>
              <AlertCircle size={15} />
              <span>{fieldErrors.stops}</span>
            </div>
          )}

          <div className="tc-stops-list">
            {stops.map((stop, idx) => {
              const se = stopErrors[idx] || {};
              return (
                <div key={idx} className="tc-stop-card">
                  <div className="tc-stop-card__header">
                    <div className="tc-stop-card__title">
                      <MapPin size={15} style={{ color: 'var(--accent-primary)' }} />
                      <span>Stop #{idx + 1}</span>
                      {stop.destination_name && (
                        <Badge variant="neutral">{stop.destination_name}</Badge>
                      )}
                    </div>

                    <div className="tc-stop-card__controls">
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        disabled={idx === 0}
                        onClick={() => moveStop(idx, -1)}
                        aria-label={`Move stop ${idx + 1} up`}
                        title="Move up"
                      >
                        <ArrowUp size={14} />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        disabled={idx === stops.length - 1}
                        onClick={() => moveStop(idx, 1)}
                        aria-label={`Move stop ${idx + 1} down`}
                        title="Move down"
                      >
                        <ArrowDown size={14} />
                      </Button>
                      {stops.length > 1 && (
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => removeStop(idx)}
                          aria-label={`Remove stop ${idx + 1}`}
                          title="Remove stop"
                        >
                          <Trash2 size={14} />
                        </Button>
                      )}
                    </div>
                  </div>

                  <div className="tc-form-grid">
                    <div className="tc-select-field">
                      <label className="tc-select-field__label" htmlFor={`stop-dest-dir-${idx}`}>
                        Select Saved Destination
                      </label>
                      <select
                        id={`stop-dest-dir-${idx}`}
                        className="tc-select"
                        value={stop.destination}
                        onChange={(e) => handleSelectDirectoryDestination(idx, e.target.value)}
                      >
                        <option value="">Manual entry / custom destination</option>
                        {directoryDestinations.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}{d.state ? `, ${d.state}` : ''}
                          </option>
                        ))}
                      </select>
                    </div>

                    <Input
                      id={`stop-dest-name-${idx}`}
                      label={
                        <>
                          Destination<span className="tc-required-star">*</span>
                        </>
                      }
                      placeholder="e.g. Jaipur"
                      value={stop.destination_name}
                      onChange={(e) =>
                        updateStop(idx, { destination_name: e.target.value, destination: '' })
                      }
                      error={se.destination_name}
                    />

                    <Input
                      id={`stop-arr-${idx}`}
                      label="Arrival Date"
                      type="date"
                      value={stop.arrival_date}
                      onChange={(e) => updateStop(idx, { arrival_date: e.target.value })}
                      error={se.arrival_date}
                    />

                    <Input
                      id={`stop-dep-${idx}`}
                      label="Departure Date"
                      type="date"
                      value={stop.departure_date}
                      onChange={(e) => updateStop(idx, { departure_date: e.target.value })}
                      error={se.departure_date}
                    />
                  </div>

                  {!stop.destination && stop.destination_name.trim() && (
                    <label className="tc-checkbox-inline">
                      <input
                        type="checkbox"
                        checked={stop.save_destination_to_directory}
                        onChange={(e) =>
                          updateStop(idx, { save_destination_to_directory: e.target.checked })
                        }
                      />
                      <span>Save &ldquo;{stop.destination_name.trim()}&rdquo; to shared destinations</span>
                    </label>
                  )}

                  <div className="tc-stop-hotel-box">
                    <label className="tc-checkbox-inline">
                      <input
                        type="checkbox"
                        checked={stop.include_hotel}
                        onChange={(e) =>
                          updateStop(idx, { include_hotel: e.target.checked })
                        }
                      />
                      <span>Include hotel stay for this stop</span>
                    </label>

                    {stop.include_hotel && (
                      <>
                        <div className="tc-form-grid">
                          <div className="tc-select-field">
                            <label className="tc-select-field__label" htmlFor={`stop-hotel-dir-${idx}`}>
                              Select from Shared Hotel Directory
                            </label>
                            <select
                              id={`stop-hotel-dir-${idx}`}
                              className="tc-select"
                              value={stop.hotel}
                              onChange={(e) => handleSelectDirectoryHotel(idx, e.target.value)}
                            >
                              <option value="">Manual entry / custom hotel</option>
                              {directoryHotels.map((h) => (
                                <option key={h.id} value={h.id}>
                                  {h.name}{h.destination_name ? ` (${h.destination_name})` : ''}
                                </option>
                              ))}
                            </select>
                          </div>

                          <Input
                            id={`stop-hotel-name-${idx}`}
                            label="Hotel Name"
                            placeholder="e.g. Rambagh Palace"
                            value={stop.hotel_name}
                            onChange={(e) =>
                              updateStop(idx, { hotel_name: e.target.value })
                            }
                            error={se.hotel_name}
                          />

                          <Input
                            id={`stop-hotel-loc-${idx}`}
                            label="Hotel Location / Address"
                            placeholder="Area, city"
                            value={stop.hotel_location}
                            onChange={(e) => updateStop(idx, { hotel_location: e.target.value })}
                          />

                          <Input
                            id={`stop-hotel-phone-${idx}`}
                            label="Hotel Contact Number"
                            placeholder="+91 ..."
                            value={stop.hotel_contact_number}
                            onChange={(e) =>
                              updateStop(idx, { hotel_contact_number: e.target.value })
                            }
                          />

                          <Input
                            id={`stop-ci-${idx}`}
                            label="Check-in Date"
                            type="date"
                            value={stop.check_in_date}
                            onChange={(e) => updateStop(idx, { check_in_date: e.target.value })}
                            error={se.check_in_date}
                          />

                          <Input
                            id={`stop-ci-time-${idx}`}
                            label="Check-in Time"
                            type="time"
                            value={stop.check_in_time}
                            onChange={(e) => updateStop(idx, { check_in_time: e.target.value })}
                          />

                          <Input
                            id={`stop-co-${idx}`}
                            label="Check-out Date"
                            type="date"
                            value={stop.check_out_date}
                            onChange={(e) => updateStop(idx, { check_out_date: e.target.value })}
                            error={se.check_out_date}
                          />

                          <Input
                            id={`stop-co-time-${idx}`}
                            label="Check-out Time"
                            type="time"
                            value={stop.check_out_time}
                            onChange={(e) => updateStop(idx, { check_out_time: e.target.value })}
                            error={se.check_out_time}
                          />

                          <Input
                            id={`stop-rooms-${idx}`}
                            label="Number of Rooms"
                            type="number"
                            min="1"
                            placeholder="1"
                            value={stop.number_of_rooms}
                            onChange={(e) => updateStop(idx, { number_of_rooms: e.target.value })}
                            error={se.number_of_rooms}
                          />

                          <Input
                            id={`stop-room-type-${idx}`}
                            label="Room Type"
                            placeholder="e.g. Deluxe Sea View"
                            value={stop.room_type}
                            onChange={(e) => updateStop(idx, { room_type: e.target.value })}
                          />

                          <div className="tc-field tc-form-full">
                            <label
                              className="tc-field__label"
                              htmlFor={`stop-hotel-inst-${idx}`}
                            >
                              Hotel Instructions
                            </label>
                            <textarea
                              id={`stop-hotel-inst-${idx}`}
                              className="tc-textarea"
                              placeholder="Early check-in, extra bed, airport pickup..."
                              value={stop.hotel_instructions}
                              onChange={(e) =>
                                updateStop(idx, { hotel_instructions: e.target.value })
                              }
                            />
                          </div>
                        </div>

                        {stop.check_out_date && stop.check_out_time && (
                          <label className="tc-checkbox-inline">
                            <input
                              type="checkbox"
                              checked={stop.two_hour_checkout_reminder}
                              onChange={(e) =>
                                updateStop(idx, { two_hour_checkout_reminder: e.target.checked })
                              }
                            />
                            <span>
                              Remind me 2 hours before checkout
                              {isShortStayDuration(
                                stop.check_in_date,
                                stop.check_in_time,
                                stop.check_out_date,
                                stop.check_out_time
                              )
                                ? ' (Recommended for short stay)'
                                : ''}
                            </span>
                          </label>
                        )}

                        {!stop.hotel && stop.hotel_name.trim() && (
                          <label className="tc-checkbox-inline">
                            <input
                              type="checkbox"
                              checked={stop.save_hotel_to_directory}
                              onChange={(e) =>
                                updateStop(idx, { save_hotel_to_directory: e.target.checked })
                              }
                            />
                            <span>
                              Save &ldquo;{stop.hotel_name.trim()}&rdquo; to shared hotel directory
                            </span>
                          </label>
                        )}
                      </>
                    )}
                  </div>

                  <div className="tc-field">
                    <label className="tc-field__label" htmlFor={`stop-notes-${idx}`}>
                      Stop Itinerary Notes
                    </label>
                    <textarea
                      id={`stop-notes-${idx}`}
                      className="tc-textarea"
                      placeholder="Transfers, sightseeing, or activities for this stop..."
                      value={stop.notes}
                      onChange={(e) => updateStop(idx, { notes: e.target.value })}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </CardBody>
      </Card>

      {/* 4. Payment Information */}
      <Card>
        <CardHeader
          title="4. Payment Information"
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

      {/* 5. Additional Notes */}
      <Card>
        <CardHeader
          title="5. Operational Notes"
          subtitle="Internal agency notes across the entire booking"
        />
        <CardBody>
          <div className="tc-field">
            <label className="tc-field__label" htmlFor="travel_notes">
              Travel & Operational Notes
            </label>
            <textarea
              id="travel_notes"
              className="tc-textarea"
              placeholder="Internal remarks, flight references, or special coordination notes..."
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
