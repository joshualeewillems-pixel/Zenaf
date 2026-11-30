/**
 * Campaign Board — real-browser (WebKit) check.
 *
 * Why this exists: PR #547's crown/sky proof was computed geometry in
 * jsdom, and it did not survive the founder's phone. This check renders
 * the ACTUAL board in Playwright's WebKit build (the closest available
 * proxy for iOS Safari) at phone sizes and asserts on the RENDER —
 * bounding boxes read off the painted layout, the medallion's alpha
 * read through a canvas, screenshots written for the eye.
 *
 * It is deliberately OUTSIDE the vitest suite (vitest only includes
 * src/**\/*.test.ts). Run it by hand:
 *
 *   cd frontend
 *   npm i --no-save playwright-core@1.65.1   # plus a WebKit build:
 *   npx playwright-core install webkit       # (or reuse ~/.cache/ms-playwright)
 *   npx vite --config vite.webkit.config.ts  # serves campaign-harness.html on :5199
 *   node src/campaign-board/webkit-check.mjs [outDir]
 *
 * The harness (campaign-harness.html + webkit-harness.tsx) mounts the
 * real CampaignBoardView over a fetch stub with representative board
 * data; the clock is pinned per scenario (morning / deep night) so the
 * Living Sky bodies are deterministic.
 *
 * Assertions (exit 1 on any failure):
 *  - 390×844 and 430×932, morning: the tally key's box AND every tally
 *    definition sit fully inside the viewport; no page-level
 *    horizontal overflow; the sun is in the sky band.
 *  - Same after opening a ground and scrolling the pane to its max:
 *    the crown (title + key) is still fully inside the viewport
 *    (sticky), the scene beneath has scrolled.
 *  - The banner lion's asset has true alpha: canvas-read corners are
 *    transparent, centre opaque (no baked black square).
 *  - 03:30 night: the moon is up inside the frame, stars are drawn,
 *    the sun is gone.
 */
import { webkit } from 'playwright-core'
import fs from 'node:fs'

const BASE = process.env.WEBKIT_CHECK_URL ?? 'http://127.0.0.1:5199/campaign-harness.html'
const OUT = process.argv[2] ?? '/tmp/campaign-board-webkit-check'
fs.mkdirSync(OUT, { recursive: true })

let failures = 0
const check = (label, ok, detail = '') => {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}${detail ? ` — ${detail}` : ''}`)
  if (!ok) failures += 1
}

const browser = await webkit.launch()

async function boardPage({ width, height, when }) {
  const context = await browser.newContext({
    viewport: { width, height },
    timezoneId: 'America/Los_Angeles',
    deviceScaleFactor: 2,
  })
  const page = await context.newPage()
  await page.clock.install({ time: new Date(when) })
  await page.goto(BASE, { waitUntil: 'networkidle' })
  await page.waitForSelector('[data-testid="board-key"]', { timeout: 15000 })
  await page.waitForTimeout(900)
  return { context, page }
}

const measure = (page) =>
  page.evaluate(() => {
    const box = (el) => {
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { x: r.x, y: r.y, width: r.width, height: r.height, right: r.right, bottom: r.bottom }
    }
    const key = document.querySelector('[data-testid="board-key"]')
    const banner = document.querySelector('[data-testid="board-banner"]')
    const defs = {}
    for (const span of key?.querySelectorAll('span') ?? []) {
      const t = span.textContent ?? ''
      if (t.startsWith('= 1 ')) defs[t] = box(span)
    }
    const sc = document.querySelector('[data-split="false"]')
    return {
      innerWidth: window.innerWidth,
      docScrollWidth: document.documentElement.scrollWidth,
      scrollTop: sc ? sc.scrollTop : null,
      frame: box(document.querySelector('[data-testid="board-frame"]')),
      key: box(key),
      defs,
      lion: box(banner?.querySelector('img')),
      lionSrc: banner?.querySelector('img')?.getAttribute('src') ?? null,
      sun: box(document.querySelector('[data-testid="board-sky-sun"]')),
      moon: box(document.querySelector('[data-testid="board-sky-moon"]')),
      starCount: document.querySelectorAll('[data-testid="board-sky-star"]').length,
    }
  })

function checkKeyInside(m, label, width) {
  check(`${label}: key inside viewport`, m.key && m.key.x >= 0 && m.key.right <= width, `key right ${m.key?.right?.toFixed(1)} / ${width}`)
  for (const [name, d] of Object.entries(m.defs)) {
    check(`${label}: tally "${name}" inside`, d.right <= width, `right ${d.right.toFixed(1)}`)
  }
  check(`${label}: no horizontal page overflow`, m.docScrollWidth <= width, `docScrollWidth ${m.docScrollWidth}`)
}

/* Morning, 390×844: rest → ground open → scrolled to max. */
{
  const { context, page } = await boardPage({ width: 390, height: 844, when: '2026-11-30T09:53:00-08:00' })
  let m = await measure(page)
  checkKeyInside(m, '390 rest', 390)
  check('390 rest: sun up in the sky band', !!m.sun && m.sun.y < m.frame.y + m.frame.height * 0.3, m.sun ? `sun y ${m.sun.y.toFixed(1)}` : 'no sun element')
  await page.screenshot({ path: `${OUT}/morning-390.png` })

  const alpha = await page.evaluate(async () => {
    const img = document.querySelector('[data-testid="board-banner"] img')
    const bmp = await createImageBitmap(img)
    const c = document.createElement('canvas')
    c.width = bmp.width
    c.height = bmp.height
    const ctx = c.getContext('2d')
    ctx.drawImage(bmp, 0, 0)
    const corner = ctx.getImageData(2, 2, 1, 1).data
    const centre = ctx.getImageData(bmp.width >> 1, bmp.height >> 1, 1, 1).data
    return { cornerAlpha: corner[3], centreAlpha: centre[3] }
  })
  check('lion medallion: corners transparent (no black square)', alpha.cornerAlpha === 0, `corner alpha ${alpha.cornerAlpha}`)
  check('lion medallion: centre opaque', alpha.centreAlpha === 255, `centre alpha ${alpha.centreAlpha}`)

  await page.click('[data-initiative-ground="i1"]')
  await page.waitForTimeout(500)
  m = await measure(page)
  checkKeyInside(m, '390 ground open', 390)
  await page.evaluate(() => {
    const sc = document.querySelector('[data-split="false"]')
    if (sc) sc.scrollTop = sc.scrollHeight
  })
  await page.waitForTimeout(500)
  m = await measure(page)
  check('390 scrolled: pane actually scrolled', (m.scrollTop ?? 0) > 100, `scrollTop ${m.scrollTop}`)
  check('390 scrolled: crown still on screen', m.key && m.key.y >= 0 && m.key.bottom <= 844, `key y ${m.key?.y?.toFixed(1)}`)
  checkKeyInside(m, '390 scrolled', 390)
  await page.screenshot({ path: `${OUT}/morning-390-scrolled.png` })
  await context.close()
}

/* Morning, 430×932 (Pro Max width). */
{
  const { context, page } = await boardPage({ width: 430, height: 932, when: '2026-11-30T09:53:00-08:00' })
  const m = await measure(page)
  checkKeyInside(m, '430 rest', 430)
  check('430 rest: sun up', !!m.sun)
  await page.screenshot({ path: `${OUT}/morning-430.png` })
  await context.close()
}

/* Deep night, 390×844: moon + stars, no sun. (On 2026-11-30 the moon
   is a daytime crescent — it is not up in the evening; at 03:30 it is
   high in the board's band.) */
{
  const { context, page } = await boardPage({ width: 390, height: 844, when: '2026-12-01T03:30:00-08:00' })
  const m = await measure(page)
  check('night: moon up inside the frame', !!m.moon && m.moon.x >= m.frame.x - 1 && m.moon.right <= m.frame.x + m.frame.width + 1, m.moon ? `moon x ${m.moon.x.toFixed(1)}–${m.moon.right.toFixed(1)}` : 'no moon element')
  check('night: stars drawn', m.starCount > 0, `${m.starCount} stars`)
  check('night: sun gone', !m.sun)
  checkKeyInside(m, 'night', 390)
  await page.screenshot({ path: `${OUT}/night-390.png` })
  await context.close()
}

await browser.close()
console.log(failures === 0 ? '\nALL CHECKS PASSED' : `\n${failures} CHECK(S) FAILED`)
process.exit(failures === 0 ? 0 : 1)
