/**
 * The Garden preload (founder, 2026-11-28 — the seat-wide
 * preload): Rumi's garden warms its painting, its water mask,
 * its plantings and its stones at the door, behind his
 * pulsing logo, before the first furrow paints. The list names
 * the same asset files the view renders (Vite resolves both
 * imports to the same URLs); when an image is added to the
 * view, add it here too.
 */
import { createImagePreloader } from '../imagePreload'
import skyPlate from '../assets/living-sky/plate.webp'
import ensoSun from '../assets/living-sky/enso-sun.webp'
import ensoMoon from '../assets/living-sky/enso-moon.webp'
import moonFace from '../assets/living-sky/moon-face.webp'
import gardenPlate from './assets/garden-plate.webp'
import channelMask from './assets/channel-mask.png'
import plantBamboo from './assets/plant-bamboo.webp'
import plantBush from './assets/plant-bush.webp'
import plantTree from './assets/plant-tree.webp'
import { CAIRN_SPRITES } from '../vision-map/cairnSprites'

/* The court's stones are the shared cairn sprites (the wide
 * profile's member pool, plus the fallback sequence's round and
 * standing) — the same files the scene renders through
 * CairnStoneSprite. The Garden's former private stone copies are
 * retired (Consolidation Ruling 2). */
const COURT_STONE_URLS = [
  'stone-medium',
  'stone-small',
  'stone-chunk',
  'pebble',
  'stone-angular',
  'stone-round',
  'stone-standing',
].map((name) => CAIRN_SPRITES[name]!.url)

export const GARDEN_ASSET_URLS: string[] = [
  skyPlate,
  ensoSun,
  ensoMoon,
  moonFace,
  gardenPlate,
  channelMask,
  plantTree,
  plantBush,
  plantBamboo,
  ...COURT_STONE_URLS,
]

export const gardenPreloader = createImagePreloader(GARDEN_ASSET_URLS)
