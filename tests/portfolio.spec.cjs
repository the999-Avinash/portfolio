const { test, expect } = require('@playwright/test');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const url = pathToFileURL(path.resolve(__dirname, '../index.html')).href;

test('desktop portfolio renders and filters projects', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(url);
  await expect(page.locator('h1')).toContainText('Beyond the');
  await expect(page.locator('.project:visible')).toHaveCount(7);
  await page.getByRole('button', { name: 'AI', exact: true }).click();
  await expect(page.locator('.project:visible')).toHaveCount(1);
  await expect(page.locator('.project:visible')).toContainText('Music Generation System');
  await page.getByRole('button', { name: 'All', exact: true }).click();
  await expect(page.locator('.project:visible')).toHaveCount(7);
  expect(errors).toEqual([]);
});

test('mobile layout fits viewport and honors reduced motion', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(url);
  await expect(page.getByRole('link', { name: 'Explore my work' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.getByRole('link', { name: 'Explore my work' }).click();
  await expect(page).toHaveURL(/#work$/);
});
