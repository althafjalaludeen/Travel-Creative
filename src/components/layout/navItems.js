import {
  Home,
  Briefcase,
  Calendar,
  Bell,
  MapPin,
  Users,
  Building2,
  Settings,
} from 'lucide-react';

export const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: Home, end: true, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/bookings', label: 'Bookings', icon: Briefcase, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/calendar', label: 'Calendar', icon: Calendar, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/reminders', label: 'Reminders', icon: Bell, roles: ['ADMIN', 'EMPLOYEE'], showDueBadge: true },
  { to: '/directory', label: 'Directory', icon: MapPin, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/employees', label: 'Employees', icon: Users, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/organization', label: 'Organization', icon: Building2, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/settings', label: 'Settings', icon: Settings, roles: ['ADMIN', 'EMPLOYEE'] },
];
