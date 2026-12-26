import { expect, test } from '@playwright/test';
import { ensureE2EEnv } from './support/env';
import {
  attachErrorCollector,
  AUTH_TOKEN_KEY,
  captureScreenshot,
  getAccessToken,
  loginViaUI,
} from './support/helpers';

const env = ensureE2EEnv();

test.describe('Authentication, Session Expiry & RBAC', () => {
  test('redirects unauthenticated visitors to login and loads cleanly', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: 'SafeSite AI' })).toBeVisible();
    await expect(page.getByText('Passwords are never stored in browser storage')).toBeVisible();
    await captureScreenshot(page, 'login-desktop.png');
    errors.assertClean();
  });

  test('rejects invalid credentials without storing a token', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/login');
    await page.locator('#login-email').fill(env.adminEmail);
    await page.locator('#login-password').fill('WrongPassword!999');
    await page.getByRole('button', { name: 'Sign In' }).click();

    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('alert')).toContainText(/invalid email or password/i);
    expect(await getAccessToken(page)).toBeNull();
    errors.assertClean([/status of 401/i, /failed to load resource/i]);
  });

  test('allows Admin login, dashboard load, and clean logout with revocation', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.adminEmail, env.adminPassword);

    await expect(page.getByRole('heading', { name: 'Administrator Command Center' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Users' })).toBeVisible();
    const token = await getAccessToken(page);
    expect(token).toBeTruthy();

    await captureScreenshot(page, 'admin-dashboard.png');

    // Open account dropdown and sign out
    await page.getByRole('button', { name: /E2E/i }).click();
    await page.getByRole('menuitem', { name: 'Sign Out' }).click();

    await expect(page).toHaveURL(/\/login$/);
    expect(await getAccessToken(page)).toBeNull();

    // Verify server revoked the JWT
    const meAfterLogout = await page.request.get(`${env.backendUrl}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(meAfterLogout.status()).toBe(401);

    errors.assertClean();
  });

  test('enforces Supervisor RBAC in UI and backend endpoints', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.supervisorEmail, env.supervisorPassword);

    await expect(page.getByRole('heading', { name: 'Supervisor Safety Overview' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Users' })).toHaveCount(0);
    await expect(page.getByText('CAM-E2E-01').first()).toBeVisible();
    await expect(page.getByText('CAM-E2E-02')).toHaveCount(0);
    await captureScreenshot(page, 'supervisor-dashboard.png');

    // Direct navigation to admin-only route must be restricted
    await page.goto('/users');
    await expect(page.getByText(/Access restricted\./i)).toBeVisible();
    await expect(page.getByText(/Your role \(SUPERVISOR\)/i)).toBeVisible();

    // Backend RBAC checks using the supervisor JWT
    const token = await getAccessToken(page);
    expect(token).toBeTruthy();
    const headers = { Authorization: `Bearer ${token}` };

    const assignedCam = await page.request.get(`${env.backendUrl}/api/v1/cameras/CAM-E2E-01`, {
      headers,
    });
    expect(assignedCam.status()).toBe(200);

    const unassignedCam = await page.request.get(`${env.backendUrl}/api/v1/cameras/CAM-E2E-02`, {
      headers,
    });
    expect(unassignedCam.status()).toBe(403);

    const usersResp = await page.request.get(`${env.backendUrl}/api/v1/users`, { headers });
    expect(usersResp.status()).toBe(403);

    const createCamResp = await page.request.post(`${env.backendUrl}/api/v1/cameras`, {
      headers,
      data: {
        camera_id: 'CAM-SUP-BLOCK',
        camera_name: 'Blocked Camera',
        location: 'Test',
        camera_type: 'RTSP',
      },
    });
    expect(createCamResp.status()).toBe(403);

    const uploadDocResp = await page.request.post(`${env.backendUrl}/api/v1/documents/upload`, {
      headers,
      multipart: {
        file: {
          name: 'blocked.txt',
          mimeType: 'text/plain',
          buffer: Buffer.from('supervisor should not upload'),
        },
      },
    });
    expect(uploadDocResp.status()).toBe(403);

    errors.assertClean();
  });

  test('clears tampered or expired JWT and shows session expiry notice', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/login');
    await page.evaluate((key) => {
      window.localStorage.setItem(key, 'invalid.tampered.jwt-token');
    }, AUTH_TOKEN_KEY);

    await page.goto('/');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('status')).toContainText(/expired|revoked|valid/i);
    expect(await getAccessToken(page)).toBeNull();
    errors.assertClean([/status of 401/i, /failed to load resource/i]);
  });
});
