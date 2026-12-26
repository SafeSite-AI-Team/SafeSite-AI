import { expect, test } from '@playwright/test';
import { ensureE2EEnv } from './support/env';
import { attachErrorCollector, captureScreenshot, loginViaUI } from './support/helpers';

const env = ensureE2EEnv();

test.describe('Admin Operations: Dashboard, Cameras, Zones, Rules & Video Validation', () => {
  test.beforeEach(async ({ page }) => {
    await loginViaUI(page, env.adminEmail, env.adminPassword);
    await expect(page.getByRole('heading', { name: 'Administrator Command Center' })).toBeVisible();
  });

  test('renders truthful dashboard counts and unconfigured runtime statuses', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/');
    await expect(page.getByText('Total Cameras')).toBeVisible();
    await expect(page.getByText('Total Incidents')).toBeVisible();
    await expect(page.getByText('System Readiness')).toBeVisible();
    await expect(page.getByText('YOLO PPE Model')).toBeVisible();
    await expect(page.getByText('Groq Cloud LLM')).toBeVisible();
    await expect(page.getByText(/unconfigured/i).first()).toBeVisible();
    errors.assertClean();
  });

  test('manages camera lifecycle while redacting stream credentials', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/cameras');
    await expect(page.getByRole('heading', { name: 'Cameras', exact: true })).toBeVisible();

    // Create camera with embedded RTSP credentials to verify redaction
    await page.getByRole('button', { name: 'Add Camera' }).click();
    const createDialog = page.getByRole('dialog', { name: 'Register Camera' });
    await createDialog.locator('#cam-id').fill('CAM-E2E-CRUD');
    await createDialog.locator('#cam-name').fill('Crane Boom Camera');
    await createDialog.locator('#cam-loc').fill('Tower B');
    await createDialog
      .locator('#cam-url')
      .fill('rtsp://camuser:SuperSecretPass99@192.0.2.15:554/stream1');
    await createDialog.getByRole('button', { name: 'Register Camera' }).click();

    const row = page.locator('tbody tr', { hasText: 'CAM-E2E-CRUD' });
    await expect(row).toBeVisible();

    // View details: credentials must be encrypted/redacted, NEVER exposed
    await row.getByTitle('Details').click();
    const detailsDialog = page.getByRole('dialog', { name: 'Camera Details — CAM-E2E-CRUD' });
    await expect(detailsDialog.getByText('Encrypted at rest')).toBeVisible();
    await expect(detailsDialog).not.toContainText('SuperSecretPass99');
    await detailsDialog.getByRole('button', { name: 'Close', exact: true }).click();

    // Edit camera
    await row.getByTitle('Edit').click();
    const editDialog = page.getByRole('dialog', { name: 'Edit Camera CAM-E2E-CRUD' });
    await editDialog.locator('#edit-cam-name').fill('Crane Boom Updated');
    await editDialog.getByRole('button', { name: 'Save Changes' }).click();
    await expect(page.getByText('Crane Boom Updated')).toBeVisible();

    // Update status
    await row.getByLabel('Status for CAM-E2E-CRUD').selectOption('ONLINE');
    await expect(row.getByLabel('Status for CAM-E2E-CRUD')).toHaveValue('ONLINE');

    // Permanently delete camera
    await row.getByTitle('Deactivate or delete').click();
    const delDialog = page.getByRole('dialog', { name: 'Remove Camera CAM-E2E-CRUD' });
    await delDialog.getByRole('checkbox').check();
    await delDialog.getByRole('button', { name: 'Delete Permanently' }).click();
    await expect(page.locator('tbody tr', { hasText: 'CAM-E2E-CRUD' })).toHaveCount(0);

    errors.assertClean();
  });

  test('manages safety zones with polygon preview and deletes cleanly', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/zones');
    await expect(page.getByRole('heading', { name: 'Safety Zones', exact: true })).toBeVisible();

    await page.getByRole('button', { name: 'Add Zone' }).click();
    const dialog = page.getByRole('dialog', { name: 'Create Safety Zone' });
    await dialog.locator('#z-id').fill('ZONE-E2E-CRUD');
    await dialog.locator('#z-name').fill('Excavation Trench');
    await dialog.locator('#z-cam').selectOption('CAM-E2E-01');
    await dialog.locator('#z-type').selectOption('DANGER');
    await expect(dialog.getByRole('img', { name: 'Polygon preview' })).toBeVisible();
    await dialog.getByRole('button', { name: 'Create Zone' }).click();

    const row = page.locator('tbody tr', { hasText: 'ZONE-E2E-CRUD' });
    await expect(row).toBeVisible();

    await row.getByRole('button', { name: 'Disable' }).click();
    await expect(row.getByText('Disabled')).toBeVisible();

    await row.getByTitle('Delete').click();
    const delDialog = page.getByRole('dialog', { name: 'Remove Zone ZONE-E2E-CRUD' });
    await delDialog.getByRole('checkbox').check();
    await delDialog.getByRole('button', { name: 'Delete Permanently' }).click();
    await expect(page.locator('tbody tr', { hasText: 'ZONE-E2E-CRUD' })).toHaveCount(0);

    errors.assertClean();
  });

  test('manages safety rules lifecycle', async ({ page }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/safety-rules');
    await expect(page.getByRole('heading', { name: 'Safety Rules', exact: true })).toBeVisible();

    await page.getByRole('button', { name: 'Add Rule' }).click();
    const dialog = page.getByRole('dialog', { name: 'Create Safety Rule' });
    await dialog.locator('#r-id').fill('RULE-E2E-CRUD');
    await dialog.locator('#r-name').fill('Hi-Vis Vest Mandate');
    await dialog.locator('#r-type').selectOption('REFLECTIVE_JACKET_COMPLIANCE');
    await dialog.locator('#r-sev').selectOption('CRITICAL');
    await dialog.getByRole('button', { name: 'Create Rule' }).click();

    const row = page.locator('tbody tr', { hasText: 'RULE-E2E-CRUD' });
    await expect(row).toBeVisible();
    await expect(row.getByText('CRITICAL')).toBeVisible();

    await row.getByRole('button', { name: 'Disable' }).click();
    await expect(row.getByText('Disabled')).toBeVisible();

    // Open delete modal via the trailing icon button in row
    await row.locator('button').last().click();
    const delDialog = page.getByRole('dialog', { name: 'Remove Rule RULE-E2E-CRUD' });
    await delDialog.getByRole('checkbox').check();
    await delDialog.getByRole('button', { name: 'Delete Permanently' }).click();
    await expect(page.locator('tbody tr', { hasText: 'RULE-E2E-CRUD' })).toHaveCount(0);

    errors.assertClean();
  });

  test('rejects invalid video uploads and reports unconfigured YOLO state honestly', async ({
    page,
  }) => {
    const errors = attachErrorCollector(page);
    await page.goto('/videos');
    await expect(
      page.getByRole('heading', { name: 'Videos & Computer Vision', exact: true }),
    ).toBeVisible();
    await expect(page.getByText(/YOLO model status: UNCONFIGURED/i)).toBeVisible();
    await expect(page.getByText('Not loaded')).toBeVisible();
    await expect(page.getByText(/Isolated \(FAISS only in API process\)/i)).toBeVisible();

    // Attempt uploading an unsupported .txt file masquerading via file input
    await page.locator('input[type="file"]').setInputFiles({
      name: 'not-a-video.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('this is not a video file'),
    });
    await expect(page.getByText('not-a-video.txt')).toBeVisible();
    await page.getByRole('button', { name: 'Upload Video' }).click();

    // Backend must reject unsupported extension with error toast
    await expect(page.locator('.toast.error')).toContainText(
      /unsupported|extension|format|video/i,
    );
    await captureScreenshot(page, 'videos-unconfigured.png');

    errors.assertClean([/status of 4(00|15|22)/i, /failed to load resource/i]);
  });
});
