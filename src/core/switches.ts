import type { BeatDensity } from './beatDensity'

/*
 * Switches are the beat indices (after the density is applied) where the next image starts,
 * kept strictly ascending. Every function here returns a new array and leaves its input alone.
 */

/** Beats between switches right after the beats are detected. */
export const INITIAL_STEP = 4

/** Add a switch at `beat`, or remove it if it is already there. */
export function toggleSwitch(switches: readonly number[], beat: number): number[] {
  if (switches.includes(beat)) return switches.filter((s) => s !== beat)
  return [...switches, beat].sort((a, b) => a - b)
}

/** Remove every switch from `first` to `last` (both included; either order). */
export function clearRange(switches: readonly number[], first: number, last: number): number[] {
  const low = Math.min(first, last)
  const high = Math.max(first, last)
  return switches.filter((s) => s < low || s > high)
}

/**
 * Replace the switches from `first` to `last` (both included; either order) with one every
 * `step` beats, counted from the start of the range. Switches outside the range stay.
 */
export function fillRange(
  switches: readonly number[],
  first: number,
  last: number,
  step: number,
): number[] {
  if (!Number.isInteger(step) || step <= 0) {
    throw new Error(`step must be a positive integer: ${step}`)
  }
  const low = Math.min(first, last)
  const high = Math.max(first, last)
  const filled: number[] = []
  for (let beat = low; beat <= high; beat += step) filled.push(beat)
  return [...clearRange(switches, low, high), ...filled].sort((a, b) => a - b)
}

/** One switch every INITIAL_STEP beats from beat 0, until the beats or the images run out. */
export function initialSwitches(beatCount: number, imageCount: number): number[] {
  const switches: number[] = []
  for (let beat = 0; beat < beatCount && switches.length < imageCount; beat += INITIAL_STEP) {
    switches.push(beat)
  }
  return switches
}

const DENSITY_LEVEL: Record<BeatDensity, number> = { half: 0, normal: 1, double: 2 }

/**
 * How many times finer `to` is than `from`: `half` beat i is `normal` beat 2i,
 * and `normal` beat i is `double` beat 2i.
 */
function densityScale(from: BeatDensity, to: BeatDensity): number {
  return 2 ** (DENSITY_LEVEL[to] - DENSITY_LEVEL[from])
}

/**
 * Move switches to the beats of another density. Going finer multiplies the indices;
 * going coarser keeps only the switches that land on a beat of the new density.
 */
export function rescaleSwitches(
  switches: readonly number[],
  from: BeatDensity,
  to: BeatDensity,
): number[] {
  const scale = densityScale(from, to)
  return switches.filter((s) => Number.isInteger(s * scale)).map((s) => s * scale)
}

/**
 * Move one beat index (such as the first beat of bar 1) to another density.
 * Going coarser, a beat that falls between two new beats moves to the earlier one.
 */
export function rescaleBeat(beat: number, from: BeatDensity, to: BeatDensity): number {
  return Math.floor(beat * densityScale(from, to))
}
