import { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

function getPageTitle(pathname: string): string {
  if (pathname === '/') return 'Construction Site Safety Console';
  if (pathname.startsWith('/incidents/')) return 'Incident Investigation';
  if (pathname.startsWith('/incidents')) return 'Construction Site Safety Console';
  if (pathname.startsWith('/notifications')) return 'Safety Notifications';
  if (pathname.startsWith('/cameras')) return 'Camera Management';
  if (pathname.startsWith('/zones')) return 'Safety Zones';
  if (pathname.startsWith('/videos')) return 'Vision Analysis';
  if (pathname.startsWith('/documents')) return 'Document Knowledge Base';
  if (pathname.startsWith('/chat')) return 'AI Safety Assistant';
  if (pathname.startsWith('/reports')) return 'Analytics & Reports';
  if (pathname.startsWith('/safety-rules')) return 'Construction Site Safety Console';
  if (pathname.startsWith('/users')) return 'User Administration';
  if (pathname.startsWith('/profile')) return 'My Profile';
  return 'Construction Site Safety Console';
}

export function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const { pathname } = useLocation();
  const title = getPageTitle(pathname);

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      <Sidebar
        open={sidebarOpen}
        collapsed={sidebarCollapsed}
        unreadCount={unreadCount}
        onClose={() => setSidebarOpen(false)}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
      />
      <div className="app-main">
        <TopBar
          title={title}
          onMenuClick={() => setSidebarOpen((prev) => !prev)}
          onUnreadCountChange={setUnreadCount}
        />
        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
