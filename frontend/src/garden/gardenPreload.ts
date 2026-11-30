/**
 * The Garden preload (founder, 2026-11-28 — the seat-wide
 * preload): Rumi's garden warms its painting, its water mask,
 * its planted tokens and its stones at the door, behind his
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
import tokenGrowing from './assets/token-growing.png'
import tokenPotted from './assets/token-potted.png'
import tokenResting from './assets/token-resting.png'
import tokenSettled from './assets/token-settled.png'
import tokenSprout from './assets/token-sprout.png'
import stoneAngular from './assets/stone-angular.png'
import stoneChunk from './assets/stone-chunk.png'
import stoneMedium from './assets/stone-medium.png'
import stoneRound from './assets/stone-round.png'
import stoneSmall from './assets/stone-small.png'

export const GARDEN_ASSET_URLS: string[] = [
  skyPlate,
  ensoSun,
  ensoMoon,
  moonFace,
  gardenPlate,
  channelMask,
  tokenGrowing,
  tokenPotted,
  tokenResting,
  tokenSettled,
  tokenSprout,
  stoneAngular,
  stoneChunk,
  stoneMedium,
  stoneRound,
  stoneSmall,
]

export const gardenPreloader = createImagePreloader(GARDEN_ASSET_URLS)
