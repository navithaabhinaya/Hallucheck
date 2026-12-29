import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const SHOTS = process.env.SCREENSHOTS // set to a folder to save a picture of each state

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` })
}

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' | ')}`)).toEqual([])
}

const verify = (page: Page) => page.getByRole('button', { name: 'Verify', exact: true })
const tile = async (page: Page, name: string) =>
  Number(await page.locator('.tile', { hasText: name }).locator('strong').textContent())

async function fillCode(page: Page, spec: string, code: string, tests = '') {
  await page.getByLabel('Spec *').fill(spec)
  await page.getByLabel('Python code').fill(code)
  await page.getByLabel(/Test cases/).fill(tests)
}

test('code check: empty state, example, results, filter, evidence, export and trace', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Paste a spec and the code written for it')).toBeVisible()
  await expect(verify(page)).toBeDisabled()
  await accessible(page)
  await shot(page, 'state-empty')

  await page.getByRole('button', { name: 'Load example' }).click()
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Issues found' })).toBeVisible()
  await accessible(page)
  await shot(page, 'code')

  // Tiles, list and agents agree, and the worst findings come first.
  const total = await tile(page, 'All results')
  await expect(page.locator('.finding')).toHaveCount(total)
  expect(await tile(page, 'Fail') + await tile(page, 'Unsupported') + await tile(page, 'Unverified') + await tile(page, 'Pass')).toBe(total)
  await expect(page.locator('.finding').first()).toContainText('requests.post_json()')
  const agents = await page.locator('.right .list p').allTextContents()
  expect(agents.join().match(/(\d+) fail/g)!.reduce((n, m) => n + parseInt(m), 0)).toBe(await tile(page, 'Fail'))

  await page.locator('.tile', { hasText: 'Fail' }).click()
  await expect(page.locator('.finding')).toHaveCount(await tile(page, 'Fail'))
  await page.locator('.tile', { hasText: 'All results' }).click()

  await page.getByRole('button', { name: 'View evidence for requests.post_json()' }).click()
  await expect(page.getByRole('dialog')).toContainText('Line 12')
  await expect(page.locator('.code-view .hit')).toContainText('requests.post_json')
  await accessible(page)
  await shot(page, 'evidence')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export JSON' }).click()
  const report = JSON.parse(await readFile(await (await download).path(), 'utf8'))
  expect(report.findings).toHaveLength(total)

  await page.getByRole('tab', { name: 'Results' }).press('ArrowRight')
  await expect(page.getByRole('tab', { name: 'Agent Trace' })).toBeFocused()
  await expect(page.getByRole('row', { name: /Read the spec Done/ })).toContainText('1')
  await accessible(page)
  await shot(page, 'trace')
})

test('running state shows every agent with its own status', async ({ page }) => {
  await page.goto('/')
  await fillCode(page, 'Write `slow()` SLOW', `import json\ndef slow():\n    return "${Date.now()}"`)
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Checking…' })).toBeVisible()
  await expect(page.locator('li', { hasText: 'Read the spec' }).getByText('Running')).toBeVisible()
  await expect(page.locator('li', { hasText: 'Read the code' }).getByText('Done')).toBeVisible()
  await expect(verify(page)).toBeDisabled()
  await shot(page, 'state-running')
  await expect(page.getByRole('heading', { name: 'No problems found in the checks that ran' })).toBeVisible()
  await expect(page.getByText('0 results could not be verified.')).toBeVisible()
  await shot(page, 'state-no-problems')
})

test('one checker failing gives partial results and a retry', async ({ page }) => {
  await page.goto('/')
  await fillCode(page, 'Write `one()` OUTAGE', 'import json\ndef one():\n    return json.dumps(1)')
  await verify(page).click()
  await expect(page.getByText('Some checks did not finish')).toBeVisible()
  await expect(page.getByRole('alert')).toContainText('Scope: ollama request failed')
  await expect(page.getByRole('heading', { name: 'Needs review' })).toBeVisible()
  expect(await tile(page, 'Unverified')).toBe(1)
  expect(await tile(page, 'Pass')).toBeGreaterThan(1)
  await accessible(page)
  await shot(page, 'state-partial')

  const runId = page.locator('dd.mono')
  const before = await runId.getAttribute('title')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(runId).not.toHaveAttribute('title', before!)
  await expect(page.getByText('Some checks did not finish')).toBeVisible()
})

test('claims and citations are checked in document mode', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Document', { exact: true }).click()
  await expect(page.getByText('Fabricated APIs')).toBeHidden()
  await page.getByRole('button', { name: 'Load example' }).click()
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Issues found' })).toBeVisible()
  await expect(page.locator('.finding', { hasText: '2.1 million' })).toContainText('Contradicted')
  await expect(page.locator('.finding', { hasText: 'painted red' })).toContainText('Unsupported')
  await expect(page.locator('.finding', { hasText: '10.1038/nature14539' })).toContainText('the year is 2015, not 2009')
  await expect(page.locator('.right')).toContainText('Claims')
  await expect(page.locator('.right')).toContainText('Citations')
  await accessible(page)
  await shot(page, 'document')
  await page.getByRole('button', { name: /View evidence for The bridge cost/ }).click()
  await expect(page.getByRole('dialog')).toContainText('cost 1.2 million crowns')
})

test('a pasted source gives line numbers, and blank text is no source', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Document', { exact: true }).click()
  await expect(page.getByLabel('Source text')).toBeHidden()
  await page.getByText('Paste text', { exact: true }).click()
  await expect(page.getByLabel(/Source document/)).toBeHidden()
  await page.getByRole('checkbox', { name: /Citations/ }).uncheck()
  await page.getByLabel('AI-written text').fill('The bridge cost 2.1 million crowns.')
  await page.getByLabel('Source text').fill('The Marrow Bridge.\n\nThe bridge cost 1.2 million crowns.')
  await verify(page).click()
  await expect(page.locator('.finding')).toContainText('Contradicted')
  await page.getByRole('button', { name: /View evidence/ }).click()
  await expect(page.getByRole('dialog')).toContainText('Line 3')
  await expect(page.getByRole('dialog')).toContainText('cost 1.2 million crowns')
  await accessible(page)
  await shot(page, 'pasted-evidence')
  await page.keyboard.press('Escape')

  await page.getByLabel('Source text').fill('  \n ')
  await verify(page).click()
  await expect(page.locator('.finding')).toContainText('No source document was given')
  await expect(page.getByRole('button', { name: 'Copy fix prompt' })).toBeHidden()

  // Each way keeps its own input, and only the chosen one is sent.
  await page.getByLabel('Source text').fill('The bridge cost 1.2 million crowns.')
  await page.getByText('Upload file', { exact: true }).click()
  await verify(page).click()
  await expect(page.locator('.finding')).toContainText('No source document was given')
  await page.getByText('Paste text', { exact: true }).click()
  await expect(page.getByLabel('Source text')).toHaveValue('The bridge cost 1.2 million crowns.')
})

test('the fix prompt is copied for code and documents', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const copied = async () => {
    await page.getByRole('button', { name: 'Copy fix prompt' }).click()
    await expect(page.getByText('Copied', { exact: true })).toBeVisible()
    return page.evaluate(() => navigator.clipboard.readText())
  }
  await page.goto('/')
  await page.getByRole('button', { name: 'Load example' }).click()
  const [spec, code] = [await page.getByLabel('Spec *').inputValue(), await page.getByLabel('Python code').inputValue()]
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Issues found' })).toBeVisible()
  // The prompt is about what was checked, not about later edits.
  await page.getByLabel('Python code').fill('edited later')
  const forCode = await copied()
  for (const part of [spec, code.trim(), 'requests.post_json()', 'Code, line 12:', 'please check', 'Change nothing else in the code.']) expect(forCode).toContain(part)
  expect(forCode).not.toContain('edited later')

  await page.getByText('Document', { exact: true }).click()
  await page.getByRole('button', { name: 'Clear' }).click()
  await page.getByRole('button', { name: 'Load example' }).click()
  await verify(page).click()
  await expect(page.locator('.finding', { hasText: '2.1 million' })).toBeVisible()
  const forText = await copied()
  for (const part of ['2.1 million', 'cost 1.2 million crowns', 'the year is 2015, not 2009', 'Change nothing else in the text.']) expect(forText).toContain(part)

  // A browser that refuses is reported, not ignored.
  await page.evaluate(() => { navigator.clipboard.writeText = () => Promise.reject(new Error('denied')) })
  await page.getByRole('button', { name: 'Copy fix prompt' }).click()
  await expect(page.getByText('The browser did not allow copying')).toBeVisible()
})

test('citations alone, and claims without a source are unverified', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Document', { exact: true }).click()
  await page.getByLabel('AI-written text').fill('The tower opened in 1950. See 10.1234/nothing-here for more.')
  await page.getByRole('checkbox', { name: /Claims/ }).uncheck()
  await verify(page).click()
  await expect(page.locator('.finding')).toHaveCount(1)
  await expect(page.locator('.finding')).toContainText('not proof that the reference is fake')
  await page.getByRole('checkbox', { name: /Claims/ }).check()
  await page.getByRole('checkbox', { name: /Citations/ }).uncheck()
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Needs review' })).toBeVisible()
  await expect(page.locator('.finding').first()).toContainText('No source document was given')
})

test('errors say what is wrong and keep the input', async ({ page }) => {
  await page.goto('/')
  await fillCode(page, 'Write `f()`', 'def f(): ...', '{oops')
  await verify(page).click()
  await expect(page.getByRole('alert')).toContainText('not valid JSON')
  await expect(page.getByLabel('Spec *')).toHaveValue('Write `f()`')

  await page.getByText('Document', { exact: true }).click()
  await page.getByLabel(/Source document/).setInputFiles({ name: 'scan.pdf', mimeType: 'application/pdf', buffer: Buffer.from('junk') })
  await page.getByLabel('AI-written text').fill('The bridge is very old.')
  await verify(page).click()
  await expect(page.getByRole('alert')).toContainText('The PDF could not be read')
  await expect(page.getByLabel('AI-written text')).toHaveValue('The bridge is very old.')

  await page.route('**/checks/**', (route) => route.abort())
  await verify(page).click()
  await expect(page.getByRole('alert')).toContainText('Start it with ./start.sh')
  await accessible(page)
  await shot(page, 'state-error')
})

test('a syntax error is a failure and skips the other checks', async ({ page }) => {
  await page.goto('/')
  await fillCode(page, 'Write `f()`', 'def f(:\n  pass')
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Issues found' })).toBeVisible()
  await expect(page.locator('.finding')).toHaveCount(1)
  await expect(page.getByText('Not run: syntax error')).toHaveCount(3)
})

test('submitted text is never rendered as HTML', async ({ page }) => {
  await page.goto('/')
  await fillCode(page, 'Write `f()` <img src=x onerror="window.hacked=1">', 'import json\ndef f():\n    json.nope("<img src=x onerror=window.hacked=1>")')
  await verify(page).click()
  await expect(page.locator('.finding').first()).toBeVisible()
  await page.getByRole('button', { name: /View evidence for json.nope/ }).click()
  await expect(page.getByRole('dialog')).toContainText('<img src=x')
  expect(await page.evaluate(() => 'hacked' in window)).toBe(false)
})

test('history, evaluations and settings', async ({ page }) => {
  await page.goto('/#/history')
  const rows = page.locator('tbody tr')
  await expect(rows.first()).toBeVisible()
  const before = await rows.count()
  await accessible(page)
  await shot(page, 'history')
  await rows.first().getByRole('link').click()
  await expect(page.getByRole('link', { name: 'Back to History' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Run Details' })).toBeVisible()
  await page.goto('/#/history')
  await rows.first().getByRole('button', { name: /Delete/ }).click()
  await expect(rows).toHaveCount(before - 1)

  await page.goto('/#/evaluations')
  await expect(page.getByRole('heading', { name: 'Fabricated APIs, false alarms on correct code' })).toBeVisible()
  await accessible(page)
  await shot(page, 'evaluations')

  await page.goto('/#/settings')
  await expect(page.getByRole('heading', { name: 'Model (ollama): ready' })).toBeVisible()
  await accessible(page)
  await shot(page, 'settings')
  await page.getByRole('button', { name: 'Clear cache' }).click()
  await expect(page.getByText(/Cleared \d+ cached/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Clear cache' })).toBeDisabled()
})

test('layout adapts at 1200 and 900 pixels without sideways scrolling', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Load example' }).click()
  await verify(page).click()
  await expect(page.getByRole('heading', { name: 'Issues found' })).toBeVisible()
  const box = async (selector: string) => (await page.locator(selector).first().boundingBox())!
  for (const [width, name] of [[1440, 'wide'], [1100, 'medium'], [800, 'narrow'], [390, 'phone']] as const) {
    await page.setViewportSize({ width, height: 900 })
    const [form, results, right] = [await box('form'), await box('.tabs'), await box('.right')]
    if (width >= 1200) expect(right.x).toBeGreaterThan(results.x + results.width - 1)
    else expect(right.y).toBeGreaterThan(results.y + results.height)
    if (width < 900) expect(results.y).toBeGreaterThan(form.y + form.height - 1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
    await shot(page, `layout-${name}`)
  }
})

test('no text is smaller than 13px, and everything works from the keyboard', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Load example' }).click()
  await page.getByLabel(/Test cases/).focus()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('checkbox', { name: /Fabricated APIs/ })).toBeFocused()
  for (let i = 0; i < 4; i++) await page.keyboard.press('Tab')
  await expect(verify(page)).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Issues found' })).toBeVisible()
  const small = await page.evaluate(() => [...document.querySelectorAll('body *')]
    .filter((e) => e.textContent?.trim() && parseFloat(getComputedStyle(e).fontSize) < 13).map((e) => e.outerHTML.slice(0, 80)))
  expect(small).toEqual([])
})
