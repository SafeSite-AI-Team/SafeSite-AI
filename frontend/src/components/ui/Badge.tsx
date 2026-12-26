import type { ReactNode } from 'react';
import { formatEnumLabel } from '../../lib/format';

export type BadgeTone =
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'
  | 'orange'
  | 'navy'
  | 'neutral';

export function Badge({
  tone = 'neutral',
  children,
}: {
  tone?: BadgeTone;
  children: ReactNode;
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const upper = status.toUpperCase();
  let tone: BadgeTone = 'neutral';
  if (
    ['ONLINE', 'COMPLETED', 'INDEXED', 'RESOLVED', 'CONNECTED', 'HEALTHY', 'READY', 'GENERATED', 'ACTIVE'].includes(
      upper,
    )
  ) {
    tone = 'success';
  } else if (
    ['PROCESSING', 'ACKNOWLEDGED', 'UPLOADED', 'EXTRACTED_ONLY', 'MAINTENANCE', 'HIGH', 'CONFIGURED'].includes(
      upper,
    )
  ) {
    tone = 'warning';
  } else if (
    ['OFFLINE', 'FAILED', 'CRITICAL', 'DISCONNECTED', 'OCR_REQUIRED', 'OPEN', 'INACTIVE'].includes(
      upper,
    )
  ) {
    tone = 'danger';
  } else if (['ADMIN', 'RESTRICTED', 'DANGER'].includes(upper)) {
    tone = 'orange';
  } else if (['SUPERVISOR', 'MACHINERY'].includes(upper)) {
    tone = 'navy';
  } else if (['SAFE', 'INFO', 'LOW'].includes(upper)) {
    tone = 'info';
  } else if (['MEDIUM'].includes(upper)) {
    tone = 'warning';
  }
  return <Badge tone={tone}>{formatEnumLabel(status)}</Badge>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  const upper = severity.toUpperCase();
  const tone: BadgeTone =
    upper === 'CRITICAL'
      ? 'danger'
      : upper === 'HIGH'
        ? 'orange'
        : upper === 'MEDIUM'
          ? 'warning'
          : 'info';
  return <Badge tone={tone}>{upper}</Badge>;
}
