import { useEffect, useState } from 'react';
import { Bell, Moon, Save, Sun } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  Input,
  LoadingState,
  PageHeader,
} from '../components/ui';
import { useAuth } from '../context/useAuth';
import { useTheme } from '../context/useTheme';
import { reminderService } from '../services/reminderService';
import './PlaceholderPage.css';

export function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [orgSettings, setOrgSettings] = useState(null);
  const [userPrefs, setUserPrefs] = useState(null);
  const [loading, setLoading] = useState(true);
  const [savingOrg, setSavingOrg] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [pushSupported] = useState(
    typeof window !== 'undefined' && 'Notification' in window && 'serviceWorker' in navigator
  );
  const [pushPermission, setPushPermission] = useState(
    typeof window !== 'undefined' && 'Notification' in window ? Notification.permission : 'default'
  );

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [orgData, prefData] = await Promise.all([
          reminderService.getOrgSettings(),
          reminderService.getUserPrefs(),
        ]);
        if (!active) return;
        setOrgSettings({
          ...orgData,
          default_reminder_time: (orgData.default_reminder_time || '07:00:00').slice(0, 5),
        });
        setUserPrefs(prefData);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  async function saveOrgDefaults(e) {
    e.preventDefault();
    if (!orgSettings || !isAdmin) return;
    setSavingOrg(true);
    setStatusMessage('');
    try {
      const updated = await reminderService.updateOrgSettings({
        default_reminder_time: `${orgSettings.default_reminder_time}:00`,
        default_days_before: Number(orgSettings.default_days_before || 1),
        short_stay_max_hours: Number(orgSettings.short_stay_max_hours || 36),
        enable_short_stay_checkout_default: Boolean(
          orgSettings.enable_short_stay_checkout_default
        ),
        enable_in_app: Boolean(orgSettings.enable_in_app),
        enable_email: Boolean(orgSettings.enable_email),
        enable_push: Boolean(orgSettings.enable_push),
      });
      setOrgSettings({
        ...updated,
        default_reminder_time: (updated.default_reminder_time || '07:00:00').slice(0, 5),
      });
      setStatusMessage('Organization reminder defaults saved.');
    } finally {
      setSavingOrg(false);
    }
  }

  async function toggleUserPref(field, nextVal) {
    if (!userPrefs) return;
    setSavingPrefs(true);
    try {
      const updated = await reminderService.updateUserPrefs({ [field]: nextVal });
      setUserPrefs(updated);
    } finally {
      setSavingPrefs(false);
    }
  }

  async function requestPushPermission() {
    if (!pushSupported) return;
    const perm = await Notification.requestPermission();
    setPushPermission(perm);
    if (perm === 'granted') {
      await navigator.serviceWorker.register('/sw.js');
      await toggleUserPref('push_enabled', true);
    }
  }

  return (
    <div className="tc-page-stack">
      <PageHeader
        title="Settings"
        subtitle="Personalize your TravelCreative workspace, reminder defaults, and notification channels."
      />

      {statusMessage && (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--status-success-bg)',
            color: 'var(--status-success)',
            fontSize: 'var(--text-sm)',
          }}
        >
          {statusMessage}
        </div>
      )}

      <Card>
        <CardHeader
          title="Appearance"
          subtitle="Choose between Light and Dark theme. Your preference is saved locally."
        />
        <CardBody>
          <div className="tc-settings-row">
            <div>
              <div className="tc-settings-row__title">Interface Theme</div>
              <div className="tc-settings-row__desc">
                Currently using {theme === 'light' ? 'Light' : 'Dark'} mode.
              </div>
            </div>

            <div className="tc-theme-segmented" role="group" aria-label="Theme selection">
              <button
                type="button"
                className={`tc-theme-segmented__btn ${
                  theme === 'light' ? 'tc-theme-segmented__btn--active' : ''
                }`}
                onClick={() => setTheme('light')}
              >
                <Sun size={14} />
                <span>Light</span>
              </button>
              <button
                type="button"
                className={`tc-theme-segmented__btn ${
                  theme === 'dark' ? 'tc-theme-segmented__btn--active' : ''
                }`}
                onClick={() => setTheme('dark')}
              >
                <Moon size={14} />
                <span>Dark</span>
              </button>
            </div>
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="My Notification Preferences"
          subtitle="Control which delivery channels you receive for organization reminders"
        />
        <CardBody>
          {loading || !userPrefs ? (
            <LoadingState rows={3} label="Loading preferences..." />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
              <label className="tc-checkbox-row">
                <input
                  type="checkbox"
                  disabled={savingPrefs}
                  checked={userPrefs.in_app_enabled}
                  onChange={(e) => toggleUserPref('in_app_enabled', e.target.checked)}
                />
                <span>In-App Reminder Cards &amp; Notification Center</span>
              </label>

              <label className="tc-checkbox-row">
                <input
                  type="checkbox"
                  disabled={savingPrefs}
                  checked={userPrefs.email_enabled}
                  onChange={(e) => toggleUserPref('email_enabled', e.target.checked)}
                />
                <span>Email Notifications ({user?.email})</span>
              </label>

              <div className="tc-settings-row">
                <label className="tc-checkbox-row">
                  <input
                    type="checkbox"
                    disabled={savingPrefs}
                    checked={userPrefs.push_enabled}
                    onChange={(e) => toggleUserPref('push_enabled', e.target.checked)}
                  />
                  <span>Browser / PWA Push Notifications</span>
                </label>

                {pushSupported && (
                  <Button variant="secondary" size="sm" onClick={requestPushPermission}>
                    <Bell size={14} />
                    <span>
                      {pushPermission === 'granted' ? 'Push Enabled' : 'Enable Browser Push'}
                    </span>
                  </Button>
                )}
              </div>
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Organization Reminder Defaults"
          subtitle="Default 7:00 AM Asia/Kolkata schedule; existing custom booking overrides are preserved"
          action={<Badge variant="neutral">{orgSettings?.timezone || 'Asia/Kolkata'}</Badge>}
        />
        <CardBody>
          {loading || !orgSettings ? (
            <LoadingState rows={3} label="Loading organization settings..." />
          ) : (
            <form
              onSubmit={saveOrgDefaults}
              style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}
            >
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: 'var(--space-4)',
                }}
              >
                <Input
                  id="org-default-time"
                  label="Default Reminder Time (IST)"
                  type="time"
                  disabled={!isAdmin}
                  value={orgSettings.default_reminder_time}
                  onChange={(e) =>
                    setOrgSettings((p) => ({ ...p, default_reminder_time: e.target.value }))
                  }
                />
                <Input
                  id="org-days-before"
                  label="Default Advance Days"
                  type="number"
                  min="1"
                  disabled={!isAdmin}
                  value={orgSettings.default_days_before}
                  onChange={(e) =>
                    setOrgSettings((p) => ({ ...p, default_days_before: e.target.value }))
                  }
                />
                <Input
                  id="org-short-stay-hours"
                  label="Short-Stay Threshold (Hours)"
                  type="number"
                  min="1"
                  disabled={!isAdmin}
                  value={orgSettings.short_stay_max_hours}
                  onChange={(e) =>
                    setOrgSettings((p) => ({ ...p, short_stay_max_hours: e.target.value }))
                  }
                />
              </div>

              <label className="tc-checkbox-row">
                <input
                  type="checkbox"
                  disabled={!isAdmin}
                  checked={orgSettings.enable_short_stay_checkout_default}
                  onChange={(e) =>
                    setOrgSettings((p) => ({
                      ...p,
                      enable_short_stay_checkout_default: e.target.checked,
                    }))
                  }
                />
                <span>Auto-enable 2-hour checkout reminder for qualifying short stays</span>
              </label>

              {isAdmin && (
                <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                  <Button type="submit" variant="primary" disabled={savingOrg}>
                    <Save size={15} />
                    <span>{savingOrg ? 'Saving...' : 'Save Organization Defaults'}</span>
                  </Button>
                </div>
              )}
            </form>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
