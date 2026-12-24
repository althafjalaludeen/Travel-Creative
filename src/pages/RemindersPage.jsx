import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { BellRing, Check, Clock, RefreshCw, X } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  LoadingState,
  PageHeader,
} from '../components/ui';
import { reminderService } from '../services/reminderService';
import { formatDateTimeKolkata } from '../utils/bookingFormatters';
import './RemindersPage.css';

const EVENT_LABELS = {
  TRIP_START: 'Trip Start',
  HOTEL_CHECK_IN: 'Hotel Check-in',
  HOTEL_CHECK_OUT: 'Hotel Check-out',
};

const STATUS_BADGE = {
  SCHEDULED: 'neutral',
  DUE: 'warning',
  SENT: 'info',
  SNOOZED: 'teal',
  ACKNOWLEDGED: 'success',
  DISMISSED: 'neutral',
  CANCELLED: 'danger',
  FAILED: 'danger',
};

export function RemindersPage() {
  const [view, setView] = useState('due');
  const [reminders, setReminders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState(null);

  const loadReminders = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await reminderService.list({ view });
      setReminders(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err?.message || 'Unable to load reminders.');
    } finally {
      setLoading(false);
    }
  }, [view]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const data = await reminderService.list({ view });
        if (active) {
          setReminders(Array.isArray(data) ? data : []);
          setError('');
        }
      } catch (err) {
        if (active) {
          setError(err?.message || 'Unable to load reminders.');
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [view]);

  async function handleAction(id, fn) {
    setBusyId(id);
    try {
      await fn(id);
      await loadReminders();
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="tc-reminders-page">
      <PageHeader
        title="Reminders & Notification Center"
        subtitle="Track trip starts, hotel check-ins, checkout notices, and delivery history."
        actions={
          <Button variant="secondary" size="sm" onClick={loadReminders} disabled={loading}>
            <RefreshCw size={14} />
            <span>Refresh</span>
          </Button>
        }
      />

      <div className="tc-view-tabs" role="tablist">
        {[
          { key: 'due', label: 'Due & Active' },
          { key: 'upcoming', label: 'Upcoming Scheduled' },
          { key: 'history', label: 'History' },
          { key: 'all', label: 'All' },
        ].map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={view === tab.key}
            className={`tc-view-tab ${view === tab.key ? 'tc-view-tab--active' : ''}`}
            onClick={() => setView(tab.key)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <Card>
        <CardBody>
          {loading ? (
            <LoadingState rows={4} label="Loading reminders..." />
          ) : error ? (
            <EmptyState
              icon={BellRing}
              title="Could not load reminders"
              description={error}
              action={
                <Button variant="secondary" size="sm" onClick={loadReminders}>
                  Try again
                </Button>
              }
            />
          ) : reminders.length === 0 ? (
            <EmptyState
              icon={BellRing}
              title="No reminders in this view"
              description="Reminders are automatically scheduled when bookings with future dates are saved."
            />
          ) : (
            <div className="tc-reminders-list">
              {reminders.map((rem) => (
                <div key={rem.id} className="tc-reminder-row">
                  <div className="tc-reminder-row__main">
                    <div className="tc-reminder-row__title">
                      <Link
                        to={`/bookings/${rem.booking}`}
                        style={{ color: 'var(--accent-primary)' }}
                      >
                        {rem.booking_reference}
                      </Link>
                      <span>· {rem.customer_name}</span>
                      <Badge variant={STATUS_BADGE[rem.status] || 'neutral'} dot>
                        {rem.status}
                      </Badge>
                      {rem.rule_type === 'HOURS_BEFORE' && (
                        <Badge variant="warning">2h Before Checkout</Badge>
                      )}
                    </div>
                    <div className="tc-reminder-row__meta">
                      {EVENT_LABELS[rem.event_type] || rem.event_type}
                      {rem.hotel_name || rem.destination_name
                        ? ` · ${rem.hotel_name || rem.destination_name}`
                        : ''}
                      {' · '}Event: {formatDateTimeKolkata(rem.event_datetime)}
                      {' · '}Notify: {formatDateTimeKolkata(rem.scheduled_for)}
                    </div>
                  </div>

                  <div className="tc-reminder-row__actions">
                    {['DUE', 'SENT', 'SNOOZED'].includes(rem.status) && (
                      <>
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={busyId === rem.id}
                          onClick={() => handleAction(rem.id, reminderService.acknowledge)}
                        >
                          <Check size={14} />
                          <span>Acknowledge</span>
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={busyId === rem.id}
                          onClick={() =>
                            handleAction(rem.id, (id) => reminderService.snooze(id, 60))
                          }
                        >
                          <Clock size={14} />
                          <span>Snooze 1h</span>
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={busyId === rem.id}
                          onClick={() => handleAction(rem.id, reminderService.dismiss)}
                        >
                          <X size={14} />
                          <span>Dismiss</span>
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
