import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Briefcase,
  ChevronLeft,
  ChevronRight,
  Eye,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  X,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  Input,
  LoadingState,
  PageHeader,
  Table,
} from '../components/ui';
import { bookingService } from '../services/bookingService';
import {
  BOOKING_CATEGORIES,
  BOOKING_DATE_VIEWS,
  BOOKING_STATUSES,
  STATUS_BADGE_VARIANT,
  formatCurrency,
  formatDateRange,
  getCategoryLabel,
  getStatusLabel,
} from '../utils/bookingFormatters';
import './BookingsPage.css';

const PAGE_SIZE = 10;

export function BookingsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [view, setView] = useState(searchParams.get('view') || 'all');
  const [search, setSearch] = useState(searchParams.get('search') || '');
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || '');
  const [categoryFilter, setCategoryFilter] = useState(searchParams.get('category') || '');
  const [dateFrom, setDateFrom] = useState(searchParams.get('date_from') || '');
  const [dateTo, setDateTo] = useState(searchParams.get('date_to') || '');
  const [page, setPage] = useState(Number(searchParams.get('page')) || 1);

  const [bookings, setBookings] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadBookings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await bookingService.list({
        view,
        search,
        status: statusFilter,
        category: categoryFilter,
        date_from: dateFrom,
        date_to: dateTo,
        page,
        page_size: PAGE_SIZE,
      });
      setBookings(data.results || []);
      setTotalCount(data.count || 0);
    } catch (err) {
      setError(err?.message || 'Unable to load bookings.');
    } finally {
      setLoading(false);
    }
  }, [view, search, statusFilter, categoryFilter, dateFrom, dateTo, page]);

  useEffect(() => {
    const nextParams = {};
    if (view && view !== 'all') nextParams.view = view;
    if (search.trim()) nextParams.search = search.trim();
    if (statusFilter) nextParams.status = statusFilter;
    if (categoryFilter) nextParams.category = categoryFilter;
    if (dateFrom) nextParams.date_from = dateFrom;
    if (dateTo) nextParams.date_to = dateTo;
    if (page > 1) nextParams.page = String(page);
    setSearchParams(nextParams, { replace: true });
  }, [view, search, statusFilter, categoryFilter, dateFrom, dateTo, page, setSearchParams]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadBookings();
    }, 180);
    return () => clearTimeout(timer);
  }, [loadBookings]);

  function resetFilters() {
    setView('all');
    setSearch('');
    setStatusFilter('');
    setCategoryFilter('');
    setDateFrom('');
    setDateTo('');
    setPage(1);
  }

  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));

  const columns = [
    {
      key: 'booking_reference',
      header: 'Reference',
      render: (row) => (
        <Link to={`/bookings/${row.id}`} className="tc-bookings-ref">
          {row.booking_reference}
        </Link>
      ),
    },
    {
      key: 'customer_name',
      header: 'Customer',
      render: (row) => (
        <div>
          <div className="tc-bookings-primary">{row.customer_name}</div>
          <div className="tc-bookings-secondary">{row.customer_phone}</div>
        </div>
      ),
    },
    {
      key: 'destination',
      header: 'Destination / Hotel',
      render: (row) => (
        <div>
          <div className="tc-bookings-primary">
            {row.destination || row.hotel_location || row.hotel_name || '—'}
          </div>
          {row.hotel_name && (
            <div className="tc-bookings-secondary">{row.hotel_name}</div>
          )}
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      render: (row) => (
        <Badge variant="neutral">{getCategoryLabel(row.category)}</Badge>
      ),
    },
    {
      key: 'dates',
      header: 'Travel / Stay Dates',
      render: (row) => {
        const start = row.trip_start_date || row.check_in_date;
        const end = row.trip_end_date || row.check_out_date;
        return <span>{formatDateRange(start, end)}</span>;
      },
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
      render: (row) => <strong>{formatCurrency(row.total_amount)}</strong>,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => (
        <div className="tc-bookings-actions">
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => navigate(`/bookings/${row.id}`)}
            aria-label={`View ${row.booking_reference}`}
            title="View details"
          >
            <Eye size={15} />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => navigate(`/bookings/${row.id}/edit`)}
            aria-label={`Edit ${row.booking_reference}`}
            title="Edit booking"
          >
            <Pencil size={15} />
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="tc-bookings">
      <PageHeader
        title="Bookings"
        subtitle="Manage customer reservations, hotel stays, and trip itineraries."
        actions={
          <Button
            variant="primary"
            onClick={() => navigate('/bookings/new')}
          >
            <Plus size={16} />
            <span>Create Booking</span>
          </Button>
        }
      />

      <div className="tc-view-tabs" role="tablist" aria-label="Booking date views">
        {BOOKING_DATE_VIEWS.map((tab) => (
          <button
            key={tab.value}
            type="button"
            role="tab"
            aria-selected={view === tab.value}
            className={`tc-view-tab ${view === tab.value ? 'tc-view-tab--active' : ''}`}
            onClick={() => {
              setView(tab.value);
              setPage(1);
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <Card>
        <CardBody>
          <div className="tc-filter-bar">
            <Input
              id="bookings-search"
              label="Search"
              icon={Search}
              placeholder="Reference, customer, phone, hotel, destination..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              trailing={
                search ? (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => {
                      setSearch('');
                      setPage(1);
                    }}
                    aria-label="Clear search"
                  >
                    <X size={14} />
                  </Button>
                ) : null
              }
            />

            <div className="tc-select-field">
              <label className="tc-select-field__label" htmlFor="filter-status">
                Status
              </label>
              <select
                id="filter-status"
                className="tc-select"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All statuses</option>
                {BOOKING_STATUSES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="tc-select-field">
              <label className="tc-select-field__label" htmlFor="filter-category">
                Category
              </label>
              <select
                id="filter-category"
                className="tc-select"
                value={categoryFilter}
                onChange={(e) => {
                  setCategoryFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All categories</option>
                {BOOKING_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            <Input
              id="filter-date-from"
              label="From Date"
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
            />

            <Input
              id="filter-date-to"
              label="To Date"
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setPage(1);
              }}
            />

            <Button
              variant="secondary"
              onClick={resetFilters}
              title="Reset filters"
            >
              <RotateCcw size={14} />
              <span>Reset</span>
            </Button>
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardBody compact>
          {loading ? (
            <div style={{ padding: 'var(--space-4)' }}>
              <LoadingState rows={5} label="Loading bookings..." />
            </div>
          ) : error ? (
            <EmptyState
              icon={Briefcase}
              title="Could not load bookings"
              description={error}
              action={
                <Button variant="secondary" size="sm" onClick={loadBookings}>
                  Try again
                </Button>
              }
            />
          ) : (
            <Table
              columns={columns}
              data={bookings}
              emptyState={
                <EmptyState
                  icon={Briefcase}
                  title="No bookings found"
                  description="No bookings match your current filters. Create a new booking or reset filters."
                  action={
                    <div style={{ display: 'flex', gap: '8px', justifyContent: 'center' }}>
                      <Button variant="secondary" size="sm" onClick={resetFilters}>
                        Reset filters
                      </Button>
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => navigate('/bookings/new')}
                      >
                        <Plus size={14} />
                        <span>Create Booking</span>
                      </Button>
                    </div>
                  }
                />
              }
            />
          )}
        </CardBody>

        {!loading && !error && totalCount > 0 && (
          <div className="tc-pagination">
            <span className="tc-pagination__info">
              Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, totalCount)} of{' '}
              {totalCount} bookings
            </span>
            <div className="tc-pagination__controls">
              <Button
                variant="secondary"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                <ChevronLeft size={14} />
                <span>Previous</span>
              </Button>
              <span className="tc-pagination__info">
                Page {page} of {totalPages}
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                <span>Next</span>
                <ChevronRight size={14} />
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
