import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useOutletContext } from 'react-router-dom';
import {
  ArrowRight,
  Bell,
  Briefcase,
  Building,
  Calendar,
  CalendarCheck,
  CheckCircle2,
  Clock,
  Plane,
  Plus,
  Users,
  Zap,
} from 'lucide-react';
import heroLight from '../assets/hero-light.webp';
import heroDark from '../assets/hero-dark.webp';
import { Badge, EmptyState, LoadingState } from '../components/ui';
import { useAuth } from '../context/useAuth';
import { useTheme } from '../context/useTheme';
import { bookingService } from '../services/bookingService';
import { getUserDisplayName } from '../utils/userDisplay';
import {
  STATUS_BADGE_VARIANT,
  formatShortDate,
  getStatusLabel,
} from '../utils/bookingFormatters';
import './OverviewPage.css';

function formatHeroDate() {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'Asia/Kolkata',
  }).format(new Date());
}

function getKolkataTodayIso() {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
  }).format(new Date());
}

function calcNights(startStr, endStr) {
  if (!startStr || !endStr) return null;
  const start = new Date(`${startStr}T00:00:00Z`);
  const end = new Date(`${endStr}T00:00:00Z`);
  const diff = Math.round((end - start) / (1000 * 60 * 60 * 24));
  return diff > 0 ? diff : null;
}

function getRelativeBadge(dateStr, todayIso) {
  if (!dateStr) return null;
  const target = new Date(`${dateStr}T00:00:00Z`);
  const today = new Date(`${todayIso}T00:00:00Z`);
  const diffDays = Math.round((target - today) / (1000 * 60 * 60 * 24));
  if (diffDays === 0) return { label: 'Today', variant: 'warning' };
  if (diffDays === 1) return { label: 'Tomorrow', variant: 'teal' };
  if (diffDays > 1) return { label: `In ${diffDays} Days`, variant: 'neutral' };
  return null;
}

function extractNextCheckin(booking, todayIso) {
  const stops = Array.isArray(booking.stops) ? booking.stops : [];
  const upcomingStop = stops.find(
    (s) => s.check_in_date && s.check_in_date >= todayIso && (s.hotel_name || s.destination_name)
  );
  if (upcomingStop) {
    return {
      hotelName: upcomingStop.hotel_name || upcomingStop.destination_name,
      checkInDate: upcomingStop.check_in_date,
      nights: calcNights(upcomingStop.check_in_date, upcomingStop.check_out_date),
    };
  }
  return {
    hotelName: booking.hotel_name || booking.destination || 'Hotel Stay',
    checkInDate: booking.check_in_date,
    nights: calcNights(booking.check_in_date, booking.check_out_date),
  };
}

export function OverviewPage() {
  const { user, organization } = useAuth();
  const { theme } = useTheme();
  const navigate = useNavigate();
  const outletContext = useOutletContext() || {};
  const dueCount = outletContext.dueCount ?? 0;
  const dueGroups = useMemo(
    () => outletContext.dueGroups || [],
    [outletContext.dueGroups]
  );

  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;

    async function loadStats() {
      try {
        const data = await bookingService.getStats();
        if (active) {
          setStats(data);
          setError('');
        }
      } catch (err) {
        if (active) {
          setError(err?.message || 'Unable to load dashboard statistics.');
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadStats();
    return () => {
      active = false;
    };
  }, []);

  const todayIso = useMemo(() => getKolkataTodayIso(), []);
  const firstName = user?.first_name || getUserDisplayName(user).split(' ')[0];
  const isAdmin = user?.role === 'ADMIN';

  const upcomingCheckins = useMemo(() => {
    const list = stats?.upcoming_checkins || [];
    return list.slice(0, 3).map((bk) => {
      const info = extractNextCheckin(bk, todayIso);
      return {
        id: bk.id,
        ...info,
        badge: getRelativeBadge(info.checkInDate, todayIso),
      };
    });
  }, [stats, todayIso]);

  const todaysScheduleItems = useMemo(() => {
    const items = [];
    const todaysBookings = stats?.todays_bookings || [];
    todaysBookings.slice(0, 3).forEach((bk) => {
      items.push({
        id: `bk-${bk.id}`,
        bookingId: bk.id,
        time: bk.check_in_date === todayIso ? 'Check-in' : 'Trip Day',
        title: `${bk.hotel_name || bk.destination || bk.customer_name}`,
        subtitle: `Booking #${bk.booking_reference}`,
      });
    });

    dueGroups.slice(0, Math.max(0, 3 - items.length)).forEach((grp) => {
      items.push({
        id: `rem-${grp.group_key}`,
        bookingId: grp.booking_id,
        time: 'Reminder',
        title: `${grp.customer_name}`,
        subtitle: `Booking #${grp.booking_reference}`,
      });
    });

    return items;
  }, [stats, dueGroups, todayIso]);

  const recentBookings = useMemo(() => (stats?.recent_bookings || []).slice(0, 3), [stats]);

  const statCards = [
    {
      id: 'total',
      label: 'Total Bookings',
      value: stats?.total ?? 0,
      sub: organization?.name || 'All agency records',
      icon: Plane,
      tone: 'green',
      to: '/bookings',
    },
    {
      id: 'upcoming',
      label: 'Upcoming Trips',
      value: stats?.upcoming ?? 0,
      sub: `${stats?.today ?? 0} today · ${stats?.tomorrow ?? 0} tomorrow`,
      icon: Calendar,
      tone: 'gold',
      to: '/bookings?view=upcoming',
    },
    {
      id: 'active',
      label: 'Confirmed & Ongoing',
      value: (stats?.confirmed ?? 0) + (stats?.ongoing ?? 0),
      sub: `${stats?.pending ?? 0} pending confirmation`,
      icon: CheckCircle2,
      tone: 'green',
      to: '/bookings?status=CONFIRMED',
    },
    {
      id: 'reminders',
      label: 'Pending Reminders',
      value: dueCount,
      sub: dueCount > 0 ? 'Action required' : 'All caught up',
      icon: Bell,
      tone: 'gold',
      to: '/reminders',
      linkLabel: 'View All',
    },
  ];

  return (
    <div className="tc-overview-v2">
      {/* Hero Welcome Banner */}
      <section className="tc-hero" aria-label="Welcome banner">
        <img
          src={theme === 'dark' ? heroDark : heroLight}
          alt=""
          className="tc-hero__img"
          aria-hidden="true"
        />
        <div className="tc-hero__overlay" aria-hidden="true" />

        <div className="tc-hero__content">
          <div className="tc-hero__eyebrow">Welcome back,</div>
          <h1 className="tc-hero__title">{firstName}!</h1>
          <p className="tc-hero__subtitle">
            {organization?.name
              ? `${organization.name} operations are ready for today.`
              : 'Your travel agency is on the right track.'}
          </p>
          <div className="tc-hero__accent-bar" aria-hidden="true" />
        </div>

        <div className="tc-hero__date-pill">
          <Calendar size={14} />
          <span>{formatHeroDate()}</span>
        </div>
      </section>

      {/* 4 Stat Cards */}
      <section className="tc-kpi-grid" aria-label="Agency summary metrics">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.id} className="tc-kpi-card">
              <div className="tc-kpi-card__left">
                <span className={`tc-kpi-card__icon tc-kpi-card__icon--${card.tone}`} aria-hidden="true">
                  <Icon size={20} strokeWidth={1.85} />
                </span>
                <div>
                  <div className="tc-kpi-card__label">{card.label}</div>
                  <div className="tc-kpi-card__value">{loading ? '—' : card.value}</div>
                  <div className="tc-kpi-card__sub">{card.sub}</div>
                </div>
              </div>

              {card.linkLabel && (
                <Link to={card.to} className="tc-kpi-card__link">
                  <span>{card.linkLabel}</span>
                  <ArrowRight size={13} />
                </Link>
              )}
            </div>
          );
        })}
      </section>

      {error ? (
        <div className="tc-ops-card">
          <EmptyState
            icon={Briefcase}
            title="Could not load dashboard activity"
            description={error}
          />
        </div>
      ) : loading ? (
        <div className="tc-ops-card">
          <LoadingState rows={4} label="Loading operational overview..." />
        </div>
      ) : (
        <section className="tc-ops-grid" aria-label="Operational panels">
          {/* 1. Upcoming Check-ins */}
          <div className="tc-ops-card">
            <div className="tc-ops-card__head">
              <h2 className="tc-ops-card__title">
                <CalendarCheck size={16} className="tc-ops-card__title-icon" />
                <span>Upcoming Check-ins</span>
              </h2>
              <Link to="/bookings?view=upcoming" className="tc-ops-card__more">
                <span>View All</span>
                <ArrowRight size={13} />
              </Link>
            </div>

            {upcomingCheckins.length === 0 ? (
              <EmptyState
                icon={Building}
                title="No upcoming check-ins"
                description="Future hotel check-ins will appear here."
              />
            ) : (
              <div className="tc-ops-list">
                {upcomingCheckins.map((item) => (
                  <Link key={item.id} to={`/bookings/${item.id}`} className="tc-ops-item">
                    <div className="tc-ops-item__left">
                      <span className="tc-ops-thumb" aria-hidden="true">
                        <Building size={17} />
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="tc-ops-item__title">{item.hotelName}</div>
                        <div className="tc-ops-item__meta">
                          {formatShortDate(item.checkInDate)}
                          {item.nights ? ` · ${item.nights} ${item.nights === 1 ? 'Night' : 'Nights'}` : ''}
                        </div>
                      </div>
                    </div>
                    {item.badge && (
                      <Badge variant={item.badge.variant}>{item.badge.label}</Badge>
                    )}
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* 2. Today's Schedule */}
          <div className="tc-ops-card">
            <div className="tc-ops-card__head">
              <h2 className="tc-ops-card__title">
                <Clock size={16} className="tc-ops-card__title-icon" />
                <span>Today&apos;s Schedule</span>
              </h2>
              <Link to="/calendar" className="tc-ops-card__more">
                <span>View Calendar</span>
                <ArrowRight size={13} />
              </Link>
            </div>

            {todaysScheduleItems.length === 0 ? (
              <EmptyState
                icon={Clock}
                title="Clear schedule today"
                description="Bookings or due reminders for today will appear here."
              />
            ) : (
              <div className="tc-timeline-v2">
                {todaysScheduleItems.map((item) => (
                  <Link
                    key={item.id}
                    to={`/bookings/${item.bookingId}`}
                    className="tc-timeline-v2__item"
                  >
                    <span className="tc-timeline-v2__dot" aria-hidden="true" />
                    <span className="tc-timeline-v2__time">{item.time}</span>
                    <div style={{ minWidth: 0 }}>
                      <div className="tc-timeline-v2__title">{item.title}</div>
                      <div className="tc-timeline-v2__sub">{item.subtitle}</div>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* 3. Recent Bookings */}
          <div className="tc-ops-card">
            <div className="tc-ops-card__head">
              <h2 className="tc-ops-card__title">
                <Briefcase size={16} className="tc-ops-card__title-icon" />
                <span>Recent Bookings</span>
              </h2>
              <Link to="/bookings" className="tc-ops-card__more">
                <span>View All</span>
                <ArrowRight size={13} />
              </Link>
            </div>

            {recentBookings.length === 0 ? (
              <EmptyState
                icon={Briefcase}
                title="No bookings yet"
                description="Create your first booking to see recent activity."
              />
            ) : (
              <div className="tc-ops-list">
                {recentBookings.map((bk) => (
                  <Link key={bk.id} to={`/bookings/${bk.id}`} className="tc-ops-item">
                    <div className="tc-ops-item__left">
                      <span className="tc-ops-thumb tc-ops-thumb--circle" aria-hidden="true">
                        <Plane size={16} />
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="tc-ops-item__title">{bk.customer_name}</div>
                        <div className="tc-ops-item__meta">
                          {formatShortDate(bk.trip_start_date || bk.check_in_date)} ·{' '}
                          {bk.destination || bk.hotel_name || bk.booking_reference}
                        </div>
                      </div>
                    </div>
                    <Badge variant={STATUS_BADGE_VARIANT[bk.status] || 'neutral'}>
                      {getStatusLabel(bk.status)}
                    </Badge>
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* 4. Quick Actions */}
          <aside className="tc-quick-card" aria-label="Quick actions">
            <h2 className="tc-quick-card__title">
              <Zap size={16} className="tc-quick-card__title-icon" />
              <span>Quick Actions</span>
            </h2>

            <div className="tc-quick-list">
              <button
                type="button"
                className="tc-quick-btn"
                onClick={() => navigate('/bookings/new')}
              >
                <Plus size={16} />
                <span>New Booking</span>
              </button>
              <button
                type="button"
                className="tc-quick-btn"
                onClick={() => navigate('/calendar')}
              >
                <Calendar size={16} />
                <span>Open Calendar</span>
              </button>
              <button
                type="button"
                className="tc-quick-btn"
                onClick={() => navigate('/reminders')}
              >
                <Bell size={16} />
                <span>View Reminders</span>
              </button>
              {isAdmin && (
                <button
                  type="button"
                  className="tc-quick-btn"
                  onClick={() => navigate('/employees')}
                >
                  <Users size={16} />
                  <span>Manage Employees</span>
                </button>
              )}
            </div>
          </aside>
        </section>
      )}
    </div>
  );
}
