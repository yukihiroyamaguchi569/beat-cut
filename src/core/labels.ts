import { beatIndexAt, formatBarBeat } from './bars'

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
