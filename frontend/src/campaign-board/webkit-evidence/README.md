# Campaign Board — WebKit render evidence (2026-11-30)

Screenshots from Playwright's WebKit build (rev 2388) at 390×844,
deviceScaleFactor 2, timezone America/Los_Angeles, clock pinned per
scenario — the closest available proxy for the founder's iOS Safari.
Regenerate with `../webkit-check.mjs` (see its header for the run
commands); measurements below were read off these renders.

- `before-pre547-paint-390.png` — the PRE-#547 code (81d4c5b) in the
  same harness, 09:53 PT: the tally key is PAINTED half off the right
  edge (fragments of "THE…" and the tally glyphs at the frame's right
  edge — its layout rects report it inside; the paint disagrees, which
  is exactly how jsdom geometry "proved" the old crown), there is no
  sky layer at all, and the lion is a black square astride the ribbon.
  This is the founder's 09:53 PT phone screenshot, symptom for symptom.
- `before-fix-crown-390.png` — current main (c3e778a, post-#547):
  key fully inside (right edge 370.4 of 390), red sun disc painted in
  the sky band — but the lion's box corners sample (4,2,3)/(5,3,4):
  the canonical champion-logo.png is RGB with NO alpha (0 transparent
  px of 63,504), so the bare <img> stands on the banner as a black
  square. 946 of the lion box's 1,560 sampled px are near-black.
- `after-crown-390.png` — this PR: the lion rides
  assets/champion-logo-medallion.png (same artwork, corners cut to
  true alpha along the disc's fitted edge). Box corners now sample
  the painting through them — (252,227,142), (243,197,111),
  (254,199,116); the lion's centre pixel is unchanged (223,73,68).
  Key right edge 370.4/390 at rest, with a ground open, and scrolled
  to the pane's max (scrollTop 234; crown sticky, key y 13.7); at
  430×932 the key's right edge is 409.5/430. No horizontal page
  overflow at either width (docScrollWidth == innerWidth).
- `after-night-390.png` — 03:30 PT: moon in the band (x 314.9–369.0,
  inside the frame), 61 stars, no sun. (On 2026-11-30 the moon is a
  daytime crescent: correctly absent in the evening, up before dawn.)

Cache-vs-code: the key + missing-sky symptoms are the pre-#547 client.
The #547 build was verified served ~09:49 PT and the founder's
screenshot is 09:53 PT, but his app session had been open since the
morning (~08:02 PT) — a loaded page never re-fetches its bundle, and
the app registers no service worker, so the open page simply kept
running the old crown (an SVG <foreignObject> key, no sky layer)
until its next reload/navigation. The lion's black square is NOT
cache: it is in both builds, an asset defect, fixed here.
