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
  await expect(page.locator('.project:visible')).toHaveCount(2);
  await expect(page.locator('.project:visible').filter({hasText:'Music Generation System'})).toHaveCount(1);
  await expect(page.locator('.project:visible').filter({hasText:'NEXUS AI'})).toHaveCount(1);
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

test('contact icons reveal only the selected channel', async ({ page }) => {
  await page.goto(url);
  const email = page.locator('#contact-email');
  const phone = page.locator('#contact-phone');
  const linkedin = page.locator('#contact-linkedin');
  await expect(email).toBeHidden();
  await expect(phone).toBeHidden();
  await page.getByRole('button', {name:'Gmail', exact:true}).click();
  await expect(email).toBeVisible();
  await expect(email.locator('a')).toHaveAttribute('href','mailto:avinashdubey4963@gmail.com');
  await page.getByRole('button', {name:'Phone', exact:true}).click();
  await expect(email).toBeHidden();
  await expect(phone).toBeVisible();
  await expect(phone.locator('a')).toHaveAttribute('href','tel:+919214111405');
  await page.getByRole('button', {name:'LinkedIn', exact:true}).click();
  await expect(phone).toBeHidden();
  await expect(linkedin.locator('a')).toHaveAttribute('href','https://www.linkedin.com/in/avinash-dubey-626941261/');
  await page.getByRole('button', {name:'LinkedIn', exact:true}).click();
  await expect(linkedin).toBeHidden();
});

test('living ocean effects can be switched off and on', async ({page}) => {
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.goto(url);
  const toggle=page.locator('#ocean-toggle');
  await expect(toggle).toHaveAttribute('aria-pressed','false');
  await expect(page.locator('.marine')).toHaveCount(7);
  await expect(page.locator('.jelly')).toHaveCount(2);
  await expect(page.locator('body')).toHaveClass(/ocean-active/);
  await page.getByRole('button',{name:'Gmail',exact:true}).click();
  await expect(page.locator('.bubble-burst').first()).toBeAttached();
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('.ocean-life')).toBeHidden();
  await expect(page.locator('body')).not.toHaveClass(/ocean-active/);
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed','false');
  await expect(page.locator('.ocean-life')).toBeVisible();
});

test('reduced motion disables decorative ocean effects by default',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto(url);
  await expect(page.locator('#ocean-toggle')).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('.ocean-life')).toBeHidden();
  await page.getByRole('button',{name:'Phone',exact:true}).click();
  await expect(page.locator('#contact-phone')).toBeVisible();
  await expect(page.locator('.bubble-burst')).toHaveCount(0);
});

test('background clicks create bubbles and credentials are accessible',async({page})=>{
  await page.emulateMedia({reducedMotion:'no-preference'});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(url);
  await expect(page.locator('link[rel=stylesheet][href="assets/styles.css"]')).toHaveCount(1);
  await expect(page.locator('script[src="assets/app.js"]')).toHaveCount(1);
  await page.locator('#home h1').click();
  await expect(page.locator('.bubble-burst').first()).toBeAttached();
  await page.getByRole('link',{name:'Credentials',exact:true}).click();
  await expect(page.locator('#certifications .credential')).toHaveCount(5);
  await expect(page.locator('#certifications')).toContainText('Agentblazer Champion 2025');
  expect(errors).toEqual([]);
});

test('keyboard navigation and reduced motion remain accessible', async ({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto(url);
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link',{name:'Skip to projects'})).toBeFocused();
  await expect(page.locator('#ocean-toggle')).toBeDisabled();
  await page.getByRole('button',{name:'Gmail',exact:true}).click();
  await expect(page.locator('#contact-email')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#contact-email')).toBeHidden();
  await expect(page.getByRole('button',{name:'Gmail',exact:true})).toBeFocused();
});

test('project catalog includes seven source links and the NEXUS demo and cloud workspace', async ({page}) => {
  await page.goto(url);
  const links = await page.locator('.project a').evaluateAll(nodes => nodes.map(node => node.getAttribute('href')));
  expect(links).toHaveLength(9);
  expect(new Set(links).size).toBe(9);
  expect(links.filter(link => link.startsWith('https://github.com/the999-Avinash/'))).toHaveLength(7);
  expect(links).toContain('assets/nexus-ai/index.html');
  expect(links).toContain('https://nexus-ai-avinash-beta.onrender.com/');
  expect(links.some(link => link.endsWith('/backend-interview-challenge'))).toBeFalsy();
});


test('NEXUS public demo retrieves cited evidence and enforces approval', async ({page})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(url);
  await page.getByRole('link',{name:'Explore NEXUS AI interactive demo'}).click();
  await expect(page).toHaveURL(/assets\/nexus-ai\/index\.html$/);
  await expect(page.getByRole('heading',{name:'Understand code. Review with evidence.'})).toBeVisible();
  await page.getByRole('button',{name:'Run review'}).click();
  await expect(page.locator('#result')).toContainText('auth.py:1-3');
  await expect(page.locator('#result')).toContainText('Review incomplete implementation');
  await expect(page.getByRole('button',{name:'Export JSON'})).toBeDisabled();
  await page.getByRole('button',{name:'Approve report'}).click();
  await expect(page.locator('#state')).toHaveText('Report approved');
  await expect(page.getByRole('button',{name:'Export JSON'})).toBeEnabled();
  await page.getByRole('button',{name:'Try payment query'}).click();
  await expect(page.locator('#result')).toContainText('checkout.py');
  await page.getByRole('button',{name:'Reject report'}).click();
  await expect(page.getByRole('button',{name:'Export JSON'})).toBeDisabled();
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
  expect(errors).toEqual([]);
});
