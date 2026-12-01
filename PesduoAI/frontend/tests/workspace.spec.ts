import { expect, test } from '@playwright/test';

test('frontend reports unavailable service and retry recovers', async ({ page }) => {
  await page.route('**/api/v1/dashboard', route => route.abort());
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('could not be reached');
  await page.unroute('**/api/v1/dashboard');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Measure what AI actually sees.' })).toBeVisible();
});

test('desktop routes and mobile shell remain within their viewport', async ({ page }) => {
  const clientErrors: string[] = [];
  page.on('pageerror', error => clientErrors.push(error.message));
  await page.goto('/');
  await expect(page.getByText('Local API ready')).toBeVisible();
  for (const width of [375, 480, 768, 1024, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 975 });
    await expect(page.getByRole('heading', { name: 'Measure what AI actually sees.' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize({ width: 375, height: 830 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Dataset Studio', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Dataset Studio', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  for (const [path, title] of [
    ['/judging-demo', 'Warehouse judging demo'], ['/future-scope', 'Future Scope'],
    ['/image-families', 'Image Families'], ['/models', 'Model Laboratory'],
    ['/evaluations', 'Evaluation Center'], ['/comparison', 'Performance Arena'],
    ['/blind-spots', 'Blind Spot Intelligence'], ['/adversarial', 'Adversarial Challenge Lab'],
    ['/robustness', 'Visual Robustness Lab'], ['/reports', 'Research Reports'], ['/settings', 'Settings'],
  ]) {
    await page.goto(path);
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  }
  expect(clientErrors).toEqual([]);
});

test('genuine image-to-report workflow', async ({ page }) => {
  test.skip(process.env.PESDUO_LIVE_MODEL !== '1', 'A running local vision model is required.');
  const name = 'Browser Warehouse ' + Date.now();
  await page.goto('/datasets');
  await page.getByLabel('Dataset name').fill(name);
  await page.getByLabel('Images', { exact: true }).fill('1');
  await page.getByRole('button', { name: 'Generate dataset' }).click();
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole('heading', { name: 'Ground truth' })).toBeVisible();
  const original = page.getByRole('img', { name: /warehouse shelf scene/i });
  await expect(original).toBeVisible();
  await expect.poll(() => original.evaluate(image => (image as HTMLImageElement).naturalWidth)).toBe(800);
  await page.getByLabel('Segmentation overlay').check();
  await expect(page.locator('img.overlay')).toBeVisible();
  const zipPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export dataset' }).click();
  expect((await zipPromise).suggestedFilename()).toMatch(/\.zip$/);
  await page.goto('/models');
  const baseline = page.locator('.connection').first();
  const verify = baseline.getByRole('button', { name: 'Verify image input' });
  const reverify = baseline.getByRole('button', { name: 'Verify again' });
  await verify.or(reverify).click();
  await expect(reverify).toBeVisible({ timeout: 55_000 });
  await page.goto('/evaluations');
  await page.getByLabel('Dataset', { exact: true }).selectOption({ label: name + ' · v1' });
  await page.getByLabel('Vision model').selectOption({ index: 1 });
  await page.getByLabel('Maximum questions').fill('3');
  await page.getByRole('button', { name: 'Run evaluation' }).click();
  await expect(page.getByRole('heading', { name: 'Response inspector' })).toBeVisible({ timeout: 63_000 });
  await expect(page.getByText('Raw model response')).toBeVisible();
  await expect(page.getByText('3 eligible', { exact: false })).toBeVisible();
  await page.getByRole('link', { name: 'View blind spots' }).click();
  await expect(page.getByRole('heading', { name: 'Reasoning capability heatmap' })).toBeVisible();
  await page.goto('/reports');
  const row = page.locator('.report-row').filter({ hasText: name });
  const reportPromise = page.waitForEvent('download');
  await row.getByRole('button', { name: 'JSON' }).click();
  expect((await reportPromise).suggestedFilename()).toMatch(/\.json$/);

  await page.goto('/robustness');
  await page.getByLabel('Original dataset', { exact: true }).selectOption({ label: name });
  await page.getByRole('button', { name: 'Generate variant' }).click();
  await expect(page.getByRole('img', { name: 'Variant warehouse scene 1' })).toBeVisible();
  await page.getByRole('link', { name: 'Evaluate variant' }).click();
  await page.getByLabel('Vision model').selectOption({ index: 1 });
  await page.getByLabel('Maximum questions').fill('3');
  await page.getByRole('button', { name: 'Run evaluation' }).click();
  await expect(page.getByRole('heading', { name: 'Response inspector' })).toBeVisible({ timeout: 45_000 });
  await page.goto('/robustness');
  await page.getByLabel('Variant dataset').selectOption({ label: name.slice(0, 45) + ' · Reduced brightness 1' });
  await page.getByLabel('Original run', { exact: true }).selectOption({ index: 1 });
  await page.getByLabel('Variant run', { exact: true }).selectOption({ index: 1 });
  await expect(page.getByText('Paired scored', { exact: true })).toBeVisible();
  const pairPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export comparison' }).click();
  expect((await pairPromise).suggestedFilename()).toMatch(/paired.*\.json$/);
});
