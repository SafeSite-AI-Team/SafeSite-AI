import type { ReactNode } from 'react';

export function Card({
  title,
  subtitle,
  actions,
  flush = false,
  className = '',
  children,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  flush?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={`card ${className}`.trim()}>
      {(title || actions) && (
        <header className="card-header">
          <div>
            {title && <h2 className="card-title">{title}</h2>}
            {subtitle && <p className="card-subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="row-wrap">{actions}</div>}
        </header>
      )}
      <div className={`card-body ${flush ? 'flush' : ''}`}>{children}</div>
    </section>
  );
}

export function StatCard({
  label,
  value,
  meta,
  icon,
  accent = 'navy',
}: {
  label: string;
  value: string | number;
  meta?: string;
  icon: ReactNode;
  accent?: 'navy' | 'orange' | 'success' | 'danger' | 'warning' | 'info';
}) {
  const iconTone =
    accent === 'orange' || accent === 'success' || accent === 'danger' || accent === 'warning'
      ? accent
      : '';
  return (
    <div className={`stat-card accent-${accent}`}>
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        <span className={`stat-icon ${iconTone}`}>{icon}</span>
      </div>
      <div className="stat-value">{value}</div>
      {meta && <div className="stat-meta">{meta}</div>}
    </div>
  );
}
