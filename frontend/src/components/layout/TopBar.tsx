import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Bell,
  ChevronDown,
  LogOut,
  MapPin,
  Menu,
  Shield,
  UserCircle2,
} from 'lucide-react';
import * as healthApi from '../../api/health';
import * as incidentsApi from '../../api/incidents';
import { useAuth } from '../../context/AuthContext';
import { formatDateTime, formatEnumLabel, getInitials } from '../../lib/format';
import type { IncidentResponse } from '../../types/api';
import { SeverityBadge } from '../ui/Badge';
import { ThemeSwitcher } from '../ui/ThemeSwitcher';

export function TopBar({
  title,
  onMenuClick,
  onUnreadCountChange,
}: {
  title: string;
  onMenuClick: () => void;
  onUnreadCountChange?: (count: number) => void;
}) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [dbState, setDbState] = useState<'connected' | 'disconnected' | 'unconfigured' | 'checking'>(
    'checking',
  );
  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [openIncidents, setOpenIncidents] = useState<IncidentResponse[]>([]);
  const [openCount, setOpenCount] = useState(0);
  const [notifError, setNotifError] = useState<string | null>(null);

  const notifRef = useRef<HTMLDivElement>(null);
  const userRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    healthApi
      .getHealth()
      .then((res) => {
        if (!cancelled) setDbState(res.database_status);
      })
      .catch(() => {
        if (!cancelled) setDbState('disconnected');
      });

    incidentsApi
      .listIncidents({ status: 'OPEN', page: 1, page_size: 5 })
      .then((res) => {
        if (!cancelled) {
          setOpenIncidents(res.items);
          setOpenCount(res.total);
          onUnreadCountChange?.(res.total);
          setNotifError(null);
        }
      })
      .catch(() => {
        if (!cancelled) setNotifError('Unable to load open incidents.');
      });

    return () => {
      cancelled = true;
    };
  }, [title, onUnreadCountChange]);

  useEffect(() => {
    const onOutside = (evt: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(evt.target as Node)) {
        setNotifOpen(false);
      }
      if (userRef.current && !userRef.current.contains(evt.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    const onEscape = (evt: KeyboardEvent) => {
      if (evt.key === 'Escape') {
        setNotifOpen(false);
        setUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    document.addEventListener('keydown', onEscape);
    return () => {
      document.removeEventListener('mousedown', onOutside);
      document.removeEventListener('keydown', onEscape);
    };
  }, []);

  const handleLogout = async () => {
    setUserMenuOpen(false);
    await logout();
    navigate('/login', { replace: true });
  };

  const dotClass = dbState === 'connected' ? 'ok' : dbState === 'checking' ? 'warn' : 'err';
  const dbLabel =
    dbState === 'connected'
      ? 'API-connected mode'
      : dbState === 'checking'
        ? 'Checking API…'
        : dbState === 'unconfigured'
          ? 'DB Unconfigured'
          : 'API / DB Offline';

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button
          type="button"
          className="menu-btn"
          aria-label="Open navigation menu"
          onClick={onMenuClick}
        >
          <Menu size={19} />
        </button>
        <div className="topbar-title-group">
          <span className="topbar-title">{title}</span>
        </div>
      </div>

      <div className="topbar-right">
        <span className="status-pill hide-mobile" title="Backend API and MongoDB health status">
          <span className={`status-dot ${dotClass}`} />
          {dbLabel}
        </span>

        <ThemeSwitcher />

        <div className="popover-anchor" ref={notifRef}>
          <button
            type="button"
            className="icon-btn"
            aria-label="Open safety alerts"
            aria-expanded={notifOpen}
            onClick={() => {
              setNotifOpen((prev) => !prev);
              setUserMenuOpen(false);
            }}
          >
            <Bell size={17} />
            {openCount > 0 && (
              <span className="icon-btn-badge">{openCount > 99 ? '99+' : openCount}</span>
            )}
          </button>

          {notifOpen && (
            <div className="popover-panel" role="region" aria-label="Open safety alerts">
              <div className="popover-header">
                <span className="popover-title">Safety Alerts ({openCount})</span>
                <Link
                  to="/notifications"
                  style={{ fontSize: 12, fontWeight: 600 }}
                  onClick={() => setNotifOpen(false)}
                >
                  View all
                </Link>
              </div>
              <div className="popover-note">
                Sourced live from open incidents (<code>/api/v1/incidents</code>).
              </div>
              <div className="popover-list">
                {notifError ? (
                  <div className="popover-item" style={{ color: 'var(--danger-text)' }}>
                    {notifError}
                  </div>
                ) : openIncidents.length === 0 ? (
                  <div className="popover-item" style={{ color: 'var(--text-muted)' }}>
                    No open safety incidents at this time.
                  </div>
                ) : (
                  openIncidents.map((inc) => (
                    <Link
                      key={inc.incident_id}
                      to={`/incidents/${encodeURIComponent(inc.incident_id)}`}
                      className="popover-item"
                      onClick={() => setNotifOpen(false)}
                    >
                      <div className="row-between" style={{ marginBottom: 4 }}>
                        <span
                          style={{
                            fontWeight: 600,
                            display: 'flex',
                            alignItems: 'center',
                            gap: 6,
                          }}
                        >
                          <AlertTriangle size={13} style={{ color: 'var(--orange-500)' }} />
                          {formatEnumLabel(inc.event_type)}
                        </span>
                        <SeverityBadge severity={inc.severity} />
                      </div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                        Camera {inc.camera_id} · {formatDateTime(inc.timestamp)}
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        <div className="popover-anchor" ref={userRef}>
          <button
            type="button"
            className="user-trigger-btn"
            aria-label="Open user menu"
            aria-expanded={userMenuOpen}
            onClick={() => {
              setUserMenuOpen((prev) => !prev);
              setNotifOpen(false);
            }}
          >
            <span className="avatar-circle avatar-sm">{getInitials(user?.full_name)}</span>
            <span className="hide-mobile">{user?.full_name?.split(' ')[0] ?? 'Account'}</span>
            <ChevronDown size={14} />
          </button>

          {userMenuOpen && (
            <div className="popover-panel narrow" role="menu">
              <div
                className="popover-header"
                style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}
              >
                <span className="popover-title">{user?.full_name}</span>
                <span
                  style={{
                    fontSize: 11.5,
                    color: 'var(--text-muted)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 4,
                  }}
                >
                  <Shield size={11} /> {user?.role}
                </span>
              </div>
              <Link
                to="/profile"
                className="popover-item"
                role="menuitem"
                onClick={() => setUserMenuOpen(false)}
              >
                <span className="popover-item-row">
                  <UserCircle2 size={15} /> Profile &amp; Password
                </span>
              </Link>
              <Link
                to="/zones"
                className="popover-item"
                role="menuitem"
                onClick={() => setUserMenuOpen(false)}
              >
                <span className="popover-item-row">
                  <MapPin size={15} /> Safety Zones
                </span>
              </Link>
              <button
                type="button"
                className="popover-item danger"
                role="menuitem"
                onClick={handleLogout}
              >
                <span className="popover-item-row">
                  <LogOut size={15} /> Sign Out
                </span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
