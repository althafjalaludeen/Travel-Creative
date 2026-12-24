import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Ban,
  Building,
  CheckCircle2,
  MapPin,
  Pencil,
  Trash2,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  LoadingState,
  Modal,
  PageHeader,
} from '../components/ui';
import { useAuth } from '../context/useAuth';
import { bookingService } from '../services/bookingService';
import { reminderService } from '../services/reminderService';
import {
  STATUS_BADGE_VARIANT,
  formatCurrency,
  formatDateRange,
  formatDateTimeKolkata,
  formatShortDate,
  getCategoryLabel,
  getStatusLabel,
} from '../utils/bookingFormatters';
import './BookingDetailsPage.css';

export function BookingDetailsPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [booking, setBooking] = useState(null);
  const [bookingReminders, setBookingReminders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const [cancelModalOpen, setCancelModalOpen] = useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const [data, rems] = await Promise.all([
          bookingService.get(id),
          reminderService.list({ booking: id }).catch(() => []),
        ]);
        if (active) {
          setBooking(data);
          setBookingReminders(Array.isArray(rems) ? rems : []);
          setError('');
        }
      } catch (err) {
        if (active) {
          setError(err?.message || 'Unable to load booking details.');
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    load();
    return () => {
      active = false;
    };
  }, [id]);

  async function handleStatusChange(nextStatus) {
    setActionError('');
    setUpdatingStatus(true);
    try {
      const updated = await bookingService.update(id, { status: nextStatus });
      setBooking(updated);
      setCancelModalOpen(false);
    } catch (err) {
      setActionError(err?.message || 'Unable to update booking status.');
    } finally {
      setUpdatingStatus(false);
    }
  }

  async function handleDelete() {
    setActionError('');
    setUpdatingStatus(true);
    try {
      await bookingService.remove(id);
      navigate('/bookings', { replace: true });
    } catch (err) {
      setActionError(err?.message || 'Unable to delete booking.');
      setDeleteModalOpen(false);
    } finally {
      setUpdatingStatus(false);
    }
  }

  if (loading) {
    return (
      <div className="tc-booking-details">
        <PageHeader title="Booking Details" />
        <Card>
          <CardBody>
            <LoadingState rows={6} label="Loading booking details..." />
          </CardBody>
        </Card>
      </div>
    );
  }

  if (error || !booking) {
    return (
      <div className="tc-booking-details">
        <PageHeader title="Booking Details" />
        <Card>
          <CardBody>
            <EmptyState
              icon={AlertCircle}
              title="Booking not found"
              description={error || 'This booking does not exist or belongs to another organization.'}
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

  const isAdmin = user?.role === 'ADMIN';
  const isCancelled = booking.status === 'CANCELLED';
  const isCompleted = booking.status === 'COMPLETED';
  const stops = Array.isArray(booking.stops) ? booking.stops : [];

  return (
    <div className="tc-booking-details">
      <PageHeader
        title={booking.booking_reference}
        subtitle={`${booking.customer_name} · ${getCategoryLabel(booking.category)}`}
        actions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <Button variant="ghost" onClick={() => navigate('/bookings')}>
              <ArrowLeft size={16} />
              <span>All Bookings</span>
            </Button>
            <Button
              variant="secondary"
              onClick={() => navigate(`/bookings/${booking.id}/edit`)}
            >
              <Pencil size={15} />
              <span>Edit Booking</span>
            </Button>
          </div>
        }
      />

      {actionError && (
        <div className="tc-form-alert" role="alert">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{actionError}</span>
        </div>
      )}

      {/* Status & Workflow Bar */}
      <Card>
        <CardBody>
          <div className="tc-status-bar">
            <div className="tc-details-badges">
              <Badge variant={STATUS_BADGE_VARIANT[booking.status] || 'neutral'} dot>
                {getStatusLabel(booking.status)}
              </Badge>
              <Badge variant="neutral">{getCategoryLabel(booking.category)}</Badge>
              <Badge variant="info">{stops.length} {stops.length === 1 ? 'Stop' : 'Stops'}</Badge>
            </div>

            <div className="tc-status-actions">
              {booking.status === 'PENDING' && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={updatingStatus}
                  onClick={() => handleStatusChange('CONFIRMED')}
                >
                  <CheckCircle2 size={14} />
                  <span>Confirm Booking</span>
                </Button>
              )}

              {(booking.status === 'CONFIRMED' || booking.status === 'ONGOING') && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={updatingStatus}
                  onClick={() => handleStatusChange('COMPLETED')}
                >
                  <CheckCircle2 size={14} />
                  <span>Mark Completed</span>
                </Button>
              )}

              {!isCancelled && !isCompleted && (
                <Button
                  variant="danger"
                  size="sm"
                  disabled={updatingStatus}
                  onClick={() => setCancelModalOpen(true)}
                >
                  <Ban size={14} />
                  <span>Cancel Booking</span>
                </Button>
              )}

              {isCancelled && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={updatingStatus}
                  onClick={() => handleStatusChange('PENDING')}
                >
                  <span>Reopen as Pending</span>
                </Button>
              )}

              {isAdmin && (
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={updatingStatus}
                  onClick={() => setDeleteModalOpen(true)}
                >
                  <Trash2 size={14} />
                  <span>Delete</span>
                </Button>
              )}
            </div>
          </div>
        </CardBody>
      </Card>

      {/* Multi-Stop Itinerary Timeline */}
      <Card>
        <CardHeader
          title="Itinerary Timeline"
          subtitle={booking.destination || 'Ordered destination stops and hotel stays'}
        />
        <CardBody>
          {stops.length === 0 ? (
            <EmptyState
              icon={MapPin}
              title="No itinerary stops recorded"
              description="Edit this booking to add destination stops or hotel stays."
            />
          ) : (
            <div className="tc-timeline">
              {stops.map((stop, idx) => (
                <div key={stop.id || idx} className="tc-timeline-stop">
                  <div className="tc-timeline-stop__head">
                    <div className="tc-timeline-stop__title">
                      <MapPin size={16} style={{ color: 'var(--accent-primary)' }} />
                      <span>
                        Stop #{stop.order || idx + 1}: {stop.destination_name || 'Destination'}
                      </span>
                    </div>
                    <Badge variant="neutral">
                      {formatDateRange(stop.arrival_date, stop.departure_date)}
                    </Badge>
                  </div>

                  {stop.notes && (
                    <div className="tc-kv__value" style={{ color: 'var(--text-secondary)' }}>
                      {stop.notes}
                    </div>
                  )}

                  {stop.hotel_name && (
                    <div className="tc-timeline-hotel">
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: '6px',
                          fontSize: 'var(--text-xs)',
                          fontWeight: 600,
                          color: 'var(--text-secondary)',
                          marginBottom: 'var(--space-3)',
                        }}
                      >
                        <Building size={13} />
                        <span>Hotel Stay</span>
                      </div>
                      <div className="tc-kv-grid">
                        <div>
                          <div className="tc-kv__label">Hotel Name</div>
                          <div className="tc-kv__value">{stop.hotel_name}</div>
                        </div>
                        <div>
                          <div className="tc-kv__label">Location</div>
                          <div className="tc-kv__value">{stop.hotel_location || '—'}</div>
                        </div>
                        <div>
                          <div className="tc-kv__label">Check-in</div>
                          <div className="tc-kv__value">
                            {formatShortDate(stop.check_in_date)}
                            {stop.check_in_time ? ` · ${stop.check_in_time.slice(0, 5)}` : ''}
                          </div>
                        </div>
                        <div>
                          <div className="tc-kv__label">Check-out</div>
                          <div className="tc-kv__value">
                            {formatShortDate(stop.check_out_date)}
                            {stop.check_out_time ? ` · ${stop.check_out_time.slice(0, 5)}` : ''}
                          </div>
                        </div>
                        <div>
                          <div className="tc-kv__label">Room Type / Rooms</div>
                          <div className="tc-kv__value">
                            {stop.room_type || '—'}
                            {stop.number_of_rooms ? ` (${stop.number_of_rooms} rooms)` : ''}
                          </div>
                        </div>
                        <div>
                          <div className="tc-kv__label">Hotel Contact</div>
                          <div className="tc-kv__value">{stop.hotel_contact_number || '—'}</div>
                        </div>
                        {stop.hotel_instructions && (
                          <div className="tc-kv__full">
                            <div className="tc-kv__label">Hotel Instructions</div>
                            <div className="tc-kv__value">{stop.hotel_instructions}</div>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardBody>
      </Card>

      <div className="tc-details-grid">
        {/* Customer Information */}
        <Card>
          <CardHeader title="Customer Information" />
          <CardBody>
            <div className="tc-kv-grid">
              <div>
                <div className="tc-kv__label">Full Name</div>
                <div className="tc-kv__value">{booking.customer_name}</div>
              </div>
              <div>
                <div className="tc-kv__label">Mobile Number</div>
                <div className="tc-kv__value">{booking.customer_phone}</div>
              </div>
              <div>
                <div className="tc-kv__label">Email Address</div>
                <div className="tc-kv__value">{booking.customer_email || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Alternate Contact</div>
                <div className="tc-kv__value">{booking.customer_alt_phone || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Travellers</div>
                <div className="tc-kv__value">{booking.number_of_travellers ?? '—'}</div>
              </div>
            </div>
          </CardBody>
        </Card>

        {/* Audit & Notes */}
        <Card>
          <CardHeader title="Audit & Internal Notes" />
          <CardBody>
            <div className="tc-kv-grid">
              <div>
                <div className="tc-kv__label">Created By</div>
                <div className="tc-kv__value">{booking.created_by_name || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Created Date</div>
                <div className="tc-kv__value">{formatDateTimeKolkata(booking.created_at)}</div>
              </div>
              <div>
                <div className="tc-kv__label">Last Updated By</div>
                <div className="tc-kv__value">{booking.updated_by_name || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Last Updated Date</div>
                <div className="tc-kv__value">{formatDateTimeKolkata(booking.updated_at)}</div>
              </div>
              <div className="tc-kv__full">
                <div className="tc-kv__label">Operational Notes</div>
                <div className="tc-kv__value">{booking.travel_notes || '—'}</div>
              </div>
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Payment Summary */}
      <Card>
        <CardHeader title="Payment Summary" />
        <CardBody>
          <div className="tc-payment-summary">
            <div className="tc-payment-box">
              <div className="tc-kv__label">Total Booking Amount</div>
              <div className="tc-payment-box__value">
                {formatCurrency(booking.total_amount)}
              </div>
            </div>
            <div className="tc-payment-box">
              <div className="tc-kv__label">Advance Paid</div>
              <div className="tc-payment-box__value">
                {formatCurrency(booking.advance_amount)}
              </div>
            </div>
            <div className="tc-payment-box">
              <div className="tc-kv__label">Remaining Balance</div>
              <div className="tc-payment-box__value">
                {formatCurrency(booking.remaining_amount)}
              </div>
            </div>
          </div>
        </CardBody>
      </Card>

      {/* Scheduled Reminders */}
      <Card>
        <CardHeader
          title="Scheduled Reminders"
          subtitle="Automatic and custom reminders associated with this booking (Asia/Kolkata)"
          action={<Badge variant="neutral">{bookingReminders.length} total</Badge>}
        />
        <CardBody>
          {bookingReminders.length === 0 ? (
            <EmptyState
              icon={AlertCircle}
              title="No active reminders scheduled"
              description="Future trip start, check-in, and checkout events automatically generate reminders."
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
              {bookingReminders.map((rem) => (
                <div
                  key={rem.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 'var(--space-3)',
                    padding: 'var(--space-3)',
                    borderRadius: 'var(--radius-sm)',
                    backgroundColor: 'var(--bg-surface-secondary)',
                    border: '1px solid var(--border-subtle)',
                    flexWrap: 'wrap',
                  }}
                >
                  <div>
                    <div style={{ fontSize: 'var(--text-sm)', fontWeight: 500 }}>
                      {rem.event_type.replaceAll('_', ' ')}
                      {rem.rule_type === 'HOURS_BEFORE' ? ' (2h Before Checkout)' : ''}
                    </div>
                    <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                      Scheduled: {formatDateTimeKolkata(rem.scheduled_for)} · Event:{' '}
                      {formatDateTimeKolkata(rem.event_datetime)}
                    </div>
                  </div>
                  <Badge variant={rem.status === 'CANCELLED' ? 'danger' : 'info'}>
                    {rem.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardBody>
      </Card>

      {/* Cancel Confirmation Modal */}
      <Modal
        open={cancelModalOpen}
        onClose={() => setCancelModalOpen(false)}
        title={`Cancel ${booking.booking_reference}?`}
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setCancelModalOpen(false)}
              disabled={updatingStatus}
            >
              Keep Booking
            </Button>
            <Button
              variant="danger"
              onClick={() => handleStatusChange('CANCELLED')}
              disabled={updatingStatus}
            >
              {updatingStatus ? 'Cancelling...' : 'Confirm Cancellation'}
            </Button>
          </>
        }
      >
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
          Cancelling this booking marks its status as <strong>Cancelled</strong> while preserving
          the record for historical reference.
        </p>
      </Modal>

      {/* Admin Delete Confirmation Modal */}
      <Modal
        open={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        title={`Permanently delete ${booking.booking_reference}?`}
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setDeleteModalOpen(false)}
              disabled={updatingStatus}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={handleDelete}
              disabled={updatingStatus}
            >
              {updatingStatus ? 'Deleting...' : 'Delete Permanently'}
            </Button>
          </>
        }
      >
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
          This action permanently removes the booking record from the database. Consider cancelling
          the booking instead if you want to keep it for historical reference.
        </p>
      </Modal>
    </div>
  );
}
