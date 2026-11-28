import { barBeatOf } from './bars'

/**
 * One beat drawn in a timeline row: the song from `start` to `end` (seconds) is stretched over
 * the row from `left` to `right` (CSS pixels from the row's left edge). `left` is the left edge
 * of the beat's cell, so the beat's time lines up with its cell.
 */
export interface BeatSpan {
  beat: number
  start: number
  end: number
  left: number
  right: number
  /** The beat is the first beat of a bar. */
  barStart: boolean
}

export interface RowSpanInput {
  /** The row's columns: a beat index, or null where the column has no beat. */
  cells: readonly (number | null)[]
  /** Beat times after the density is applied, ascending. */
  beats: readonly number[]
  /** Song length in seconds; the last beat lasts until then. */
  duration: number
  /** Beat index of the first beat of bar 1. */
  origin: number
  /** Measured left edge of each column, and the row's width, in CSS pixels. */
  columnLefts: readonly number[]
  width: number
}

/**
 * The span of each beat in a row. A beat runs to the next column's left edge (so the wider gap
 * between bars belongs to the beat before it), or to the row's right edge in the last column.
 */
export function rowSpans(input: RowSpanInput): BeatSpan[] {
  return input.cells.flatMap((beat, column) => {
    const start = beat === null ? undefined : input.beats[beat]
    const left = input.columnLefts[column]
    if (beat === null || start === undefined || left === undefined) return []
    const end = input.beats[beat + 1] ?? input.duration
    const right = input.columnLefts[column + 1] ?? input.width
    const barStart = barBeatOf(beat, input.origin).beat === 1
    return [{ beat, start, end: Math.max(start, end), left, right, barStart }]
  })
}

/**
 * Where `time` falls in the row, or undefined if no beat in the row covers it. The end of the
 * row's last beat counts as its right edge, so the line stays at the very end of the song.
 */
export function rowTimeToX(spans: readonly BeatSpan[], time: number): number | undefined {
  const last = spans[spans.length - 1]
  if (last && time === last.end) return last.right
  const span = spans.find((s) => time >= s.start && time < s.end)
  if (!span) return undefined
  return span.left + ((time - span.start) / (span.end - span.start)) * (span.right - span.left)
}

/** The song time at `x` in the row, or undefined over a column with no beat. */
export function rowXToTime(spans: readonly BeatSpan[], x: number): number | undefined {
  const span = spans.find((s) => x >= s.left && x < s.right)
  if (!span) return undefined
  return span.start + ((x - span.left) / (span.right - span.left)) * (span.end - span.start)
}

export interface RowPeakInput {
  /** Waveform heights (0 to 1) in equal slices of the song, from the first slice at 0 s. */
  peaks: readonly number[]
  /** Slices per second of `peaks`. */
  peaksPerSecond: number
  spans: readonly BeatSpan[]
  /** Device pixels per CSS pixel, and the row's width in device pixels. */
  ratio: number
  columns: number
}

/**
 * The waveform height in each device pixel column of the row: the highest slice of the song
 * that the column covers. Columns with no beat stay 0. Heights are not rescaled per row, so
 * every row shares the scale of the whole song.
 */
export function rowPeaks(input: RowPeakInput): number[] {
  const heights = new Array<number>(Math.max(0, input.columns)).fill(0)
  for (const span of input.spans) {
    const first = Math.max(0, Math.round(span.left * input.ratio))
    const last = Math.min(heights.length, Math.round(span.right * input.ratio))
    const secondsPerColumn = (span.end - span.start) / Math.max(1, last - first)
    for (let column = first; column < last; column++) {
      const from = span.start + (column - first) * secondsPerColumn
      heights[column] = slicePeak(input, from, from + secondsPerColumn)
    }
  }
  return heights
}

/** Slack for times like 2.4 * 10 that land a hair past a slice edge. */
const EDGE = 1e-9

/** Highest slice from `from` to `to` seconds; at least the slice `from` falls in. */
function slicePeak(input: RowPeakInput, from: number, to: number): number {
  const first = Math.floor(from * input.peaksPerSecond + EDGE)
  const last = Math.max(first + 1, Math.ceil(to * input.peaksPerSecond - EDGE))
  let peak = 0
  for (let i = Math.max(0, first); i < Math.min(last, input.peaks.length); i++) {
    peak = Math.max(peak, input.peaks[i] ?? 0)
  }
  return peak
}

/** Index of the row holding `beat`, or -1 (for example before the first beat). */
export function rowIndexOfBeat(
  rows: readonly { cells: readonly (number | null)[] }[],
  beat: number,
): number {
  return beat < 0 ? -1 : rows.findIndex((row) => row.cells.includes(beat))
}
