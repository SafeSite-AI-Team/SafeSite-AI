import { Loader2 } from 'lucide-react';

export function PageLoader({ label = 'Loading data…' }: { label?: string }) {
  return (
    <div className="page-loader" role="status">
      <Loader2 size={28} className="spinner" style={{ color: 'var(--orange-500)' }} />
      <span>{label}</span>
    </div>
  );
}

export function FullscreenLoader({ label = 'Verifying session…' }: { label?: string }) {
  return (
    <div className="fullscreen-loader" role="status">
      <Loader2 size={32} className="spinner" style={{ color: 'var(--orange-500)' }} />
      <span>{label}</span>
    </div>
  );
}
