import { applyBeatDensity, type BeatDensity } from './beatDensity'
import { buildCutTable, buildCutTableFromSwitches, type Cut } from './cutTable'
import { toSections, type SectionRow } from './sectionRows'

export const FPS = 30

export interface CutPlanInput {
  /** Detected beats, before the density is applied. */
  beats: readonly number[]
  density: BeatDensity
  rows: readonly SectionRow[]
  imageCount: number
  duration: number
}

export interface SwitchPlanInput {
  /** Detected beats, before the density is applied. */
  beats: readonly number[]
  density: BeatDensity
  /** Beat indices after the density is applied. */
  switches: readonly number[]
  imageCount: number
  duration: number
}

export type CutPlan = { ok: true; cuts: Cut[] } | { ok: false; reason: string }

/** Build the cut table from the form state. Never throws: bad input comes back as a reason. */
export function planCuts(input: CutPlanInput): CutPlan {
  return toPlan(() =>
    buildCutTable({
      beats: applyBeatDensity(input.beats, input.density),
      sections: toSections(input.rows),
      imageCount: input.imageCount,
      duration: input.duration,
      fps: FPS,
    }),
  )
}

/** Build the cut table from the chosen switch beats. Never throws: bad input comes back as a reason. */
export function planCutsFromSwitches(input: SwitchPlanInput): CutPlan {
  return toPlan(() =>
    buildCutTableFromSwitches({
      beats: applyBeatDensity(input.beats, input.density),
      switches: input.switches,
      imageCount: input.imageCount,
      duration: input.duration,
      fps: FPS,
    }),
  )
}

function toPlan(build: () => Cut[]): CutPlan {
  try {
    return { ok: true, cuts: build() }
  } catch (error) {
    return { ok: false, reason: error instanceof Error ? error.message : String(error) }
  }
}

/** Seconds with 3 decimals, e.g. 9.967. */
export function formatSeconds(seconds: number): string {
  return seconds.toFixed(3)
}
