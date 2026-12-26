import { expect, test } from '@playwright/test';
import { ensureE2EEnv } from './support/env';
import { attachErrorCollector, captureScreenshot, loginViaUI } from './support/helpers';

const env = ensureE2EEnv();

async function expectNoHorizontalOverflow(page: import('@playwright/test').Page) {
  const overflow = await page.evaluate(() => {
    return document.documentElement.scrollWidth - document.documentElement.clientWidth;
  });
  expect(overflow, `Horizontal overflow detected: ${overflow}px`).toBeLessThanOrEqual(2);
}

test.describe('Responsive Mobile Layout (390x844)', () => {
  test('renders login page cleanly without horizontal overflow', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'SafeSite AI' })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await captureScreenshot(page, 'mobile-login.png');
    errors.assertClean();
  });

  test('supports mobile sidebar drawer navigation for Admin and Supervisor', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.adminEmail, env.adminPassword);

    await expect(page.getByRole('heading', { name: 'Administrator Command Center' })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await captureScreenshot(page, 'mobile-dashboard.png');

    // Open mobile navigation drawer
    await page.getByLabel('Open navigation menu').click();
    await expect(page.getByLabel('Close navigation menu')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Users' })).toBeVisible();

    await page.getByRole('link', { name: 'Cameras' }).click();
    await expect(page).toHaveURL(/\/cameras$/);
    await expect(page.getByRole('heading', { name: 'Cameras', exact: true })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await captureScreenshot(page, 'mobile-cameras.png');

    // Verify mobile Supervisor drawer hides admin-only links
    await page.getByRole('button', { name: /E2E/i }).click();
    await page.getByRole('menuitem', { name: 'Sign Out' }).click();
    await expect(page).toHaveURL(/\/login$/);

    await loginViaUI(page, env.supervisorEmail, env.supervisorPassword);
    // Explicitly navigate home because ProtectedRoute preserves /cameras across logout.
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'Supervisor Safety Overview' })).toBeVisible();
    await page.getByLabel('Open navigation menu').click();
    await expect(page.getByRole('link', { name: 'Users' })).toHaveCount(0);

    errors.assertClean();
  });
});
