import { useNavigate } from 'react-router-dom';
import {
  Bell,
  ChevronDown,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sun,
  User,
} from 'lucide-react';
import { useTheme } from '../../context/useTheme';
import { useAuth } from '../../context/useAuth';
import { SAMPLE_NOTIFICATIONS } from '../../data/sampleData';
import { getRoleLabel, getUserDisplayName, getUserInitials } from '../../utils/userDisplay';
import { Badge, Button, Dropdown } from '../ui';
import './Header.css';

export function Header({ pageTitle, onOpenMobileMenu }) {
  const { theme, toggleTheme } = useTheme();
  const { user, organization, logout } = useAuth();
  const navigate = useNavigate();
  const unreadCount = SAMPLE_NOTIFICATIONS.filter((n) => n.unread).length;

  const displayName = getUserDisplayName(user);
  const initials = getUserInitials(user);
  const roleLabel = getRoleLabel(user?.role);

  return (
    <header className="tc-header">
      <div className="tc-header__left">
        <Button
          variant="ghost"
          size="icon-sm"
          className="tc-header__menu-btn"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
        >
          <Menu size={18} />
        </Button>

        <nav className="tc-breadcrumb" aria-label="Breadcrumb">
          <span className="tc-breadcrumb__root">
            {organization?.name || 'TravelCreative'}
          </span>
          <span className="tc-breadcrumb__sep" aria-hidden="true">
            /
          </span>
          <span className="tc-breadcrumb__current">{pageTitle}</span>
        </nav>
      </div>

      <div className="tc-header__actions">
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={toggleTheme}
          aria-label={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
          title={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
        >
          {theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}
        </Button>

        <Dropdown
          align="right"
          menuClassName="tc-notif-menu"
          trigger={({ toggle, open }) => (
            <Button
              variant="ghost"
              size="icon-sm"
              className="tc-notif-btn"
              onClick={toggle}
              aria-label="Notifications"
              aria-expanded={open}
            >
              <Bell size={17} />
              {unreadCount > 0 && <span className="tc-notif-dot" aria-hidden="true" />}
            </Button>
          )}
        >
          <div>
            <div className="tc-dropdown__header">
              <strong style={{ fontSize: 'var(--text-xs)' }}>
                Notifications ({unreadCount} new)
              </strong>
            </div>
            <div className="tc-notif-list">
              {SAMPLE_NOTIFICATIONS.map((item) => (
                <div key={item.id} className="tc-notif-item">
                  <div className="tc-notif-item__title">{item.title}</div>
                  <div className="tc-notif-item__detail">{item.detail}</div>
                  <div className="tc-notif-item__time">{item.time}</div>
                </div>
              ))}
            </div>
          </div>
        </Dropdown>

        <Dropdown
          align="right"
          trigger={({ toggle, open }) => (
            <button
              type="button"
              className="tc-user-trigger"
              onClick={toggle}
              aria-label="User menu"
              aria-expanded={open}
            >
              <span className="tc-avatar" style={{ width: 28, height: 28 }}>
                {initials}
              </span>
              <span className="tc-user-trigger__name">{displayName}</span>
              <ChevronDown size={14} style={{ color: 'var(--text-tertiary)' }} />
            </button>
          )}
        >
          {({ close }) => (
            <div>
              <div className="tc-dropdown__header">
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                  <span style={{ fontSize: 'var(--text-xs)', fontWeight: 600 }}>
                    {displayName}
                  </span>
                  <Badge variant={user?.role === 'ADMIN' ? 'info' : 'neutral'}>
                    {roleLabel}
                  </Badge>
                </div>
                <div style={{ fontSize: '11px', color: 'var(--text-secondary)', marginTop: '2px' }}>
                  {user?.email}
                </div>
              </div>
              <button
                type="button"
                className="tc-dropdown__item"
                role="menuitem"
                onClick={() => {
                  close();
                  navigate('/employees');
                }}
              >
                <User size={15} />
                <span>My Profile</span>
              </button>
              <button
                type="button"
                className="tc-dropdown__item"
                role="menuitem"
                onClick={() => {
                  close();
                  navigate('/settings');
                }}
              >
                <Settings size={15} />
                <span>Settings</span>
              </button>
              <div className="tc-dropdown__divider" />
              <button
                type="button"
                className="tc-dropdown__item tc-dropdown__item--danger"
                role="menuitem"
                onClick={() => {
                  close();
                  logout();
                  navigate('/login', { replace: true });
                }}
              >
                <LogOut size={15} />
                <span>Sign out</span>
              </button>
            </div>
          )}
        </Dropdown>
      </div>
    </header>
  );
}
