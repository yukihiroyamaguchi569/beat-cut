/*
 * Bars and beats in 4/4 time. `origin` is the beat index (after the density is applied)
 * that is the first beat of bar 1; beats before it belong to bar 0 or earlier.
 */

export const BEATS_PER_BAR = 4
/** Cells in one row of the timeline: 4 bars of 4 beats. */
export const ROW_COLUMNS = 16
const BARS_PER_ROW = ROW_COLUMNS / BEATS_PER_BAR

export interface BarBeat {
  /** 1-based bar; 0 or less before `origin`. */
  bar: number
  /** 1 to BEATS_PER_BAR. */
  beat: number
}

export interface TimelineRow {
  /** ROW_COLUMNS entries: the beat index in each column, or null for an empty column. */
  cells: (number | null)[]
  /** ROW_COLUMNS / BEATS_PER_BAR entries: the bar starting at each group of 4 columns, or null below bar 1. */
  bars: (number | null)[]
}

/** Remainder that is never negative, so beats before `origin` still get columns 0..n-1. */
function modulo(value: number, divisor: number): number {
  return ((value % divisor) + divisor) % divisor
}

export function barBeatOf(beat: number, origin = 0): BarBeat {
  const offset = beat - origin
  return {
    bar: Math.floor(offset / BEATS_PER_BAR) + 1,
    beat: modulo(offset, BEATS_PER_BAR) + 1,
  }
}

/** "7 小節 2 拍目", or "頭の 3 拍前" for a beat before `origin`. */
export function formatBarBeat(beat: number, origin = 0): string {
  if (beat < origin) return `頭の ${origin - beat} 拍前`
  const position = barBeatOf(beat, origin)
  return `${position.bar} 小節 ${position.beat} 拍目`
}

/**
 * Lay `beatCount` beats out in rows of ROW_COLUMNS, with `origin` in column 0 of its row.
 * Beats before `origin` fill the rows above it, right-aligned.
 */
export function layoutRows(beatCount: number, origin = 0): TimelineRow[] {
  assertIndex(beatCount, 'beatCount')
  assertIndex(origin, 'origin')
  if (beatCount === 0) return []
  if (origin >= beatCount) {
    throw new Error(`origin must be a beat index below ${beatCount}: ${origin}`)
  }
  const leadRows = Math.ceil(origin / ROW_COLUMNS)
  const rowOf = (beat: number) => Math.floor((beat - origin) / ROW_COLUMNS) + leadRows
  // The first cell of each row, which may be before beat 0 or past the last beat.
  const rowStart = (row: number) => origin + (row - leadRows) * ROW_COLUMNS
  return Array.from({ length: rowOf(beatCount - 1) + 1 }, (_, row) => {
    const start = rowStart(row)
    const cells = Array.from({ length: ROW_COLUMNS }, (_, column) => {
      const beat = start + column
      return beat >= 0 && beat < beatCount ? beat : null
    })
    const bars = Array.from({ length: BARS_PER_ROW }, (_, group) => {
      const bar = barBeatOf(start + group * BEATS_PER_BAR, origin).bar
      return bar >= 1 ? bar : null
    })
    return { cells, bars }
  })
}

/**
 * Index of the beat sounding at `time`: the last beat at or before it, or -1 before the
 * first beat. Beats must be ascending; this is a binary search, so it is cheap every frame.
 */
export function beatIndexAt(beats: readonly number[], time: number): number {
  let low = 0
  let high = beats.length
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    const beat = beats[mid]
    if (beat !== undefined && beat <= time) low = mid + 1
    else high = mid
  }
  return low - 1
}

function assertIndex(value: number, name: string): void {
  if (!Number.isInteger(value) || value < 0) {
    throw new Error(`${name} must be a non-negative integer: ${value}`)
  }
}
