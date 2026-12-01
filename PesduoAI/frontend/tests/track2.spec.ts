import { expect, test } from '@playwright/test';

test('Track 2 verifies three families and a real two-model crate comparison', async ({ page }) => {
  test.skip(process.env.PESDUO_TRACK2 !== '1', 'Requires both local SmolVLM models.');
  test.setTimeout(115_000);
  const local = ['smolvlm-256m', 'smolvlm-500m'];
  await page.goto('/image-families');
  for (const name of ['Warehouse & Logistics', 'Kitchen & Household', 'Board Games & Patterns']) {
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
  }
  await page.goto('/future-scope');
  await expect(page.getByRole('heading', { name: 'Future Scope', exact: true })).toBeVisible();
  await expect(page.getByText('Planned', { exact: true })).toHaveCount(6);
  await page.goto('/models');
  await expect(page.getByRole('button', { name: 'Test Connection' })).toBeDisabled();
  await expect(page.getByLabel('API key')).toHaveAttribute('type', 'password');
  for (const name of local) {
    const card = page.locator('.connection').filter({ has: page.getByRole('heading', { name, exact: true }) });
    await card.getByRole('button', { name: /verify image input|verify again/i }).click();
    await expect(card.getByText('Verified', { exact: true })).toBeVisible({ timeout: 30_000 });
  }
  for (const [family, task] of [
    ['Kitchen & Household', 'How many objects are entirely inside'],
    ['Board Games & Patterns', 'occupy three consecutive cells'],
  ]) {
    await page.goto('/image-families');
    await page.locator('.family-card').filter({ has: page.getByRole('heading', { name: family, exact: true }) })
      .getByRole('link', { name: 'Open Dataset Studio' }).click();
    await expect(page.getByLabel('Image family')).toBeVisible();
    const name = 'Track 2 ' + family + ' ' + Date.now();
    await page.getByLabel('Dataset name').fill(name);
    await page.getByLabel('Images', { exact: true }).fill('1');
    await page.getByRole('button', { name: 'Generate dataset' }).click();
    await expect(page.getByRole('heading', { name: 'Ground truth' })).toBeVisible();
    await expect(page.getByText(task, { exact: false })).toBeVisible();
    await page.getByLabel('Segmentation overlay').check();
    await expect(page.locator('img.overlay')).toBeVisible();
    const zip = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export dataset' }).click();
    expect((await zip).suggestedFilename()).toMatch(/\.zip$/);
    const id = page.url().split('/').at(-1);
    await page.goto('/evaluations?dataset=' + id);
    await page.getByLabel('Vision model').selectOption(local[0]);
    await page.getByRole('button', { name: 'Run evaluation' }).click();
    await expect(page.getByRole('heading', { name: 'Response inspector' })).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText('Raw model response')).toBeVisible();
  }

  await page.goto('/judging-demo');
  await page.getByRole('button', { name: 'Generate judging pair' }).click();
  await expect(page).toHaveURL(/dataset=/);
  await expect(page.getByRole('img', { name: 'Warehouse before moving the crate' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Warehouse after moving the crate' })).toBeVisible();
  await expect(page.getByText('Verified answer · yes')).toBeVisible();
  await expect(page.getByText('Verified answer · no')).toBeVisible();
  const pairLink = page.url();
  const runIds: string[] = [];
  for (const name of local) {
    await page.getByRole('link', { name: 'Evaluate this pair' }).click();
    await page.getByLabel('Vision model').selectOption(name);
    await page.getByRole('button', { name: 'Run evaluation' }).click();
    await expect(page.getByRole('heading', { name: 'Response inspector' })).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText('Raw model response')).toBeVisible();
    runIds.push(page.url().split('/').at(-1)!);
    await page.goto(pairLink);
  }
  await page.getByRole('link', { name: 'Compare both models' }).click();
  await expect(page.getByRole('heading', { name: 'Head-to-head comparison' })).toBeVisible();
  await expect(page.getByText('2 identical questions', { exact: false })).toBeVisible();
  for (const name of local) {
    await expect(page.getByRole('heading', { name: 'Wrong answers · ' + name })).toBeVisible();
  }
  const pending = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download comparison' }).click();
  expect((await pending).suggestedFilename()).toMatch(/model-comparison.*\.json$/);
  const response = await page.request.get('/api/v1/evaluations/compare?left_run_id=' + runIds[0] + '&right_run_id=' + runIds[1]);
  expect(response.ok()).toBeTruthy();
  const evidence = await response.json();
  expect(evidence.paired_scored).toBe(2);
  expect(evidence.models.map((model: {model: {id: string}}) => model.model.id)).toEqual(local);
});
