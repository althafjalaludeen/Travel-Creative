import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { NAV_ITEMS } from './navItems';
import { Header } from './Header';
import { ReminderCarouselModal } from '../../components/reminders/ReminderCarouselModal';
import { reminderService } from '../../services/reminderService';
import './AppLayout.css';

export function AppLayout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [dueGroups, setDueGroups] = useState([]);
  const [dueCount, setDueCount] = useState(0);
  const [carouselOpen, setCarouselOpen] = useState(false);
  const location = useLocation();

  const currentNav =
    NAV_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to)
    ) || NAV_ITEMS[0];

  const loadDueReminders = useCallback(async (openOnLoad = false) => {
    try {
      const data = await reminderService.getDueCards();
      const groups = data?.grouped_cards || [];
      setDueGroups(groups);
      setDueCount(data?.count || 0);
      if (openOnLoad && groups.length > 0) {
        setCarouselOpen(true);
      }
    } catch {
      // Non-blocking if reminders endpoint is temporarily unreachable
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const data = await reminderService.getDueCards();
        if (!active) return;
        const groups = data?.grouped_cards || [];
        setDueGroups(groups);
        setDueCount(data?.count || 0);
        if (groups.length > 0) {
          setCarouselOpen(true);
        }
      } catch {
        // Non-blocking
      }
    }
    init();
    return () => {
      active = false;
    };
  }, []);

  async function handleAcknowledge(id) {
    await reminderService.acknowledge(id);
    await loadDueReminders(false);
  }

  async function handleSnooze(id, minutes) {
    await reminderService.snooze(id, minutes);
    await loadDueReminders(false);
  }

  async function handleDismiss(id) {
    await reminderService.dismiss(id);
    await loadDueReminders(false);
  }

  return (
    <div className={`tc-shell ${sidebarCollapsed ? 'tc-shell--collapsed' : ''}`}>
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        dueCount={dueCount}
      />

      <div className="tc-shell__main">
        <Header
          pageTitle={currentNav.label}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          dueCount={dueCount}
          dueGroups={dueGroups}
          onOpenReminderCards={() => setCarouselOpen(true)}
        />
        <main className="tc-shell__content">
          <Outlet context={{ dueGroups, dueCount }} />
        </main>
      </div>

      <ReminderCarouselModal
        open={carouselOpen}
        groups={dueGroups}
        onClose={() => setCarouselOpen(false)}
        onAcknowledge={handleAcknowledge}
        onSnooze={handleSnooze}
        onDismiss={handleDismiss}
      />
    </div>
  );
}
