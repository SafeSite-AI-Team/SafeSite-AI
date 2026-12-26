import type { ReactNode } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Inbox, Info } from 'lucide-react';

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <div className="empty-state-icon">{icon ?? <Inbox size={22} />}</div>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

export function Alert({
  tone = 'info',
  children,
}: {
  tone?: 'info' | 'warning' | 'error' | 'success';
  children: ReactNode;
}) {
  const icon =
    tone === 'error' ? (
      <AlertCircle size={17} style={{ flexShrink: 0, marginTop: 1 }} />
    ) : tone === 'warning' ? (
      <AlertTriangle size={17} style={{ flexShrink: 0, marginTop: 1 }} />
    ) : tone === 'success' ? (
      <CheckCircle2 size={17} style={{ flexShrink: 0, marginTop: 1 }} />
    ) : (
      <Info size={17} style={{ flexShrink: 0, marginTop: 1 }} />
    );

  return (
    <div className={`alert alert-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      {icon}
      <div style={{ minWidth: 0, flex: 1 }}>{children}</div>
    </div>
  );
}
