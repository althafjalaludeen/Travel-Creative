import { NavLink } from 'react-router-dom';
import {
  PanelLeftClose,
  PanelLeftOpen,
  Plane,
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
  dueCount = 0,
}) {
  const { user } = useAuth();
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
          <div className="tc-brand-v2">
            <span className="tc-brand-v2__icon" aria-hidden="true">
              <Plane size={22} strokeWidth={1.9} />
            </span>
            {!collapsed && (
              <>
                <span className="tc-brand-v2__name">TravelCreative</span>
                <span className="tc-brand-v2__tagline">Plan · Book · Explore</span>
              </>
            )}
          </div>

          {!collapsed && (
            <button
              type="button"
              className="tc-sidebar__collapse-btn"
              onClick={onToggleCollapse}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
            >
              <PanelLeftClose size={15} />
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

          {visibleNavItems.map(({ to, label, icon: Icon, end, showDueBadge }) => (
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
              <span className="tc-nav-item__left">
                <Icon size={18} strokeWidth={1.75} className="tc-nav-item__icon" />
                {!collapsed && <span>{label}</span>}
              </span>
              {!collapsed && showDueBadge && dueCount > 0 && (
                <span className="tc-nav-badge" aria-label={`${dueCount} due reminders`}>
                  {dueCount > 99 ? '99+' : dueCount}
                </span>
              )}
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
