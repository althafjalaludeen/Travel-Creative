import {
  LayoutDashboard,
  Briefcase,
  Calendar,
  BellRing,
  Users,
  Building2,
  Settings,
} from 'lucide-react';

export const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/bookings', label: 'Bookings', icon: Briefcase, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/calendar', label: 'Calendar', icon: Calendar, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/reminders', label: 'Reminders', icon: BellRing, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/employees', label: 'Employees', icon: Users, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/organization', label: 'Organization', icon: Building2, roles: ['ADMIN', 'EMPLOYEE'] },
  { to: '/settings', label: 'Settings', icon: Settings, roles: ['ADMIN', 'EMPLOYEE'] },
];
