import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sun,
  User,
} from 'lucide-react';
import { useTheme } from '../../context/useTheme';
import { useAuth } from '../../context/useAuth';
import { getRoleLabel, getUserDisplayName, getUserInitials } from '../../utils/userDisplay';
import { Badge, Button, Dropdown } from '../ui';
import './Header.css';

export function Header({
  onOpenMobileMenu,
  dueCount = 0,
  dueGroups = [],
  onOpenReminderCards,
}) {
  const { theme, toggleTheme } = useTheme();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const searchInputRef = useRef(null);
  const [searchValue, setSearchValue] = useState('');

  const displayName = getUserDisplayName(user);
  const initials = getUserInitials(user);
  const roleLabel = getRoleLabel(user?.role);

  const isMac =
    typeof navigator !== 'undefined' && /Mac|iPod|iPhone|iPad/i.test(navigator.platform || '');
  const shortcutLabel = isMac ? '⌘K' : 'Ctrl+K';

  useEffect(() => {
    function handleKeyDown(e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  function handleSearchSubmit(e) {
    e.preventDefault();
    const q = searchValue.trim();
    navigate(q ? `/bookings?search=${encodeURIComponent(q)}` : '/bookings');
  }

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

        <form className="tc-global-search" onSubmit={handleSearchSubmit} role="search">
          <span className="tc-global-search__icon" aria-hidden="true">
            <Search size={15} />
          </span>
          <input
            ref={searchInputRef}
            type="search"
            className="tc-global-search__input"
            placeholder="Search bookings, destinations..."
            aria-label="Search bookings and destinations"
            value={searchValue}
            onChange={(e) => setSearchValue(e.target.value)}
          />
          <span className="tc-global-search__kbd" aria-hidden="true">
            {shortcutLabel}
          </span>
        </form>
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
              {dueCount > 0 && (
                <span className="tc-notif-count-badge" aria-hidden="true">
                  {dueCount > 99 ? '99+' : dueCount}
                </span>
              )}
            </Button>
          )}
        >
          {({ close }) => (
            <div>
              <div className="tc-dropdown__header">
                <strong style={{ fontSize: 'var(--text-xs)' }}>
                  Due Reminders ({dueCount})
                </strong>
              </div>
              <div className="tc-notif-list">
                {dueGroups.length === 0 ? (
                  <div className="tc-notif-item">
                    <div className="tc-notif-item__detail">No due reminders right now.</div>
                  </div>
                ) : (
                  dueGroups.slice(0, 4).map((grp) => (
                    <button
                      key={grp.group_key}
                      type="button"
                      className="tc-notif-item"
                      style={{ width: '100%', textAlign: 'left' }}
                      onClick={() => {
                        close();
                        navigate(`/bookings/${grp.booking_id}`);
                      }}
                    >
                      <div className="tc-notif-item__title">
                        {grp.booking_reference} · {grp.customer_name}
                      </div>
                      <div className="tc-notif-item__detail">
                        {grp.event_count} {grp.event_count === 1 ? 'event' : 'events'} on {grp.date}
                      </div>
                    </button>
                  ))
                )}
              </div>
              <div className="tc-dropdown__divider" />
              {dueCount > 0 && onOpenReminderCards && (
                <button
                  type="button"
                  className="tc-dropdown__item"
                  onClick={() => {
                    close();
                    onOpenReminderCards();
                  }}
                >
                  <span>Open Reminder Cards</span>
                </button>
              )}
              <button
                type="button"
                className="tc-dropdown__item"
                onClick={() => {
                  close();
                  navigate('/reminders');
                }}
              >
                <span>Open Notification Center</span>
              </button>
            </div>
          )}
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
              <span className="tc-avatar" style={{ width: 30, height: 30 }}>
                {initials}
              </span>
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
