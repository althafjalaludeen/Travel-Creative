export const BOOKING_CATEGORIES = [
  { value: 'COMBINED', label: 'Combined Booking' },
  { value: 'HOTEL', label: 'Hotel Booking' },
  { value: 'TRIP', label: 'Trip / Tour' },
];

export const BOOKING_STATUSES = [
  { value: 'PENDING', label: 'Pending' },
  { value: 'CONFIRMED', label: 'Confirmed' },
  { value: 'ONGOING', label: 'Ongoing' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'CANCELLED', label: 'Cancelled' },
];

export const BOOKING_DATE_VIEWS = [
  { value: 'all', label: 'All Bookings' },
  { value: 'today', label: 'Today' },
  { value: 'tomorrow', label: 'Tomorrow' },
  { value: 'upcoming', label: 'Upcoming' },
  { value: 'ongoing', label: 'Ongoing' },
  { value: 'past', label: 'Past' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
];

export const STATUS_BADGE_VARIANT = {
  PENDING: 'warning',
  CONFIRMED: 'success',
  ONGOING: 'info',
  COMPLETED: 'teal',
  CANCELLED: 'danger',
};

export function getCategoryLabel(category) {
  const found = BOOKING_CATEGORIES.find((c) => c.value === category);
  return found ? found.label : category || '—';
}

export function getStatusLabel(status) {
  const found = BOOKING_STATUSES.find((s) => s.value === status);
  return found ? found.label : status || '—';
}

export function formatCurrency(amount) {
  const numeric = Number(amount || 0);
  if (Number.isNaN(numeric)) return '₹0.00';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(numeric);
}

export function formatShortDate(dateStr) {
  if (!dateStr) return '—';
  const [year, month, day] = dateStr.split('-').map(Number);
  if (!year || !month || !day) return dateStr;
  const dateObj = new Date(Date.UTC(year, month - 1, day));
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dateObj);
}

export function formatDateRange(startStr, endStr) {
  if (!startStr && !endStr) return '—';
  if (startStr && endStr) {
    return `${formatShortDate(startStr)} – ${formatShortDate(endStr)}`;
  }
  return formatShortDate(startStr || endStr);
}

export function formatDateTimeKolkata(isoStr) {
  if (!isoStr) return '—';
  const dateObj = new Date(isoStr);
  if (Number.isNaN(dateObj.getTime())) return isoStr;
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  }).format(dateObj);
}
