/**
 * Clearly separated Phase 1 sample data for visual development.
 * Replace with API integration in future phases.
 */

export const CURRENT_USER = {
  name: 'Elena Rostova',
  role: 'Senior Travel Advisor',
  initials: 'ER',
  email: 'elena@travelcreative.co',
  branch: 'San Francisco HQ',
};

export const SAMPLE_NOTIFICATIONS = [
  {
    id: 'notif-1',
    title: 'Amalfi Coast Villa confirmed',
    detail: 'Booking #TC-4821 confirmed by partner hotel.',
    time: '14m ago',
    unread: true,
  },
  {
    id: 'notif-2',
    title: 'Passport verification due',
    detail: 'Client Marcus Vance departure in 5 days.',
    time: '1h ago',
    unread: true,
  },
  {
    id: 'notif-3',
    title: 'Flight schedule updated',
    detail: 'LH 455 departed on time; transfer notified.',
    time: '3h ago',
    unread: false,
  },
];

export const DASHBOARD_SUMMARY_CARDS = [
  {
    id: 'todays-bookings',
    label: "Today's Bookings",
    value: 14,
    trend: '+3 vs yesterday',
    accent: 'primary',
  },
  {
    id: 'tomorrows-bookings',
    label: "Tomorrow's Bookings",
    value: 9,
    trend: '6 flights, 3 stays',
    accent: 'teal',
  },
  {
    id: 'upcoming-trips',
    label: 'Upcoming Trips',
    value: 38,
    trend: 'Next 14 days',
    accent: 'neutral',
  },
  {
    id: 'pending-confirmations',
    label: 'Pending Confirmations',
    value: 5,
    trend: '2 require follow-up',
    accent: 'warning',
  },
];

export const TODAYS_SCHEDULE = [
  {
    id: 'sch-1',
    time: '09:30 AM',
    title: 'Consultation: Kyoto Autumn Itinerary',
    client: 'Claire & Daniel Park',
    type: 'Consultation',
    advisor: 'Elena Rostova',
    status: 'Completed',
  },
  {
    id: 'sch-2',
    time: '11:15 AM',
    title: 'Hotel & Transfer Confirmation — Zurich',
    client: 'Apex Ventures Group',
    type: 'Operations',
    advisor: 'Liam Chen',
    status: 'In Progress',
  },
  {
    id: 'sch-3',
    time: '02:00 PM',
    title: 'Pre-Departure Briefing: Patagonia Trek',
    client: 'Hannah Alvarez',
    type: 'Briefing',
    advisor: 'Elena Rostova',
    status: 'Upcoming',
  },
  {
    id: 'sch-4',
    time: '04:30 PM',
    title: 'Supplier Rate Review: Mediterranean Cruises',
    client: 'Internal Partner Call',
    type: 'Partner',
    advisor: 'Maya Patel',
    status: 'Upcoming',
  },
];

export const UPCOMING_CHECKINS = [
  {
    id: 'chk-1',
    guest: 'Sophia Lindqvist',
    destination: 'Hotel Danieli, Venice',
    checkInDate: 'Today, 3:00 PM',
    nights: 4,
    status: 'Confirmed',
  },
  {
    id: 'chk-2',
    guest: 'Marcus Vance',
    destination: 'Park Hyatt, Tokyo',
    checkInDate: 'Tomorrow, 2:00 PM',
    nights: 6,
    status: 'Awaiting Transfer',
  },
  {
    id: 'chk-3',
    guest: 'Nadia & Omar Farooq',
    destination: 'Six Senses, Douro Valley',
    checkInDate: 'Dec 16, 3:00 PM',
    nights: 5,
    status: 'Confirmed',
  },
  {
    id: 'chk-4',
    guest: 'Julian Mercer',
    destination: 'Badrutt’s Palace, St. Moritz',
    checkInDate: 'Dec 17, 4:00 PM',
    nights: 7,
    status: 'Pending VIP Note',
  },
];

export const RECENT_BOOKINGS = [
  {
    id: 'TC-4821',
    client: 'Amelia Brooks',
    destination: 'Positano, Italy',
    dates: 'Jan 12 – Jan 19',
    packageType: 'Boutique Stay + Flights',
    advisor: 'Elena Rostova',
    amount: '$6,420',
    status: 'Confirmed',
  },
  {
    id: 'TC-4820',
    client: 'Kenji Takahashi',
    destination: 'Reykjavik, Iceland',
    dates: 'Jan 04 – Jan 10',
    packageType: 'Private Guided Tour',
    advisor: 'Liam Chen',
    amount: '$4,890',
    status: 'Pending',
  },
  {
    id: 'TC-4819',
    client: 'Northstar Design Co.',
    destination: 'Lisbon, Portugal',
    dates: 'Feb 02 – Feb 07',
    packageType: 'Corporate Retreat (12 pax)',
    advisor: 'Maya Patel',
    amount: '$18,300',
    status: 'Confirmed',
  },
  {
    id: 'TC-4818',
    client: 'Rachel & Theo Green',
    destination: 'Queenstown, New Zealand',
    dates: 'Jan 21 – Feb 01',
    packageType: 'Custom Multi-Stop',
    advisor: 'Elena Rostova',
    amount: '$9,750',
    status: 'Awaiting Payment',
  },
  {
    id: 'TC-4817',
    client: 'David Morales',
    destination: 'Oaxaca, Mexico',
    dates: 'Dec 27 – Jan 02',
    packageType: 'Culinary & Stay',
    advisor: 'Liam Chen',
    amount: '$3,180',
    status: 'Confirmed',
  },
];
