import { NavLink } from 'react-router-dom';
import {
  Compass,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/useAuth';
import { getRoleLabel, getUserDisplayName, getUserInitials } from '../../utils/userDisplay';
import { NAV_ITEMS } from './navItems';
import './Sidebar.css';

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}) {
  const { user, organization } = useAuth();
  const displayName = getUserDisplayName(user);
  const initials = getUserInitials(user);
  const roleLabel = getRoleLabel(user?.role);

  const visibleNavItems = NAV_ITEMS.filter(
    (item) => !item.roles || !user?.role || item.roles.includes(user.role)
  );
  const sidebarClasses = [
    'tc-sidebar',
    collapsed ? 'tc-sidebar--collapsed' : '',
    mobileOpen ? 'tc-sidebar--mobile-open' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <>
      {mobileOpen && (
        <div
          className="tc-sidebar-backdrop"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside className={sidebarClasses} aria-label="Main navigation">
        <div className="tc-sidebar__top">
          <div className="tc-brand">
            <span className="tc-brand__logo" aria-hidden="true">
              <Compass size={17} strokeWidth={2} />
            </span>
            {!collapsed && <span className="tc-brand__name">TravelCreative</span>}
          </div>

          {!collapsed && (
            <button
              type="button"
              className="tc-sidebar__collapse-btn"
              onClick={onToggleCollapse}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
            >
              <PanelLeftClose size={16} />
            </button>
          )}

          <button
            type="button"
            className="tc-sidebar__collapse-btn tc-sidebar__mobile-close"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="tc-sidebar__nav">
          {!collapsed && (
            <div className="tc-nav-section-label">
              {organization?.name || 'Workspace'}
            </div>
          )}

          {collapsed && (
            <button
              type="button"
              className="tc-nav-item"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              title="Expand sidebar"
            >
              <PanelLeftOpen size={18} strokeWidth={1.75} className="tc-nav-item__icon" />
            </button>
          )}

          {visibleNavItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={onCloseMobile}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                ['tc-nav-item', isActive ? 'tc-nav-item--active' : '']
                  .filter(Boolean)
                  .join(' ')
              }
            >
              <Icon size={18} strokeWidth={1.75} className="tc-nav-item__icon" />
              {!collapsed && <span>{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="tc-sidebar__footer">
          <div className="tc-sidebar-profile" title={collapsed ? displayName : undefined}>
            <span className="tc-avatar" aria-hidden="true">
              {initials}
            </span>
            {!collapsed && (
              <div className="tc-sidebar-profile__meta">
                <span className="tc-sidebar-profile__name">{displayName}</span>
                <span className="tc-sidebar-profile__role">{roleLabel}</span>
              </div>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
