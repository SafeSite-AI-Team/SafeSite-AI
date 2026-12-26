import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, type ConsoleMessage, type Page } from '@playwright/test';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
export const SCREENSHOT_DIR = path.resolve(__dirname, '../../test-results/screenshots');

export const AUTH_TOKEN_KEY = 'safesite_ai_access_token';

export interface ErrorCollector {
  pageErrors: string[];
  consoleErrors: string[];
  assertClean: (allowedConsolePatterns?: RegExp[]) => void;
}

export function attachErrorCollector(page: Page): ErrorCollector {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];

  // Fulfill Google Fonts with empty CSS during offline/sandboxed browser runs
  // so external font CDN DNS failures do not mask real application errors.
  void page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) => {
    const isCss = route.request().url().includes('fonts.googleapis.com');
    return route.fulfill({
      status: 200,
      contentType: isCss ? 'text/css; charset=utf-8' : 'font/woff2',
      body: '',
    });
  });

  page.on('pageerror', (err) => {
    pageErrors.push(err.message || String(err));
  });
  page.on('console', (msg: ConsoleMessage) => {
    if (msg.type() === 'error') {
      consoleErrors.push(msg.text());
    }
  });

  return {
    pageErrors,
    consoleErrors,
    assertClean(allowedConsolePatterns: RegExp[] = []) {
      expect(pageErrors, `Unexpected page errors: ${pageErrors.join(' | ')}`).toEqual([]);
      const unexpected = consoleErrors.filter(
        (text) => !allowedConsolePatterns.some((pattern) => pattern.test(text)),
      );
      expect(unexpected, `Unexpected console errors: ${unexpected.join(' | ')}`).toEqual([]);
    },
  };
}

export async function captureScreenshot(page: Page, filename: string): Promise<string> {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const target = path.join(SCREENSHOT_DIR, filename);
  await page.screenshot({ path: target, fullPage: true });
  return target;
}

export async function loginViaUI(page: Page, email: string, password: string): Promise<void> {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'SafeSite AI' })).toBeVisible();
  await page.locator('#login-email').fill(email);
  await page.locator('#login-password').fill(password);
  await page.getByRole('button', { name: 'Sign In' }).click();
  await expect(page).not.toHaveURL(/\/login$/);
}

export async function getAccessToken(page: Page): Promise<string | null> {
  return page.evaluate((key) => window.localStorage.getItem(key), AUTH_TOKEN_KEY);
}
