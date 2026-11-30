/**
 * The Workshop preload (founder, 2026-11-28 — the seat-wide
 * preload): Lucian's world warms its one painting at the door,
 * so the bench is lit before the first scene paints. The list
 * names the same asset file the view renders (Vite resolves
 * both imports to the same URL); when a workshop image is added
 * to the view, add it here too.
 */
import { createImagePreloader } from '../imagePreload'
import workshopPlate from './assets/workshop-plate.webp'

export const WORKSHOP_ASSET_URLS: string[] = [workshopPlate]

export const workshopPreloader = createImagePreloader(WORKSHOP_ASSET_URLS)
