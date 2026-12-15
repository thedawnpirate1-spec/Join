import { expect, test, type Page } from '@playwright/test';

async function saveTask(page: Page, title: string) {
  await expect(page).toHaveURL(/\/summary$/);
  await page.getByRole('link', { name: /Add Task/i }).click();
  await page.getByPlaceholder('Enter a title').fill(title);
  await page.locator('#task-due-date').fill('2099-12-01');
  await page.getByText('Select task category').click();
  await page.getByText('Technical Task', { exact: true }).click();
  const created = page.waitForResponse(
    (r) => r.url().endsWith('/api/join/tasks/') && r.request().method() === 'POST',
  );
  await page.getByRole('button', { name: /Create Task/i }).click();
  expect((await created).status()).toBe(201);
  await expect(page).toHaveURL(/\/board$/);
  const card = page.getByText(title, { exact: true });
  await expect(card).toBeVisible();
  await page.reload();
  await expect(card).toBeVisible();
}

test('guest saves a card and sees it after a reload', async ({ page }) => {
  await page.goto('/join/');
  await expect(page.getByText(/After 24 hours/)).toBeVisible();
  await page.getByRole('button', { name: 'Guest Log in' }).click();
  await saveTask(page, 'Check guest persistence');
});

test('member signs up, logs in and saves a card on the separate board', async ({ page }) => {
  const email = 'board-' + Date.now() + '@example.com';
  const password = 'Test-only-123!';
  await page.goto('/join/signup');
  await page.getByPlaceholder('Name', { exact: true }).fill('Test Member');
  await page.getByPlaceholder('Email').fill(email);
  await page.locator('label[for="privacy-checkbox"]').click();
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(page.getByText(/Check your inbox/)).toBeVisible();
  await openMail(page, email, 'Activate account', password);
  await page.getByText('Back to login').click();
  await page.getByPlaceholder('Email').fill(email);
  await page.getByPlaceholder('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Log in', exact: true }).click();
  await saveTask(page, 'Check member persistence');
  await expect(page.getByText('Plan the portfolio relaunch')).toHaveCount(0);
});

test('mobile guest sees the reset notice and can open the demo board', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/join/');
  await expect(page.getByText(/After 24 hours/)).toBeVisible();
  await page.getByRole('button', { name: 'Guest Log in' }).click();
  await expect(page).toHaveURL(/\/summary$/);
  await page.getByRole('link', { name: /Board/i }).click();
  await expect(page.getByText('Plan the portfolio relaunch')).toBeVisible();
});

async function openMail(page: Page, email: string, button: string, password: string) {
  const mail = await page.request.get('/test-inbox/', { params: { email } });
  expect(mail.ok()).toBeTruthy();
  await page.goto((await mail.json()).url);
  await page.getByLabel('New password').fill(password);
  await page.getByLabel('Confirm password').fill(password);
  await page.getByRole('button', { name: button }).click();
  await expect(page.getByRole('status')).toContainText(/Email confirmed|Password changed/);
}
