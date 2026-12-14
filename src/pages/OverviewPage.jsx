import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Ban,
  Briefcase,
  CalendarCheck,
  CheckCircle2,
  Clock,
  PlaneTakeoff,
  Plus,
  Search,
  X,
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
  Table,
} from '../components/ui';
import { useAuth } from '../context/useAuth';
import { bookingService } from '../services/bookingService';
import { getUserDisplayName } from '../utils/userDisplay';
import {
  STATUS_BADGE_VARIANT,
  formatCurrency,
  formatDateRange,
  formatShortDate,
  getCategoryLabel,
  getStatusLabel,
} from '../utils/bookingFormatters';
import './OverviewPage.css';

function getGreeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function formatCurrentDate() {
  return new Intl.DateTimeFormat('en-IN', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'Asia/Kolkata',
  }).format(new Date());
}

function filterBookingsByQuery(list = [], query = '') {
  if (!query) return list;
  return list.filter(
    (b) =>
      (b.booking_reference || '').toLowerCase().includes(query) ||
      (b.customer_name || '').toLowerCase().includes(query) ||
      (b.destination || '').toLowerCase().includes(query) ||
      (b.hotel_name || '').toLowerCase().includes(query)
  );
}

export function OverviewPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [searchQuery, setSearchQuery] = useState('');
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
          setError(err?.message || 'Unable to load booking overview.');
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

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const todaysBookings = useMemo(
    () => filterBookingsByQuery(stats?.todays_bookings, normalizedQuery),
    [stats, normalizedQuery]
  );

  const upcomingCheckins = useMemo(
    () => filterBookingsByQuery(stats?.upcoming_checkins, normalizedQuery),
    [stats, normalizedQuery]
  );

  const recentBookings = useMemo(
    () => filterBookingsByQuery(stats?.recent_bookings, normalizedQuery),
    [stats, normalizedQuery]
  );

  const summaryCards = [
    {
      id: 'total',
      label: 'Total Bookings',
      value: stats?.total ?? 0,
      trend: 'All agency records',
      accent: 'primary',
      icon: Briefcase,
      to: '/bookings',
    },
    {
      id: 'pending',
      label: 'Pending',
      value: stats?.pending ?? 0,
      trend: 'Awaiting confirmation',
      accent: 'warning',
      icon: Clock,
      to: '/bookings?status=PENDING',
    },
    {
      id: 'confirmed',
      label: 'Confirmed',
      value: stats?.confirmed ?? 0,
      trend: 'Ready for travel',
      accent: 'teal',
      icon: CalendarCheck,
      to: '/bookings?status=CONFIRMED',
    },
    {
      id: 'ongoing',
      label: 'Ongoing',
      value: stats?.ongoing ?? 0,
      trend: 'Active today',
      accent: 'primary',
      icon: PlaneTakeoff,
      to: '/bookings?view=ongoing',
    },
    {
      id: 'completed',
      label: 'Completed',
      value: stats?.completed ?? 0,
      trend: 'Finished trips',
      accent: 'teal',
      icon: CheckCircle2,
      to: '/bookings?view=completed',
    },
    {
      id: 'cancelled',
      label: 'Cancelled',
      value: stats?.cancelled ?? 0,
      trend: 'Historical archive',
      accent: 'neutral',
      icon: Ban,
      to: '/bookings?view=cancelled',
    },
  ];

  const bookingColumns = [
    {
      key: 'booking_reference',
      header: 'Booking',
      render: (row) => (
        <Link to={`/bookings/${row.id}`} className="tc-booking-id" style={{ color: 'var(--accent-primary)', fontWeight: 600 }}>
          {row.booking_reference}
        </Link>
      ),
    },
    {
      key: 'customer_name',
      header: 'Customer',
      render: (row) => (
        <div>
          <div className="tc-booking-client">{row.customer_name}</div>
          <div className="tc-booking-sub">{getCategoryLabel(row.category)}</div>
        </div>
      ),
    },
    {
      key: 'destination',
      header: 'Destination / Hotel',
      render: (row) => row.destination || row.hotel_name || '—',
    },
    {
      key: 'dates',
      header: 'Dates',
      render: (row) =>
        formatDateRange(
          row.trip_start_date || row.check_in_date,
          row.trip_end_date || row.check_out_date
        ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <Badge variant={STATUS_BADGE_VARIANT[row.status] || 'neutral'} dot>
          {getStatusLabel(row.status)}
        </Badge>
      ),
    },
    {
      key: 'total_amount',
      header: 'Total',
      align: 'right',
      render: (row) => formatCurrency(row.total_amount),
    },
  ];

  const firstName = user?.first_name || getUserDisplayName(user).split(' ')[0];

  return (
    <div className="tc-overview">
      <div className="tc-overview__top">
        <PageHeader
          title={`${getGreeting()}, ${firstName}`}
          subtitle={formatCurrentDate()}
        />

        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
          <div className="tc-overview__search">
            <Input
              id="dashboard-search"
              icon={Search}
              placeholder="Filter overview bookings..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search dashboard"
              trailing={
                searchQuery ? (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => setSearchQuery('')}
                    aria-label="Clear search"
                  >
                    <X size={14} />
                  </Button>
                ) : null
              }
            />
          </div>
          <Button variant="primary" onClick={() => navigate('/bookings/new')}>
            <Plus size={16} />
            <span>Create Booking</span>
          </Button>
        </div>
      </div>

      {/* Summary Cards */}
      <section className="tc-summary-grid" aria-label="Booking statistics">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <Link key={card.id} to={card.to}>
              <Card interactive className="tc-summary-card">
                <div className="tc-summary-card__head">
                  <span className="tc-summary-card__label">{card.label}</span>
                  <span
                    className={`tc-summary-card__icon tc-summary-card__icon--${card.accent}`}
                    aria-hidden="true"
                  >
                    <Icon size={16} strokeWidth={1.85} />
                  </span>
                </div>
                <div className="tc-summary-card__value">
                  {loading ? '—' : card.value}
                </div>
                <div className="tc-summary-card__trend">{card.trend}</div>
              </Card>
            </Link>
          );
        })}
      </section>

      {error ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={Briefcase}
              title="Unable to load booking activity"
              description={error}
            />
          </CardBody>
        </Card>
      ) : loading ? (
        <Card>
          <CardBody>
            <LoadingState rows={4} label="Loading booking overview..." />
          </CardBody>
        </Card>
      ) : (
        <>
          {/* Today's Schedule & Upcoming Check-ins */}
          <div className="tc-overview__split">
            <Card>
              <CardHeader
                title="Today's Schedule"
                subtitle="Bookings with trip start, check-in, or check-out today"
                action={
                  <Badge variant="neutral">{stats?.today ?? 0} today</Badge>
                }
              />
              <CardBody>
                {todaysBookings.length === 0 ? (
                  <EmptyState
                    icon={CalendarCheck}
                    title="No events scheduled for today"
                    description="Bookings with today's trip start, check-in, or check-out will appear here."
                  />
                ) : (
                  <div className="tc-list">
                    {todaysBookings.map((item) => (
                      <Link
                        key={item.id}
                        to={`/bookings/${item.id}`}
                        className="tc-list-row"
                      >
                        <div className="tc-list-row__main">
                          <span className="tc-list-row__title">
                            {item.customer_name} · {item.booking_reference}
                          </span>
                          <span className="tc-list-row__meta">
                            {item.destination || item.hotel_name || getCategoryLabel(item.category)}
                          </span>
                        </div>
                        <div className="tc-list-row__side">
                          <Badge variant={STATUS_BADGE_VARIANT[item.status] || 'neutral'}>
                            {getStatusLabel(item.status)}
                          </Badge>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </CardBody>
            </Card>

            <Card>
              <CardHeader
                title="Upcoming Check-ins"
                subtitle="Next hotel arrivals across the agency"
                action={
                  <Badge variant="teal">{upcomingCheckins.length} upcoming</Badge>
                }
              />
              <CardBody>
                {upcomingCheckins.length === 0 ? (
                  <EmptyState
                    icon={PlaneTakeoff}
                    title="No upcoming hotel check-ins"
                    description="Hotel and combined bookings with future check-in dates will appear here."
                  />
                ) : (
                  <div className="tc-list">
                    {upcomingCheckins.map((item) => (
                      <Link
                        key={item.id}
                        to={`/bookings/${item.id}`}
                        className="tc-list-row"
                      >
                        <div className="tc-list-row__main">
                          <span className="tc-list-row__title">{item.customer_name}</span>
                          <span className="tc-list-row__meta">
                            {item.hotel_name || 'Hotel'} · {item.hotel_location || item.destination || '—'}
                          </span>
                        </div>
                        <div className="tc-list-row__side">
                          <span className="tc-list-row__time">
                            {formatShortDate(item.check_in_date)}
                          </span>
                          <Badge variant={STATUS_BADGE_VARIANT[item.status] || 'neutral'}>
                            {getStatusLabel(item.status)}
                          </Badge>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </CardBody>
            </Card>
          </div>

          {/* Recent Bookings */}
          <Card>
            <CardHeader
              title="Recent Bookings"
              subtitle="Latest bookings recorded in your organization"
              action={
                <Button variant="ghost" size="sm" onClick={() => navigate('/bookings')}>
                  View all
                </Button>
              }
            />
            <CardBody compact>
              <Table
                columns={bookingColumns}
                data={recentBookings}
                emptyState={
                  <EmptyState
                    icon={Briefcase}
                    title="No bookings yet"
                    description="Create your first customer booking to see live operational data here."
                    action={
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => navigate('/bookings/new')}
                      >
                        <Plus size={14} />
                        <span>Create Booking</span>
                      </Button>
                    }
                  />
                }
              />
            </CardBody>
          </Card>
        </>
      )}
    </div>
  );
}
