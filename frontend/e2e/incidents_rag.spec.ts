import { expect, test } from '@playwright/test';
import { ensureE2EEnv } from './support/env';
import {
  attachErrorCollector,
  captureScreenshot,
  getAccessToken,
  loginViaUI,
} from './support/helpers';

const env = ensureE2EEnv();

test.describe('Incidents, Evidence Access, Documents, Chatbot & Reports', () => {
  test('filters incidents, renders authorized evidence image, and handles unconfigured AI explain', async ({
    page,
  }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.adminEmail, env.adminPassword);

    await page.goto('/incidents');
    await expect(page.getByText('inc_e2e_fixture_001')).toBeVisible();
    await expect(page.getByText('inc_e2e_unassigned_002')).toBeVisible();

    // Filter to CAM-E2E-01
    await page.locator('.filters-bar select').first().selectOption('CAM-E2E-01');
    await expect(page.getByText('inc_e2e_fixture_001')).toBeVisible();
    await expect(page.getByText('inc_e2e_unassigned_002')).toHaveCount(0);

    // Open incident detail
    await page.locator('tbody tr', { hasText: 'inc_e2e_fixture_001' }).getByRole('link', { name: 'Open' }).click();
    await expect(page).toHaveURL(/\/incidents\/inc_e2e_fixture_001$/);
    await expect(page.getByText(/ISOLATED E2E FIXTURE/i)).toBeVisible();

    // Verify authenticated blob evidence image loaded cleanly
    const evImg = page.locator('.evidence-frame img');
    await expect(evImg).toBeVisible();
    const naturalWidth = await evImg.evaluate((el: HTMLImageElement) => el.naturalWidth);
    expect(naturalWidth).toBeGreaterThan(0);

    // Update workflow status
    await page.getByLabel('Update incident status').selectOption('ACKNOWLEDGED');
    await expect(page.getByLabel('Update incident status')).toHaveValue('ACKNOWLEDGED');

    // Attempt AI explanation with Groq unconfigured -> truthful 503 toast
    await page.getByRole('button', { name: 'Generate Explanation' }).click();
    await expect(page.locator('.toast.error')).toContainText(/groq|configured|unavailable|failed/i);

    await captureScreenshot(page, 'incident-detail-evidence.png');
    errors.assertClean([/status of 404/i, /status of 503/i, /failed to load resource/i]);
  });

  test('restricts Supervisor access to unassigned incidents and evidence files', async ({
    page,
  }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.supervisorEmail, env.supervisorPassword);

    await page.goto('/incidents');
    await expect(page.getByText('inc_e2e_fixture_001')).toBeVisible();
    await expect(page.getByText('inc_e2e_unassigned_002')).toHaveCount(0);

    // Unauthenticated evidence request must return 401
    const unauthEv = await page.request.get(
      `${env.backendUrl}/api/v1/incidents/inc_e2e_fixture_001/evidence/ev_e2e_fixture_001/file`,
    );
    expect(unauthEv.status()).toBe(401);

    const token = await getAccessToken(page);
    const headers = { Authorization: `Bearer ${token}` };

    // Assigned camera evidence must return 200 JPEG
    const assignedEv = await page.request.get(
      `${env.backendUrl}/api/v1/incidents/inc_e2e_fixture_001/evidence/ev_e2e_fixture_001/file`,
      { headers },
    );
    expect(assignedEv.status()).toBe(200);
    expect(assignedEv.headers()['content-type']).toContain('image/jpeg');

    // Unassigned camera evidence must return 403
    const forbiddenEv = await page.request.get(
      `${env.backendUrl}/api/v1/incidents/inc_e2e_unassigned_002/evidence/ev_e2e_unassigned_002/file`,
      { headers },
    );
    expect(forbiddenEv.status()).toBe(403);

    // Direct navigation to unassigned incident detail must show forbidden error
    await page.goto('/incidents/inc_e2e_unassigned_002');
    await expect(page.getByRole('alert')).toContainText(/forbidden|permission|not authorized|access/i);

    errors.assertClean([/status of 403/i, /status of 404/i, /failed to load resource/i]);
  });

  test('uploads harmless TXT document to knowledge base as EXTRACTED_ONLY and deletes it', async ({
    page,
  }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.adminEmail, env.adminPassword);

    await page.goto('/documents');
    await expect(page.getByRole('heading', { name: 'Document Knowledge Base' })).toBeVisible();
    await expect(page.getByText('Consistent')).toBeVisible();

    await page.locator('input[type="file"]').setInputFiles({
      name: 'e2e_safety_note.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from(
        'Workers must wear hard hats and high-visibility vests near active loading bays.',
      ),
    });
    await page.locator('#doc-title').fill('E2E Safety Note');
    await page.getByRole('button', { name: /Upload & Index/i }).click();

    const row = page.locator('tbody tr', { hasText: 'E2E Safety Note' });
    await expect(row).toBeVisible();
    await expect(row.getByText('Extracted Only')).toBeVisible();
    await expect(row.getByText('0 / 1')).toBeVisible();
    await captureScreenshot(page, 'documents-kb-status.png');

    // Delete document and confirm removal
    await row.getByTitle('Delete document and vectors').click();
    const delDialog = page.getByRole('dialog', { name: /Delete Document — E2E Safety Note/i });
    await delDialog.getByRole('button', { name: /Delete Document & Vectors/i }).click();
    await expect(page.locator('tbody tr', { hasText: 'E2E Safety Note' })).toHaveCount(0);

    errors.assertClean();
  });

  test('shows honest chatbot loading/error state when Groq is unconfigured', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.adminEmail, env.adminPassword);

    await page.goto('/chat');
    await expect(page.getByRole('heading', { name: 'Construction Safety Assistant' })).toBeVisible();
    await expect(page.getByText('unconfigured', { exact: false }).first()).toBeVisible();

    await page.locator('textarea').fill('What PPE is required near cranes?');
    await page.getByRole('button', { name: 'Send' }).click();

    await expect(page.getByText('What PPE is required near cranes?')).toBeVisible();
    await expect(page.getByRole('alert')).toContainText(/groq|configured|unavailable/i);
    await captureScreenshot(page, 'chatbot-error-state.png');

    errors.assertClean([/status of 503/i, /failed to load resource/i]);
  });

  test('generates deterministic daily report with truthful unavailable AI narrative notice', async ({
    page,
  }) => {
    const errors = attachErrorCollector(page);
    await loginViaUI(page, env.adminEmail, env.adminPassword);

    await page.goto('/reports');
    await expect(page.getByRole('heading', { name: 'Reports & Analytics' })).toBeVisible();
    await page.getByRole('button', { name: /Generate Daily Report/i }).click();

    const dialog = page.getByRole('dialog', { name: /Safety Report — rep_/i });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText(/Groq AI is not configured/i)).toBeVisible();
    await expect(dialog.getByText('Total Verified Incidents')).toBeVisible();
    await dialog.getByRole('button', { name: 'Close', exact: true }).click();

    errors.assertClean();
  });
});
