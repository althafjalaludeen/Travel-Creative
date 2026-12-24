import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  BellRing,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  X,
} from 'lucide-react';
import { Badge, Button } from '../ui';
import { formatDateTimeKolkata } from '../../utils/bookingFormatters';
import './ReminderCarouselModal.css';

const EVENT_LABELS = {
  TRIP_START: 'Trip Start',
  HOTEL_CHECK_IN: 'Hotel Check-in',
  HOTEL_CHECK_OUT: 'Hotel Check-out',
};

export function ReminderCarouselModal({
  groups,
  open,
  onClose,
  onAcknowledge,
  onSnooze,
  onDismiss,
}) {
  const navigate = useNavigate();
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const touchStartX = useRef(null);

  if (!open || !groups || groups.length === 0) return null;

  const safeIndex = Math.min(index, groups.length - 1);
  const currentGroup = groups[safeIndex];

  async function runOnAllEvents(actionFn) {
    setBusy(true);
    try {
      for (const ev of currentGroup.events) {
        await actionFn(ev.id);
      }
    } finally {
      setBusy(false);
    }
  }

  function handleTouchStart(e) {
    touchStartX.current = e.touches[0].clientX;
  }

  function handleTouchEnd(e) {
    if (touchStartX.current === null) return;
    const delta = e.changedTouches[0].clientX - touchStartX.current;
    touchStartX.current = null;
    if (delta > 48 && safeIndex > 0) {
      setIndex(safeIndex - 1);
    } else if (delta < -48 && safeIndex < groups.length - 1) {
      setIndex(safeIndex + 1);
    }
  }

  return (
    <div
      className="tc-rem-carousel-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Due travel reminders"
    >
      <div
        className="tc-rem-carousel"
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
      >
        <div className="tc-rem-carousel__header">
          <div className="tc-rem-carousel__title-wrap">
            <BellRing size={17} style={{ color: 'var(--accent-primary)' }} />
            <h2 className="tc-rem-carousel__title">Upcoming Travel Reminders</h2>
            <Badge variant="info">
              {safeIndex + 1} / {groups.length}
            </Badge>
          </div>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onClose}
            aria-label="Close reminder popup"
          >
            <X size={16} />
          </Button>
        </div>

        <div className="tc-rem-carousel__body">
          <div className="tc-rem-card-meta">
            <div>
              <div style={{ fontSize: 'var(--text-md)', fontWeight: 600 }}>
                {currentGroup.customer_name}
              </div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                {currentGroup.booking_reference} · {currentGroup.customer_phone}
              </div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                onClose();
                navigate(`/bookings/${currentGroup.booking_id}`);
              }}
            >
              <ExternalLink size={13} />
              <span>View Booking</span>
            </Button>
          </div>

          <div className="tc-rem-event-list">
            {currentGroup.events.map((ev) => (
              <div key={ev.id} className="tc-rem-event-item">
                <div>
                  <div style={{ fontSize: 'var(--text-sm)', fontWeight: 500 }}>
                    {EVENT_LABELS[ev.event_type] || ev.event_type}
                    {ev.rule_type === 'HOURS_BEFORE' ? ' (2h Checkout Notice)' : ''}
                  </div>
                  <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                    {ev.hotel_name || ev.destination_name || 'Itinerary milestone'} ·{' '}
                    {formatDateTimeKolkata(ev.event_datetime)}
                  </div>
                </div>
                <Badge variant={ev.rule_type === 'HOURS_BEFORE' ? 'warning' : 'teal'}>
                  {ev.rule_type === 'HOURS_BEFORE' ? '2h Prior' : 'Scheduled'}
                </Badge>
              </div>
            ))}
          </div>

          <div className="tc-rem-carousel__actions">
            <Button
              variant="primary"
              size="sm"
              disabled={busy}
              onClick={() => runOnAllEvents(onAcknowledge)}
            >
              <Check size={14} />
              <span>Acknowledge</span>
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => runOnAllEvents((id) => onSnooze(id, 60))}
            >
              <Clock size={14} />
              <span>Snooze 1h</span>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => runOnAllEvents(onDismiss)}
            >
              <span>Dismiss</span>
            </Button>
          </div>
        </div>

        <div className="tc-rem-carousel__nav">
          <Button
            variant="ghost"
            size="sm"
            disabled={safeIndex === 0}
            onClick={() => setIndex(safeIndex - 1)}
          >
            <ChevronLeft size={15} />
            <span>Previous</span>
          </Button>
          <span style={{ fontSize: 'var(--text-xs)', color: 'var(--text-tertiary)' }}>
            Swipe or use arrows
          </span>
          <Button
            variant="ghost"
            size="sm"
            disabled={safeIndex >= groups.length - 1}
            onClick={() => setIndex(safeIndex + 1)}
          >
            <span>Next</span>
            <ChevronRight size={15} />
          </Button>
        </div>
      </div>
    </div>
  );
}

