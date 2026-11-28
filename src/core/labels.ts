import { beatIndexAt, formatBarBeat } from './bars'
import type { Cut } from './cutTable'

/** "0:17.9": minutes and seconds to a tenth. */
export function formatClock(seconds: number): string {
  const tenths = Math.max(0, Math.round(seconds * 10))
  const minutes = Math.floor(tenths / 600)
  const rest = ((tenths % 600) / 10).toFixed(1).padStart(4, '0')
  return `${minutes}:${rest}`
}

/** "いま 12 小節 2 拍目" for the beat sounding at `time`, or "いま —" before the first beat. */
export function nowLabel(beats: readonly number[], time: number, origin: number): string {
  const beat = beatIndexAt(beats, time)
  return `いま ${beat < 0 ? '—' : formatBarBeat(beat, origin)}`
}

export interface MaterialSummaryInput {
  audioName: string
  imageCount: number
  /** Tempo in BPM. */
  tempo: number
  /** Beats after the density is applied. */
  beatCount: number
}

/** "どやドヤ.mp3 ・ 画像 31 枚 ・ 76 BPM ・ 拍 52 個" for the header. */
export function materialSummary(input: MaterialSummaryInput): string {
  return [
    input.audioName,
    `画像 ${input.imageCount} 枚`,
    `${Math.round(input.tempo)} BPM`,
    `拍 ${input.beatCount} 個`,
  ].join(' ・ ')
}

export interface CutBeats {
  /** The beat the cut's image switches on. */
  start: number
  /** Beats until the next image, or until the beats end for the last one. */
  length: number
}

/**
 * Where each cut starts and how long it lasts, in beats. Cut `imageIndex` k comes from the
 * k-th switch; switches past `imageCount` do nothing, so the last image runs to `beatCount`.
 */
export function cutBeats(
  cuts: readonly Pick<Cut, 'imageIndex'>[],
  switches: readonly number[],
  imageCount: number,
  beatCount: number,
): CutBeats[] {
  return cuts.map((cut) => {
    // Every cut comes from a switch; the fallback only keeps the rows lined up with the cuts.
    const start = switches[cut.imageIndex] ?? beatCount
    const next = cut.imageIndex + 1 < imageCount ? switches[cut.imageIndex + 1] : undefined
    return { start, length: (next ?? beatCount) - start }
  })
}
