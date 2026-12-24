import { expect, test, type Page } from '@playwright/test'

const admin = { name: process.env.INITIAL_ADMIN_USERNAME!, password: process.env.INITIAL_ADMIN_PASSWORD! }
const viewer = { name: 'demo-viewer', password: process.env.DEMO_VIEWER_PASSWORD! }
const shots = process.env.SCREENSHOT_DIR
const suffix = Date.now().toString(36)

const PAGES: [path: string, title: string, file: string][] = [
  ['/', 'Overview', 'dashboard'], ['/devices', 'Devices', 'devices'], ['/telemetry', 'Telemetry', 'telemetry'],
  ['/analytics', 'Analytics', 'analytics'], ['/delivery', 'Delivery history', 'delivery'],
  ['/attempts', 'Delivery attempts', 'attempts'], ['/events', 'Connection events', 'events'],
  ['/sync', 'Synchronization sessions', 'sync'], ['/users', 'Users', 'users'], ['/roles', 'Roles and permissions', 'roles'],
  ['/settings', 'Settings', 'settings'], ['/audit', 'Audit log', 'audit'], ['/system', 'System status', 'system'],
]

async function login(page: Page, user = admin) {
  await page.goto('/')
  await page.getByLabel('Username').fill(user.name)
  await page.getByLabel('Password').fill(user.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
}

async function settled(page: Page) {
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('status').filter({ hasText: 'Loading' })).toHaveCount(0)
  await page.waitForTimeout(400) // chart animation
}

test('wrong password shows an error', async ({ page }) => {
  await page.goto('/')
  if (shots) await page.screenshot({ path: `${shots}/web_login.png` })
  await page.getByLabel('Username').fill(admin.name)
  await page.getByLabel('Password').fill('definitely-wrong')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toHaveText('Incorrect username or password.')
})

test('every page opens without errors and fits the desktop and the phone', async ({ page }) => {
  const problems: string[] = []
  page.on('console', (m) => m.type() === 'error' && problems.push(m.text()))
  page.on('pageerror', (e) => problems.push(String(e)))
  page.on('response', (r) => r.status() >= 400 && problems.push(`${r.status()} ${r.url()}`))
  test.setTimeout(120_000)
  await login(page)
  for (const [width, height, kind] of [[1440, 900, 'web'], [390, 844, 'phone']] as const) {
    await page.setViewportSize({ width, height })
    for (const [path, title, file] of PAGES) {
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()
      await settled(page)
      await expect(page.getByRole('button', { name: 'Retry' })).toHaveCount(0) // shown only for a failed request
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      expect(overflow, `${kind} ${path} is wider than the screen`).toBeLessThanOrEqual(0)
      if (shots) await page.screenshot({ path: `${shots}/${kind}_${file}.png`, fullPage: kind === 'web' && ['/', '/analytics'].includes(path) })
    }
  }
  expect(problems).toEqual([])
})

test('device details show charts and history', async ({ page }) => {
  await login(page)
  await page.goto('/devices')
  await page.getByRole('link', { name: /SIM-GREENHOUSE/ }).first().click()
  await expect(page.getByText('Average delay')).toBeVisible()
  await settled(page)
  await expect(page.locator('svg.recharts-surface').first()).toBeVisible()
  if (shots) await page.screenshot({ path: `${shots}/web_device_details.png`, fullPage: true })
})

test('administrator creates, promotes and blocks a user', async ({ page }) => {
  const name = `web-user-${suffix}`
  await login(page)
  await page.goto('/users')
  await page.getByRole('button', { name: 'Add user' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Username').fill(name)
  await dialog.getByLabel('Email').fill(`${name}@example.test`)
  await dialog.getByLabel(/^Password/).fill(`Pw-${suffix}-${suffix}`)
  await dialog.locator('select[name=role]').selectOption('viewer')
  await dialog.locator('button.primary').click()
  await expect(dialog).toHaveCount(0)

  const row = page.getByRole('row').filter({ hasText: name })
  await row.getByRole('button', { name: 'Role' }).click()
  await dialog.locator('select[name=role]').selectOption('operator')
  await dialog.locator('button.primary').click()
  await expect(row).toContainText('Operator')

  await row.getByRole('button', { name: 'Block' }).click()
  if (shots) await page.screenshot({ path: `${shots}/web_confirm_block.png` })
  await dialog.locator('button.danger').click()
  await expect(row.getByRole('button', { name: 'Activate' })).toBeVisible()
})

test('administrator registers a device and changes its state', async ({ page }) => {
  const uid = `WEB-${suffix}`
  await login(page)
  await page.goto('/devices')
  await page.getByRole('button', { name: 'Add device' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Device UID').fill(uid)
  await dialog.getByLabel('Name').fill('Device from the web client')
  await dialog.locator('button.primary').click()
  await page.getByLabel('Search').fill(uid)
  const row = page.getByRole('row').filter({ hasText: uid })
  await row.getByRole('button', { name: 'Status' }).click()
  await dialog.getByLabel('New status').selectOption('maintenance')
  await dialog.locator('button.primary').click()
  await expect(row).toContainText('Maintenance')
})

test('viewer sees monitoring but no administration', async ({ page }) => {
  await login(page, viewer)
  await expect(page.getByRole('link', { name: 'Telemetry' })).toBeVisible()
  for (const hidden of ['Users', 'Settings', 'Audit log']) await expect(page.getByRole('link', { name: hidden })).toHaveCount(0)
  await page.goto('/users')
  await expect(page.getByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
  await page.goto('/devices')
  await expect(page.getByRole('button', { name: 'Add device' })).toHaveCount(0)
})

test('telemetry filters narrow the list', async ({ page }) => {
  await login(page)
  await page.goto('/telemetry')
  await page.getByLabel('message_uid').fill('SIM-LAB')
  await expect(page.getByRole('row').filter({ hasText: 'SIM-LAB' }).first()).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: 'SIM-GREENHOUSE' })).toHaveCount(0)
})

test('logout and an invalid session return to the login page', async ({ page }) => {
  await login(page)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
  await page.goto('/users')
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
})
