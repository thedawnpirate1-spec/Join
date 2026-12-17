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
  await page.getByRole('button', { name: 'Check guest persistence' }).click();
  await expect(page.getByRole('dialog').getByLabel('Status')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Activity', exact: true })).toHaveCount(0);
});

test('signed-in member creates and moves a task with activity on a private board', async ({
  page,
}) => {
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
  await expect(dialog.getByRole('heading', { name: 'Comments' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Workspaces' })).toContainText('Private board');
  const activity = dialog.getByRole('button', { name: 'Activity', exact: true });
  await expect(activity).toHaveAttribute('aria-expanded', 'false');
  await activity.press('Enter');
  const events = dialog.getByRole('list', { name: 'Task activity' }).getByRole('listitem');
  await expect(events).toHaveCount(1);
  await expect(events.first()).toContainText('Test Member created this task in To do');
  await expect(events.first().locator('time')).toHaveAttribute('datetime', /T/);
  await page.route('**/activity/', (route) => route.fulfill({ status: 503 }), { times: 1 });
  await dialog.getByRole('button', { name: 'Refresh activity' }).click();
  await expect(dialog.getByRole('alert')).toContainText('Could not load activity');
  await expect(events).toHaveCount(1);
  await dialog.getByRole('button', { name: 'Refresh activity' }).click();
  await expect(events).toHaveCount(1);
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
  await card.click();
  await activity.click();
  await expect(events).toHaveCount(2);
  await expect(events.first()).toContainText('Test Member moved this task from To do to Done');
  await expect(events.last()).toContainText('created this task');

  // Extend the same disposable task while the original history is still open.
  const tasks = await page.request.get('/api/join/tasks/');
  const [task] = await tasks.json();
  const csrf = (await page.context().cookies()).find((cookie) => cookie.name === 'join_csrf');
  for (let position = 1; position <= 19; position++) {
    const moved = await page.request.patch('/api/join/tasks/' + task.id + '/', {
      headers: { 'X-CSRFToken': csrf!.value },
      data: { position, version: task.version + position - 1 },
    });
    expect(moved.status()).toBe(200);
  }
  await expect(events).toHaveCount(2);
  await activity.click();
  await activity.click();
  await expect(events).toHaveCount(20);
  await expect(events.first()).toContainText('from position 19 to 20');
  const older = dialog.getByRole('button', { name: 'Load older activity' });
  await page.route('**/activity/?before=*', (route) => route.fulfill({ status: 503 }), {
    times: 1,
  });
  await older.click();
  await expect(dialog.getByRole('alert')).toContainText('Could not load activity');
  await expect(events).toHaveCount(20);
  await older.click();
  await expect(events).toHaveCount(21);
  await expect(events.last()).toContainText('created this task');
  await expect(older).toHaveCount(0);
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
  await page.getByRole('button', { name: 'Shared studio task' }).click();
  const discussion = page.getByRole('dialog');
  const picker = discussion.getByRole('button', { name: '@ Mention' });
  await discussion.getByLabel('Add a comment').fill('Review soon');
  await picker.click();
  await discussion.getByRole('button', { name: /Test Member . member #\d+/ }).click();
  await artist.getByRole('button', { name: 'Leave team' }).click();
  await artist.getByRole('button', { name: 'Confirm exit' }).click();
  await expect(artist.getByText('You left the team.')).toBeVisible();
  await discussion.getByRole('button', { name: 'Post comment' }).click();
  await expect(discussion.getByRole('alert')).toContainText('Select mentions again');
  await expect(discussion.getByLabel('Add a comment')).toHaveValue('Review soon');
  await expect(discussion.getByRole('article')).toHaveCount(0);
  await expect(discussion.getByRole('button', { name: /Remove mention/ })).toHaveCount(0);
  await picker.click();
  await expect(discussion.getByText('No other teammates available.')).toBeVisible();
  await discussion.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(discussion.getByLabel('Add a comment')).toBeFocused();
  await expect(artist.getByRole('button', { name: 'Open team board' })).toHaveCount(0);
  await page.reload();
  await expect(page.getByText('Shared studio task')).toBeVisible();
  await context.close();
  expect(failures).toEqual([]);
});

test('owner changes access and transfers the team to a mobile user', async ({ page, browser }) => {
  test.setTimeout(75000);
  const mobile = await browser.newPage({ hasTouch: true, viewport: { width: 390, height: 844 } });
  const password = 'Join-Team-123';
  const owner = 'owner-' + Date.now() + '@example.com';
  const other = 'other-' + Date.now() + '@example.com';
  await register(page, owner, password);
  await register(mobile, other, password);
  await login(page, owner, password);
  await login(mobile, other, password);
  const spaces = (p: Page) => p.getByRole('link', { name: 'Workspaces' });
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
  const card = mobile.getByRole('button', { name: 'Read my card' });
  await card.focus();
  await mobile.keyboard.press('Enter');
  const dialog = mobile.getByRole('dialog');
  await expect(dialog.getByText('No comments yet.')).toBeVisible();
  const editor = dialog.getByLabel('Add a comment');
  const post = dialog.getByRole('button', { name: 'Post comment' });
  await expect(post).toBeDisabled();
  await editor.press('Shift+Tab');
  const region = dialog.getByRole('region', { name: 'Comments' });
  await expect(region).toBeVisible();
  await expect(region).not.toBeFocused();
  await mobile.keyboard.press('Tab');
  await expect(editor).toBeFocused();
  const text = '<b>Plain text</b>\n' + 'x'.repeat(1700);
  await editor.fill(text);
  const mention = dialog.getByRole('button', { name: '@ Mention' });
  await mention.click();
  const choice = dialog.getByRole('button', { name: /Test Member . owner #\d+/ });
  await expect(choice).toBeVisible();
  await expect(dialog.getByRole('group', { name: 'Team members' }).getByRole('button')).toHaveCount(
    1,
  );
  await mobile.keyboard.press('Escape');
  await expect(editor).toBeFocused();
  await expect(editor).toHaveValue(text);
  await expect(choice).toHaveCount(0);
  await mention.tap();
  await choice.tap();
  const removeMention = dialog.getByRole('button', { name: /Remove mention Test Member #/ });
  await removeMention.tap();
  await expect(removeMention).toHaveCount(0);
  await editor.press('Tab');
  await expect(post).toBeFocused();
  await mobile.keyboard.press('Tab');
  await expect(mention).toBeFocused();
  await mobile.keyboard.press('Enter');
  await expect(choice).toBeVisible();
  await mobile.keyboard.press('Tab');
  await expect(choice).toBeFocused();
  await mobile.keyboard.press('Enter');
  await expect(removeMention).toBeVisible();
  await expect(editor).toBeFocused();
  await mobile.keyboard.press('Tab');
  await expect(post).toBeFocused();
  await mobile.keyboard.press('Enter');
  await expect(editor).toHaveValue('');
  await expect(editor).toBeFocused();
  const comment = dialog.getByRole('article');
  await expect(comment.locator('p')).toHaveText(text);
  await expect(comment.locator('b')).toHaveCount(0);
  await expect(comment.getByText(/@Test Member #\d+/)).toBeVisible();
  await expect(comment.locator('strong')).toHaveText('Test Member');
  await expect(comment.locator('time')).toHaveAttribute('datetime', /T\d\d:/);
  expect(await comment.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  for (const viewport of [
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await mobile.setViewportSize(viewport);
    for (const control of [editor, mention, post]) {
      const clear = await control.evaluate((element) => {
        element.scrollIntoView({ block: 'nearest' });
        const rect = element.getBoundingClientRect();
        const x = rect.left + rect.width / 2;
        return [rect.top + 2, rect.bottom - 2].every((y) =>
          element.contains(document.elementFromPoint(x, y)),
        );
      });
      expect(clear, control.toString() + ' at ' + viewport.width).toBe(true);
    }
  }
  await mobile.setViewportSize({ width: 390, height: 844 });
  await mobile.keyboard.press('Escape');
  await expect(card).toBeFocused();
  await page.reload();
  await page.getByRole('button', { name: 'Manage' }).click();
  await card.click();
  await editor.fill('Keep this draft');
  await apply(page, 'viewer', 'Role updated');
  await mobile.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(spaces(mobile)).toContainText('Read only');
  await expect(dialog.getByLabel('Your draft')).toHaveValue('Keep this draft');
  await expect(dialog.getByLabel('Your draft')).toHaveJSProperty('readOnly', true);
  await expect(
    dialog.getByRole('button', { name: /^(Edit|Move|Delete|Post comment|@ Mention)$/ }),
  ).toHaveCount(0);
  await expect(dialog.getByLabel('Status', { exact: true })).toBeDisabled();
  await mobile.keyboard.press('Escape');
  await mobile.goto('/join/add-task');
  await expect(mobile).toHaveURL(/\/board$/);
  await expect(spaces(mobile)).toContainText('Read only');
  await expect(mobile.getByRole('link', { name: /Add Task/i })).toHaveCount(0);
  await mobile.getByRole('button', { name: 'Read my card' }).click();
  await expect(mobile.getByLabel('Status', { exact: true })).toBeDisabled();
  await dialog.getByRole('button', { name: 'Activity', exact: true }).tap();
  const timeline = dialog.getByRole('list', { name: 'Task activity' });
  await expect(timeline).toContainText('Test Member created this task');
  expect(await timeline.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await expect(comment.locator('p')).toHaveText(text);
  await expect(editor).toHaveCount(0);
  await expect(post).toHaveCount(0);
  await expect(mention).toHaveCount(0);
  await expect(mobile.getByRole('button', { name: /^(Edit|Move|Delete)$/ })).toHaveCount(0);
  await mobile.keyboard.press('Escape');
  await expect(mobile.getByRole('dialog')).toHaveCount(0);
  await mobile.getByRole('link', { name: /Contacts/i }).click();
  await expect(mobile).toHaveURL(/\/contacts$/);
  await expect(mobile.locator('.add-contact-fab, .add-contact-btn-desktop')).toHaveCount(0);
  await spaces(mobile).click();
  await mobile.getByRole('button', { name: 'Team projects' }).click();
  await expect(mobile.getByText('No projects yet.')).toBeVisible();
  await expect(mobile.getByLabel('Project name')).toHaveCount(0);
  await apply(page, 'admin', 'Role updated');
  await mobile.reload();
  await mobile.getByRole('button', { name: 'Team projects' }).click();
  await expect(mobile.getByLabel('Project name')).toBeVisible();
  await mobile.getByRole('button', { name: 'Manage' }).click();
  await expect(mobile.getByLabel('Invite by email')).toBeVisible();
  await expect(mobile.getByLabel(/Action for/)).toHaveCount(0);
  const staleTab = await page.context().newPage();
  await staleTab.goto('/join/workspaces');
  await staleTab.getByRole('button', { name: 'Open team board' }).click();
  await expect(spaces(staleTab)).toContainText('Role test');
  await apply(page, 'transfer', 'Ownership transferred');
  await staleTab.getByRole('link', { name: /Board/i }).click();
  await expect(staleTab).toHaveURL(/\/board$/);
  await staleTab.reload();
  await staleTab.getByRole('button', { name: 'Read my card' }).click();
  const staleDialog = staleTab.getByRole('dialog');
  await expect(staleDialog.getByRole('article').locator('p')).toHaveText(text);
  await expect(staleDialog.getByText(/@Test Member #\d+/)).toBeVisible();
  await staleDialog.getByLabel('Add a comment').fill('Still writing');
  await expect(page.getByLabel('Invite by email')).toHaveCount(0);
  await mobile.reload();
  await mobile.getByRole('button', { name: 'Manage' }).click();
  await apply(mobile, 'remove', 'Member removed');
  await staleDialog.getByRole('button', { name: 'Post comment' }).click();
  await expect(staleDialog.getByRole('alert')).toContainText('Comments unavailable');
  await expect(staleDialog.getByRole('article')).toHaveCount(0);
  await expect(staleDialog.getByLabel('Your draft')).toHaveValue('Still writing');
  await expect(staleDialog.getByRole('button', { name: /^(Edit|Move|Delete)$/ })).toHaveCount(0);
  await staleTab.goto('/join/add-task');
  await expect(staleTab).toHaveURL(/\/workspaces$/);
  await expect(staleTab.getByRole('alert')).toContainText('unavailable');
  await expect(staleTab.getByPlaceholder('Enter a title')).toHaveCount(0);
  await staleTab.getByRole('button', { name: 'Open private board' }).click();
  await expect(staleTab).toHaveURL(/\/summary$/);
  await staleTab.close();
  await page.reload();
  await expect(page.getByText(/Create a team or open/)).toBeVisible();
  await mobile.close();
});

test('private and team projects keep data and tab selections separate', async ({ page }) => {
  test.setTimeout(90000);
  const email = 'projects-' + Date.now() + '@example.com';
  const password = 'Projects-123-join';
  await register(page, email, password);
  await login(page, email, password);
  const spaces = page.getByRole('link', { name: 'Workspaces' });
  const click = async (name: string) => page.getByRole('button', { name, exact: true }).click();
  const project = async (name: string) => {
    await page.getByLabel('Project name', { exact: true }).fill(name);
    await click('Create project');
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
  };
  const board = async (name: string) => {
    await click('Add board');
    await page.getByLabel('Board name', { exact: true }).fill(name);
    await click('Create board');
    await expect(page.getByRole('listitem').filter({ hasText: name })).toBeVisible();
  };
  await spaces.click();
  await click('Private projects');
  await project('Private client');
  await board('Notes');
  await click('Open board');
  await saveTask(page, 'My notes');
  await click('My notes');
  await expect(page.getByRole('dialog').getByLabel('Status')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Comments' })).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(spaces).toContainText('Private client / Notes');
  await logout(page);
  await login(page, email, password);
  await expect(spaces).toContainText('Private board');
  await spaces.click();
  await click('Private projects');
  await click('Open board');
  await expect(spaces).toContainText('Private client / Notes');
  const other = await page.context().newPage();
  await other.goto('/join/board');
  await expect(other.getByRole('link', { name: 'Workspaces' })).toContainText('Private board');
  await expect(other.getByText('My notes')).toHaveCount(0);
  await spaces.click();
  await page.getByLabel('Team name').fill('Studio');
  await click('Create team');
  await click('Team projects');
  await expect(page.getByText('No projects yet.')).toBeVisible();
  await project('Website');
  await board('Design');
  await board('Launch');
  const design = page.getByRole('listitem').filter({ hasText: 'Design' });
  await design.getByRole('button', { name: 'Open board' }).click();
  await saveTask(page, 'Studio task');
  await click('Studio task');
  const dialog = page.getByRole('dialog');
  const editor = dialog.getByLabel('Add a comment');
  const send = dialog.getByRole('button', { name: 'Post comment' });
  await editor.fill('Design feedback');
  await page.route('**/comments/', (route) => route.fulfill({ status: 503 }), { times: 1 });
  await send.click();
  await expect(dialog.getByRole('alert')).toContainText('Could not confirm');
  await expect(editor).toHaveValue('Design feedback');
  await send.click();
  await expect(dialog.getByRole('article')).toContainText('Design feedback');
  await editor.fill('Only for studio');
  await page.keyboard.press('Escape');
  await page.goto('/join/summary');
  await saveTask(page, 'Second task');
  await click('Second task');
  await expect(dialog.getByText('No comments yet.')).toBeVisible();
  await expect(editor).toHaveValue('');
  await page.keyboard.press('Escape');

  const pending = await page.context().newPage();
  await pending.goto('/join/workspaces');
  await pending.getByRole('button', { name: 'Team projects' }).click();
  await pending
    .getByRole('listitem')
    .filter({ hasText: 'Design' })
    .getByRole('button', { name: 'Open board' })
    .click();
  await expect(pending).toHaveURL(/\/summary$/);
  await pending.getByRole('link', { name: /Board/i }).click();
  await pending.getByRole('button', { name: 'Studio task' }).click();
  await expect(pending.getByRole('article')).toContainText('Design feedback');
  await pending.getByLabel('Add a comment').fill('Before archive');
  await expect(page.getByText('My notes')).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await spaces.click();
  await click('Team projects');
  await design.getByRole('button', { name: 'Rename board' }).click();
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    const editor = page.getByLabel('New board name');
    await expect(editor).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
    for (const control of [
      editor,
      design.getByRole('button', { name: 'Save' }),
      design.getByRole('button', { name: 'Cancel' }),
    ]) {
      const box = await control.boundingBox();
      expect(box).toBeTruthy();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(width);
    }
  }
  await page.getByLabel('New board name').fill('Sketches');
  await click('Save');
  await expect(spaces).toContainText('Website / Sketches');
  const sketches = page.getByRole('listitem').filter({ hasText: 'Sketches' });
  page.once('dialog', (d) => d.accept());
  await sketches.getByRole('button', { name: 'Archive board' }).click();
  await pending.getByRole('button', { name: 'Post comment' }).click();
  await expect(pending.getByRole('dialog').getByRole('alert')).toContainText(
    'Comments unavailable',
  );
  await expect(pending.getByRole('article')).toHaveCount(0);
  await expect(pending.getByLabel('Your draft')).toHaveValue('Before archive');
  await pending.close();
  await expect(page.getByRole('alert')).toContainText('unavailable');
  await page.goto('/join/add-task');
  await expect(page).toHaveURL(/\/workspaces$/);
  await click('Team projects');
  await click('Restore board');
  await expect(sketches.getByText('Current board')).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page
    .getByRole('listitem')
    .filter({ hasText: 'Launch' })
    .getByRole('button', { name: 'Open board' })
    .click();
  await expect(spaces).toContainText('Website / Launch');
  await page.getByRole('link', { name: /Board/i }).click();
  await expect(page.getByText('No tasks To do')).toBeVisible();
  await expect(page.getByText('Studio task')).toHaveCount(0);
  await spaces.click();
  await click('Team projects');
  await sketches.getByRole('button', { name: 'Open board' }).click();
  await expect(spaces).toContainText('Website / Sketches');
  await page.getByRole('link', { name: /Board/i }).click();
  await expect(page.getByText('Studio task')).toBeVisible();
  await other.close();
});

test('mention inbox syncs tabs and opens the project task on mobile and desktop', async ({
  page,
  browser,
}) => {
  test.setTimeout(90000);
  const recipient = await browser.newContext({
    hasTouch: true,
    viewport: { width: 320, height: 740 },
  });
  const mobile = await recipient.newPage();
  const password = 'Test-Inbox-123!';
  const owner = 'sender-' + Date.now() + '@example.com';
  const reader = 'recipient-' + Date.now() + '@example.com';
  await register(page, owner, password);
  await register(mobile, reader, password);
  await login(page, owner, password);
  await login(mobile, reader, password);
  const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true });
  const spaces = (p: Page) => p.getByRole('link', { name: 'Workspaces' });
  const bell = (p: Page) => p.getByRole('button', { name: /^Notifications/ });
  await spaces(page).click();
  await page.getByLabel('Team name').fill('Inbox team');
  await button(page, 'Create team').click();
  await page.getByLabel('Invite by email').fill(reader);
  await button(page, 'Send invitation').click();
  await expect(page.getByText(/Invitation sent/)).toBeVisible();
  const mail = await mobile.request.get('/test-inbox/', { params: { email: reader } });
  await mobile.goto((await mail.json()).url);
  await button(mobile, 'Join team').click();
  await expect(mobile).toHaveURL(/\/summary$/);
  await spaces(mobile).click();
  await button(mobile, 'Open private board').click();
  await expect(mobile).toHaveURL(/\/summary$/);
  await page.reload();
  await button(page, 'Team projects').click();
  await page.getByLabel('Project name', { exact: true }).fill('Release');
  await button(page, 'Create project').click();
  await button(page, 'Add board').click();
  await page.getByLabel('Board name', { exact: true }).fill('Launch');
  await button(page, 'Create board').click();
  await button(page, 'Open board').click();
  await saveTask(page, 'Review launch');
  await button(page, 'Review launch').click();

  const send = async (p: Page, text: string) => {
    const dialog = p.getByRole('dialog');
    await dialog.getByLabel('Add a comment').fill(text);
    await button(p, '@ Mention').click();
    await dialog.getByRole('group', { name: 'Team members' }).getByRole('button').click();
    const post = button(p, 'Post comment');
    await p.route(
      '**/comments/',
      (route) =>
        route.fulfill({
          status: 429,
          headers: { 'Retry-After': '2' },
          json: {},
        }),
      { times: 1 },
    );
    await post.tap();
    await expect(dialog.getByText(/Posting limit reached/)).toBeVisible();
    await expect(post).toBeDisabled();
    await expect(dialog.getByLabel('Add a comment')).toHaveValue(text);
    await expect(dialog.getByText('You can try posting again.')).toBeVisible();
    await post.tap();
    await expect(dialog.getByText(text, { exact: true })).toHaveCount(1);
  };
  await expect(page.getByLabel('Add a comment')).toBeVisible();
  // Populate a complete older page before either mention.
  const history = page.getByRole('dialog');
  await page.clock.install();
  for (let i = 1; i <= 30; i++) {
    await history.getByLabel('Add a comment').fill('Earlier ' + i);
    const post = button(page, 'Post comment');
    if (i === 21) {
      const rejected = page.waitForResponse(
        (response) => response.url().endsWith('/comments/') && response.status() === 429,
      );
      await post.press('Enter');
      const delay = Number((await rejected).headers()['retry-after']);
      expect(delay).toBeGreaterThan(0);
      await expect(history.getByText(/Posting limit reached/)).toBeVisible();
      await expect(post).toBeDisabled();
      await expect(history.getByLabel('Add a comment')).toHaveValue('Earlier 21');
      const csrf = (await page.context().cookies()).find((cookie) => cookie.name === 'join_csrf');
      const aged = await page.request.post('/api/join/test-age-posts/', {
        headers: { 'X-CSRFToken': csrf!.value },
      });
      expect(await aged.json()).toEqual({ aged: 20 });
      await page.clock.fastForward(delay * 1000);
      await expect(history.getByText('You can try posting again.')).toBeVisible();
      await post.press('Enter');
    } else {
      await post.click();
    }
    await expect(history.getByText('Earlier ' + i, { exact: true })).toHaveCount(1);
  }
  // Lose the first response after Django has committed, then retry from the same draft.
  await page.route(
    '**/comments/',
    async (route) => {
      const result = await route.fetch();
      expect(result.status()).toBe(201);
      await route.fulfill({ status: 503, body: '{}' });
    },
    { times: 1 },
  );
  const firstSend = page.getByRole('dialog');
  await firstSend.getByLabel('Add a comment').fill('Please review');
  await button(page, '@ Mention').click();
  await firstSend.getByRole('group', { name: 'Team members' }).getByRole('button').click();
  await button(page, 'Post comment').click();
  await expect(firstSend.getByRole('alert')).toContainText('Could not confirm');
  await button(page, 'Post comment').click();
  await expect(firstSend.getByText('Please review', { exact: true })).toHaveCount(1);
  await page.keyboard.press('Escape');
  await expect(bell(page)).toHaveAccessibleName('Notifications, 0 unread');
  const second = await mobile.context().newPage();
  await second.goto('/join/summary');
  await expect(bell(second)).toHaveAccessibleName('Notifications, 1 unread');
  await bell(mobile).tap();
  const inbox = mobile.getByRole('dialog', { name: 'Notifications' });
  await expect(inbox.getByText('Review launch')).toHaveCount(1);
  expect(await inbox.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await button(mobile, 'Mark as read').tap();
  await expect(bell(second)).toHaveAccessibleName('Notifications, 0 unread');
  await button(mobile, 'Open task').tap();
  await expect(spaces(mobile)).toContainText('Release / Launch');
  await expect(mobile.getByRole('dialog', { name: 'Review launch' })).toBeVisible();
  await expect(mobile.getByText('Please review', { exact: true })).toHaveCount(1);
  const target = mobile.locator('article[aria-current="true"]');
  await expect(target).toContainText('Please review');
  await expect(target).toBeFocused();
  await expect(target).toBeInViewport();
  await expect(mobile.getByRole('article')).toHaveCount(1);
  await button(mobile, 'Load earlier comments').tap();
  await expect(mobile.getByRole('article')).toHaveCount(31);
  await expect(mobile.getByText('Earlier 1', { exact: true })).toBeVisible();
  await send(mobile, 'Ready to ship');
  const desktop = await page.context().newPage();
  await desktop.goto('/join/summary');
  await expect(spaces(desktop)).toContainText('Private board');
  await expect(bell(desktop)).toHaveAccessibleName('Notifications, 1 unread');
  await bell(desktop).click();
  // Archive after the inbox is rendered, exactly when Open task resolves the board.
  const [team] = await (await desktop.request.get('/api/join/teams/')).json();
  const headers = { 'X-Join-Team': team.id };
  const [project] = await (await desktop.request.get('/api/join/projects/', { headers })).json();
  const boardUrl = '/api/join/projects/' + project.id + '/boards/' + project.boards[0].id + '/';
  const csrf = (await desktop.context().cookies()).find((cookie) => cookie.name === 'join_csrf');
  const archive = async (archived: boolean) => {
    const changed = await desktop.request.patch(boardUrl, {
      headers: { ...headers, 'X-CSRFToken': csrf!.value },
      data: { archived },
    });
    expect(changed.status()).toBe(200);
  };
  await desktop.route(
    '**/api/join/projects/',
    async (route) => {
      await archive(true);
      await route.continue();
    },
    { times: 1 },
  );
  await button(desktop, 'Open task').click();
  await expect(desktop.getByRole('dialog').getByRole('alert')).toContainText('Could not access');
  await expect(spaces(desktop)).toContainText('Private board');
  await archive(false);
  await button(desktop, 'Refresh').click();
  await expect(button(desktop, 'Mark as read')).toBeVisible();
  await button(desktop, 'Open task').click();
  await expect(spaces(desktop)).toContainText('Release / Launch');
  await expect(desktop.getByRole('dialog', { name: 'Review launch' })).toBeVisible();
  await expect(desktop.locator('article[aria-current="true"]')).toContainText('Ready to ship');
  await expect(desktop.locator('article[aria-current="true"]')).toBeFocused();
  await button(desktop, 'Load earlier comments').click();
  await expect(desktop.getByRole('article')).toHaveCount(31);
  await button(desktop, 'Load earlier comments').click();
  await expect(desktop.getByRole('article')).toHaveCount(32);
  await expect(button(desktop, 'Load earlier comments')).toHaveCount(0);
  await desktop.keyboard.press('Escape');
  await expect(bell(desktop)).toHaveAccessibleName('Notifications, 0 unread');
  await bell(desktop).click();
  const staleInbox = desktop.getByRole('dialog', { name: 'Notifications' });
  await expect(staleInbox.getByText('Review launch')).toBeVisible();
  await button(mobile, 'Delete').tap();
  await expect(mobile.getByRole('dialog')).toHaveCount(0);
  await button(desktop, 'Open task').click();
  await expect(staleInbox.getByRole('alert')).toContainText('Could not access');
  await expect(staleInbox.getByText('Review launch')).toHaveCount(0);
  await button(desktop, 'Refresh').click();
  await expect(staleInbox.getByText('No mentions yet.')).toBeVisible();
  await desktop.keyboard.press('Escape');
  await expect(bell(desktop)).toBeFocused();
  await desktop.close();
  await second.close();
  await mobile.context().close();
});
