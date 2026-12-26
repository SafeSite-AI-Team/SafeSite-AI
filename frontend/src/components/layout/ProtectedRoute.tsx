import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import type { UserRole } from '../../types/api';
import { Alert } from '../ui/EmptyState';
import { FullscreenLoader } from '../ui/Spinner';

export function ProtectedRoute({ allowedRoles }: { allowedRoles?: UserRole[] }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <FullscreenLoader label="Checking SafeSite AI session…" />;
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="page-content">
        <Alert tone="error">
          <strong>Access restricted.</strong> Your role ({user.role}) does not have permission to
          view this page.
        </Alert>
      </div>
    );
  }

  return <Outlet />;
}
