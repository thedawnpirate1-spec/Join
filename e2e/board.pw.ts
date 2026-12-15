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
  await register(page, email, password);
  await login(page, email, password);
  await saveTask(page, 'Check member persistence');
  await expect(page.getByText('Plan the portfolio relaunch')).toHaveCount(0);
  const card = page.getByRole('button', { name: 'Check member persistence' });
  await card.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByLabel('Status')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(card).toBeFocused();
  await page.keyboard.press('Space');
  await dialog.getByLabel('Status').selectOption('done');
  await dialog.getByRole('button', { name: 'Move', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await page.reload();
  await expect(
    page
      .locator('.board-column')
      .filter({ has: page.getByRole('heading', { name: 'Done' }) })
      .getByText('Check member persistence'),
  ).toBeVisible();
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

async function register(page: Page, email: string, password: string) {
  await page.goto('/join/signup');
  await page.getByPlaceholder('Name', { exact: true }).fill('Test Member');
  await page.getByPlaceholder('Email').fill(email);
  await page.locator('label[for="privacy-checkbox"]').click();
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(page.getByText(/Check your inbox/)).toBeVisible();
  await openMail(page, email, 'Activate account', password);
  await page.getByText('Back to login').click();
}

async function login(page: Page, email: string, password: string) {
  await page.getByPlaceholder('Email').fill(email);
  await page.getByPlaceholder('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Log in', exact: true }).click();

  await expect(page).toHaveURL(/\/summary$/);
}

async function profile(page: Page) {
  await page.getByTitle('User Profile').click();
  await page.getByRole('link', { name: 'My profile' }).click();
  await expect(page.getByLabel('Display name')).toBeVisible();
}

async function logout(page: Page) {
  await page.getByTitle('User Profile').click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL(/\/login$/);
}

test('two members switch boards, reset a password and remove only one account', async ({
  page,
}) => {
  test.setTimeout(60000);
  const first = 'first-' + Date.now() + '@example.com';
  const second = 'second-' + Date.now() + '@example.com';
  const password = 'Private-test-1234';
  const changed = 'Updated-test-4567';
  await register(page, first, password);
  await login(page, first, password);
  await saveTask(page, 'First private task');
  const tab = await page.context().newPage();
  await tab.goto('/join/board');
  await expect(tab.getByText('First private task')).toBeVisible();
  await logout(page);
  await expect(tab).toHaveURL(/\/login$/);
  await expect(tab.getByText('First private task')).toHaveCount(0);
  await tab.close();
  await register(page, second, password);
  await login(page, second, password);
  await saveTask(page, 'Second private task');
  await expect(page.getByText('First private task')).toHaveCount(0);
  await profile(page);
  await page.getByLabel('Display name').fill('New Member');
  await page.getByRole('button', { name: 'Save name' }).click();
  await expect(page.getByText('Name saved.')).toBeVisible();
  await logout(page);
  await page.getByText('Forgot password?').click();
  await page.getByLabel('Email', { exact: true }).fill(second);
  await page.getByRole('button', { name: 'Send reset link' }).click();
  await expect(page.getByText(/If an active account/)).toBeVisible();
  await openMail(page, second, 'Save password', changed);
  await page.getByText('Back to login').click();
  await login(page, second, changed);
  await profile(page);
  await expect(page.getByLabel('Display name')).toHaveValue('New Member');
  await page.getByRole('button', { name: 'Delete account' }).click();
  const remove = page.getByRole('button', { name: 'Permanently delete account' });
  await expect(remove).toBeDisabled();
  await page.getByLabel('Current password').fill(changed);
  await page.getByLabel('Type DELETE').fill('DELETE');
  await remove.click();
  await expect(page).toHaveURL(/\/login$/);
  await login(page, first, password);
  await page.getByRole('link', { name: /Board/i }).click();
  await expect(page.getByText('First private task')).toBeVisible();
  await expect(page.getByText('Second private task')).toHaveCount(0);
});

test('team invitation opens a shared board without changing the private tab', async ({
  page,
  browser,
}) => {
  test.setTimeout(75000);
  const first = 'studio-' + Date.now() + '@example.com';
  const second = 'artist-' + Date.now() + '@example.com';
  const password = 'Join-Studio-123';
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const artist = await context.newPage();
  const failures: string[] = [];
  for (const tab of [artist, page])
    tab.on('response', (response) => {
      if (response.status() >= 500) failures.push(response.url());
    });
  const workspaces = (p: Page) => p.getByRole('link', { name: 'Workspaces' });
  await register(artist, second, password);
  await register(page, first, password);
  await login(page, first, password);
  await workspaces(page).click();
  await expect(page.getByText('Current workspace \u00b7 Only you')).toBeVisible();
  await page.getByLabel('Team name').fill('Studio North');
  await page.getByRole('button', { name: 'Create team' }).click();
  await page.getByLabel('Invite by email').fill(second);
  await page.getByRole('button', { name: 'Send invitation' }).click();
  await expect(page.getByText(/Invitation sent/)).toBeVisible();
  await page.getByRole('button', { name: 'Open team board' }).click();
  await saveTask(page, 'Shared studio task');

  await workspaces(page).click();
  await page.getByRole('button', { name: 'Manage' }).click();
  await page.getByRole('button', { name: 'Delete team' }).click();
  await page.getByLabel('Type DELETE').fill('DELETE');
  const letter = await artist.request.get('/test-inbox/', { params: { email: second } });
  await artist.goto((await letter.json()).url);
  await expect(artist).toHaveURL(/\/login$/);
  await artist.getByPlaceholder('Email').fill(second);
  await artist.getByPlaceholder('Password', { exact: true }).fill(password);
  await artist.getByRole('button', { name: 'Log in', exact: true }).click();
  await expect(artist.getByText(/invited you/)).toBeVisible();
  await expect(artist.getByText('Studio North', { exact: true })).toBeVisible();
  await artist.getByRole('button', { name: 'Join team' }).click();
  await expect(artist).toHaveURL(/\/summary$/);
  await artist.getByRole('link', { name: /Board/i }).click();
  await expect(artist.getByText('Shared studio task')).toBeVisible();
  await page.getByRole('button', { name: 'Confirm deletion' }).click();
  await expect(page.getByText(/The team changed/)).toBeVisible();
  await expect(page.getByText(/Owner.*2 people/)).toBeVisible();
  await page.getByRole('button', { name: 'Open team board' }).click();
  await expect(page).toHaveURL(/\/summary$/);
  await page.getByRole('link', { name: /Board/i }).click();
  // The second editor keeps an unsaved draft while the first moves the card.
  await artist.getByRole('button', { name: 'Shared studio task' }).click();
  const draft = artist.getByRole('dialog');
  await draft.getByRole('button', { name: 'Edit', exact: true }).click();
  await draft.getByPlaceholder('Enter a title').fill('Unsaved draft');
  await page.getByRole('button', { name: 'Shared studio task' }).click();
  await page.getByLabel('Status', { exact: true }).selectOption('done');
  await page.getByRole('button', { name: 'Move', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await draft.getByRole('button', { name: 'Ok', exact: true }).click();
  await expect(draft.getByRole('alert')).toContainText('This task changed');
  await expect(draft.getByPlaceholder('Enter a title')).toHaveValue('Unsaved draft');
  await artist.keyboard.press('Escape');
  await expect(draft).toHaveCount(0);
  const privateTab = await artist.context().newPage();
  await privateTab.goto('/join/board');
  await expect(workspaces(privateTab)).toContainText('Private board');
  await expect(privateTab.getByText('Shared studio task')).toHaveCount(0);
  await artist.reload();
  await expect(artist.getByText('Shared studio task')).toBeVisible();
  await workspaces(artist).click();
  await artist.getByRole('button', { name: 'Manage' }).click();
  await expect(artist.getByLabel('Invite by email')).toHaveCount(0);
  await artist.getByRole('button', { name: 'Leave team' }).click();
  await artist.getByRole('button', { name: 'Confirm exit' }).click();
  await expect(artist.getByText('You left the team.')).toBeVisible();
  await expect(artist.getByRole('button', { name: 'Open team board' })).toHaveCount(0);
  await page.reload();
  await expect(page.getByText('Shared studio task')).toBeVisible();
  await context.close();
  expect(failures).toEqual([]);
});

test('owner changes access and transfers the team to a mobile user', async ({ page, browser }) => {
  test.setTimeout(75000);
  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const password = 'Join-Team-123';
  const owner = 'owner-' + Date.now() + '@example.com';
  const other = 'other-' + Date.now() + '@example.com';
  await register(page, owner, password);
  await register(mobile, other, password);
  await login(page, owner, password);
  await login(mobile, other, password);
  const spaces = (p: Page) => p.getByRole('link', { name: 'Workspaces' });
  const manage = async (p: Page) => {
    await spaces(p).click();
    await p.getByRole('button', { name: 'Manage' }).click();
  };
  const apply = async (p: Page, action: string, expected: string) => {
    await p.getByLabel(/Action for/).selectOption(action);
    if (['remove', 'transfer'].includes(action)) p.once('dialog', (dialog) => dialog.accept());
    const changed = p.waitForResponse((r) => r.url().endsWith('/manage/'));
    await p.getByRole('button', { name: 'Apply' }).click();
    expect((await changed).status()).toBe(204);
    await expect(p.getByRole('status')).toContainText(expected);
  };
  await spaces(page).click();
  await page.getByLabel('Team name').fill('Role test');
  await page.getByRole('button', { name: 'Create team' }).click();
  await page.getByLabel('Invite by email').fill(other);
  await page.getByRole('button', { name: 'Send invitation' }).click();
  await expect(page.getByText(/Invitation sent/)).toBeVisible();
  const letter = await mobile.request.get('/test-inbox/', { params: { email: other } });
  await mobile.goto((await letter.json()).url);
  await mobile.getByRole('button', { name: 'Join team' }).click();
  await saveTask(mobile, 'Read my card');
  await page.reload();
  await page.getByRole('button', { name: 'Manage' }).click();
  await apply(page, 'viewer', 'Role updated');
  await mobile.goto('/join/add-task');
  await expect(mobile).toHaveURL(/\/board$/);
  await expect(spaces(mobile)).toContainText('Read only');
  await expect(mobile.getByRole('link', { name: /Add Task/i })).toHaveCount(0);
  await mobile.getByRole('button', { name: 'Read my card' }).click();
  await expect(mobile.getByLabel('Status', { exact: true })).toBeDisabled();
  await expect(mobile.getByRole('button', { name: /^(Edit|Move|Delete)$/ })).toHaveCount(0);
  await mobile.keyboard.press('Escape');
  await expect(mobile.getByRole('dialog')).toHaveCount(0);
  await mobile.getByRole('link', { name: /Contacts/i }).click();
  await expect(mobile).toHaveURL(/\/contacts$/);
  await expect(mobile.locator('.add-contact-fab, .add-contact-btn-desktop')).toHaveCount(0);
  await apply(page, 'admin', 'Role updated');
  await manage(mobile);
  await expect(mobile.getByLabel('Invite by email')).toBeVisible();
  await expect(mobile.getByLabel(/Action for/)).toHaveCount(0);
  await apply(page, 'transfer', 'Ownership transferred');
  await expect(page.getByLabel('Invite by email')).toHaveCount(0);
  await mobile.reload();
  await mobile.getByRole('button', { name: 'Manage' }).click();
  await apply(mobile, 'remove', 'Member removed');
  await page.reload();
  await expect(page.getByText(/Create a team or open/)).toBeVisible();
  await mobile.close();
});
