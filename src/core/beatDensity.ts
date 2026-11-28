/** How many beats to use relative to the detected ones. */
export type BeatDensity = 'half' | 'normal' | 'double'

/**
 * Thin out or fill in beats. `half` keeps every other beat starting from the first;
 * `double` adds the midpoint between each pair of neighbouring beats.
 */
export function applyBeatDensity(beats: readonly number[], density: BeatDensity): number[] {
  if (density === 'half') return beats.filter((_, i) => i % 2 === 0)
  if (density === 'normal') return [...beats]
  return beats.flatMap((beat, i) => {
    const next = beats[i + 1]
    return next === undefined ? [beat] : [beat, (beat + next) / 2]
  })
}

/** Median of the gaps between neighbouring beats, or undefined with fewer than 2 beats. */
export function medianInterval(beats: readonly number[]): number | undefined {
  const gaps = beats.slice(1).map((beat, i) => beat - (beats[i] ?? beat))
  gaps.sort((a, b) => a - b)
  const mid = Math.floor(gaps.length / 2)
  const upper = gaps[mid]
  if (upper === undefined) return undefined
  const lower = gaps[mid - 1]
  return gaps.length % 2 === 0 && lower !== undefined ? (lower + upper) / 2 : upper
}
