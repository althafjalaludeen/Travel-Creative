import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Ban,
  CheckCircle2,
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
import {
  STATUS_BADGE_VARIANT,
  formatCurrency,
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
        const data = await bookingService.get(id);
        if (active) {
          setBooking(data);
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
            </div>
          </CardBody>
        </Card>

        {/* Travel Information */}
        <Card>
          <CardHeader title="Travel Information" />
          <CardBody>
            <div className="tc-kv-grid">
              <div>
                <div className="tc-kv__label">Destination</div>
                <div className="tc-kv__value">{booking.destination || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Travellers</div>
                <div className="tc-kv__value">{booking.number_of_travellers ?? '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Trip Start Date</div>
                <div className="tc-kv__value">{formatShortDate(booking.trip_start_date)}</div>
              </div>
              <div>
                <div className="tc-kv__label">Trip End Date</div>
                <div className="tc-kv__value">{formatShortDate(booking.trip_end_date)}</div>
              </div>
              <div className="tc-kv__full">
                <div className="tc-kv__label">Itinerary Description</div>
                <div className="tc-kv__value">{booking.itinerary_description || '—'}</div>
              </div>
            </div>
          </CardBody>
        </Card>

        {/* Hotel Details */}
        <Card>
          <CardHeader title="Hotel Details" />
          <CardBody>
            <div className="tc-kv-grid">
              <div>
                <div className="tc-kv__label">Hotel Name</div>
                <div className="tc-kv__value">{booking.hotel_name || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Location</div>
                <div className="tc-kv__value">{booking.hotel_location || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Check-in Date</div>
                <div className="tc-kv__value">{formatShortDate(booking.check_in_date)}</div>
              </div>
              <div>
                <div className="tc-kv__label">Check-out Date</div>
                <div className="tc-kv__value">{formatShortDate(booking.check_out_date)}</div>
              </div>
              <div>
                <div className="tc-kv__label">Room Type</div>
                <div className="tc-kv__value">{booking.room_type || '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Rooms</div>
                <div className="tc-kv__value">{booking.number_of_rooms ?? '—'}</div>
              </div>
              <div>
                <div className="tc-kv__label">Hotel Contact</div>
                <div className="tc-kv__value">{booking.hotel_contact_number || '—'}</div>
              </div>
              <div className="tc-kv__full">
                <div className="tc-kv__label">Special Hotel Instructions</div>
                <div className="tc-kv__value">{booking.special_hotel_instructions || '—'}</div>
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
