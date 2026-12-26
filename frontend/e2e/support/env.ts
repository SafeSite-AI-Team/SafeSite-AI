import { randomBytes } from 'node:crypto';

export interface E2ECredentials {
  adminEmail: string;
  adminPassword: string;
  supervisorEmail: string;
  supervisorPassword: string;
  backendUrl: string;
  frontendUrl: string;
  existingDevFrontendUrl: string;
}

export function ensureE2EEnv(): E2ECredentials {
  process.env.E2E_ADMIN_EMAIL ||= 'e2e-admin@example.com';
  process.env.E2E_ADMIN_PASSWORD ||= `Adm!${randomBytes(12).toString('base64url')}`;
  process.env.E2E_SUP_EMAIL ||= 'e2e-supervisor@example.com';
  process.env.E2E_SUP_PASSWORD ||= `Sup!${randomBytes(12).toString('base64url')}`;
  process.env.E2E_BACKEND_PORT ||= '8010';
  process.env.E2E_FRONTEND_PORT ||= '5174';

  const backendPort = process.env.E2E_BACKEND_PORT;
  const frontendPort = process.env.E2E_FRONTEND_PORT;

  return {
    adminEmail: process.env.E2E_ADMIN_EMAIL,
    adminPassword: process.env.E2E_ADMIN_PASSWORD,
    supervisorEmail: process.env.E2E_SUP_EMAIL,
    supervisorPassword: process.env.E2E_SUP_PASSWORD,
    backendUrl: `http://127.0.0.1:${backendPort}`,
    frontendUrl: `http://127.0.0.1:${frontendPort}`,
    existingDevFrontendUrl: process.env.E2E_EXISTING_DEV_URL || 'http://127.0.0.1:5173',
  };
}
