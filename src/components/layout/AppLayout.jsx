import { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { NAV_ITEMS } from './navItems';
import { Header } from './Header';
import './AppLayout.css';

export function AppLayout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();

  const currentNav =
    NAV_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to)
    ) || NAV_ITEMS[0];

  return (
    <div className={`tc-shell ${sidebarCollapsed ? 'tc-shell--collapsed' : ''}`}>
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="tc-shell__main">
        <Header
          pageTitle={currentNav.label}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />
        <main className="tc-shell__content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
