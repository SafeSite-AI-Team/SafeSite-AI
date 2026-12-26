import { NavLink, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  BarChart3,
  Bell,
  Camera,
  FileText,
  HardHat,
  LayoutGrid,
  LogOut,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  ScanEye,
  ShieldCheck,
  UserCircle2,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { getInitials } from '../../lib/format';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutGrid;
  adminOnly?: boolean;
  end?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: LayoutGrid, end: true },
  { to: '/incidents', label: 'Incidents', icon: AlertTriangle },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/cameras', label: 'Cameras', icon: Camera },
  { to: '/videos', label: 'Vision Analysis', icon: ScanEye },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/chat', label: 'AI Assistant', icon: MessageSquare },
  { to: '/reports', label: 'Analytics', icon: BarChart3 },
  { to: '/safety-rules', label: 'Safety Rules', icon: ShieldCheck },
  { to: '/users', label: 'Users', icon: Users, adminOnly: true },
  { to: '/profile', label: 'Profile', icon: UserCircle2 },
];

export function Sidebar({
  open,
  collapsed,
  unreadCount,
  onClose,
  onToggleCollapse,
}: {
  open: boolean;
  collapsed: boolean;
  unreadCount?: number;
  onClose: () => void;
  onToggleCollapse: () => void;
}) {
  const { user, isAdmin, logout } = useAuth();
  const navigate = useNavigate();

  const visibleItems = NAV_ITEMS.filter((item) => !item.adminOnly || isAdmin);
  const roleLabel =
    user?.role === 'ADMIN'
      ? 'Admin'
      : user?.role === 'SUPERVISOR'
        ? 'Supervisor'
        : (user?.role ?? '—');

  const handleSignOut = async () => {
    onClose();
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <>
      {open && <div className="sidebar-backdrop" onClick={onClose} aria-hidden="true" />}
      <aside
        className={`sidebar ${open ? 'open' : ''} ${collapsed ? 'collapsed' : ''}`}
        aria-label="Primary navigation"
      >
        <div className="sidebar-brand">
          <div className="brand-mark" aria-hidden="true">
            <HardHat size={21} />
          </div>
          <div className="brand-text">
            <span className="brand-name">SafeSite AI</span>
            <span className="brand-sub">Safety Monitoring</span>
          </div>
          <button
            type="button"
            className="sidebar-collapse-btn"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={onToggleCollapse}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
          {open && (
            <button
              type="button"
              className="sidebar-mobile-close"
              aria-label="Close navigation menu"
              onClick={onClose}
            >
              <X size={18} />
            </button>
          )}
        </div>

        <nav className="sidebar-nav">
          <div className="nav-list">
            {visibleItems.map((item) => {
              const Icon = item.icon;
              const showBadge = item.to === '/notifications' && Boolean(unreadCount && unreadCount > 0);
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                  onClick={onClose}
                >
                  <Icon size={18} strokeWidth={1.85} className="nav-link-icon" />
                  <span className="nav-link-label">{item.label}</span>
                  {showBadge && (
                    <span className="nav-badge" aria-label={`${unreadCount} unread alerts`}>
                      {unreadCount! > 99 ? '99+' : unreadCount}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </div>
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-user">
            <div className="avatar-circle" aria-hidden="true">
              {getInitials(user?.full_name)}
            </div>
            <div className="sidebar-user-meta">
              <div className="sidebar-user-name">{user?.full_name ?? 'Authenticated User'}</div>
              <div className="sidebar-user-role">{roleLabel}</div>
            </div>
          </div>
          <button
            type="button"
            className="sidebar-signout-btn"
            aria-label="Sign out"
            title={collapsed ? 'Sign out' : undefined}
            onClick={handleSignOut}
          >
            <LogOut size={16} />
            <span className="sidebar-signout-label">Sign out</span>
          </button>
        </div>
      </aside>
    </>
  );
}
