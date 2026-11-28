import { describe, expect, it } from 'vitest'
import { layoutRows } from './bars'
import {
  rowIndexOfBeat,
  rowPeaks,
  rowSpans,
  rowTimeToX,
  rowXToTime,
  type RowSpanInput,
} from './rowWave'

/** 8 columns of 10px with a 2px gap and a 6px gap between groups of 4, like the grid. */
const lefts = [0, 12, 24, 36, 52, 64, 76, 88]
const width = 98

function input(overrides: Partial<RowSpanInput> = {}): RowSpanInput {
  return {
    cells: [0, 1, 2, 3, 4, 5, 6, 7],
    beats: [1, 2, 3, 4, 5, 6, 7, 8],
    duration: 9.5,
    origin: 0,
    columnLefts: lefts,
    width,
    ...overrides,
  }
}

describe('rowSpans', () => {
  it('runs each beat from its cell to the next cell, the gap going to the beat before', () => {
    const spans = rowSpans(input())
    expect(spans[0]).toEqual({ beat: 0, start: 1, end: 2, left: 0, right: 12, barStart: true })
    expect(spans[3]).toEqual({ beat: 3, start: 4, end: 5, left: 36, right: 52, barStart: false })
    expect(spans[4]?.barStart).toBe(true)
  })

  it('runs the last column to the row edge and the last beat to the song end', () => {
    const spans = rowSpans(input())
    expect(spans[7]).toEqual({ beat: 7, start: 8, end: 9.5, left: 88, right: 98, barStart: false })
  })

  it('leaves out columns with no beat', () => {
    // A first row with beats before the origin, right-aligned.
    const spans = rowSpans(input({ cells: [null, null, null, null, null, null, 0, 1], origin: 2 }))
    expect(spans.map((s) => [s.beat, s.left, s.right])).toEqual([
      [0, 76, 88],
      [1, 88, 98],
    ])
    // A last row that ends early: the last beat still reaches the next column's edge.
    const last = rowSpans(input({ cells: [4, 5, null, null, null, null, null, null] }))
    expect(last.map((s) => [s.beat, s.end, s.right])).toEqual([
      [4, 6, 12],
      [5, 7, 24],
    ])
  })

  it('marks bar starts counted from the origin', () => {
    const spans = rowSpans(input({ origin: 2 }))
    expect(spans.filter((s) => s.barStart).map((s) => s.beat)).toEqual([2, 6])
  })
})

describe('rowTimeToX / rowXToTime', () => {
  const spans = rowSpans(input({ beats: [1, 1.5, 3, 4, 5, 6, 7, 8] }))

  it('puts a beat time on its cell left edge', () => {
    expect(rowTimeToX(spans, 1)).toBe(0)
    expect(rowTimeToX(spans, 4)).toBe(36)
    expect(rowTimeToX(spans, 5)).toBe(52)
  })

  it('stretches uneven beats over their own span', () => {
    expect(rowTimeToX(spans, 1.25)).toBe(6)
    expect(rowTimeToX(spans, 2.25)).toBe(18)
    expect(rowTimeToX(spans, 4.5)).toBe(44)
  })

  it('puts the very end of the song on the right edge of the last beat', () => {
    expect(rowTimeToX(spans, 9.5)).toBe(98)
    const partial = rowSpans(input({ cells: [4, 5, null, null, null, null, null, null] }))
    expect(rowTimeToX(partial, 7)).toBe(24)
  })

  it('is undefined outside the row', () => {
    expect(rowTimeToX(spans, 0.5)).toBeUndefined()
    expect(rowTimeToX(spans, 9.6)).toBeUndefined()
    expect(rowTimeToX([], 3)).toBeUndefined()
  })

  it('reads the time back from a position, including in the gap between bars', () => {
    expect(rowXToTime(spans, 0)).toBe(1)
    expect(rowXToTime(spans, 18)).toBe(2.25)
    expect(rowXToTime(spans, 44)).toBe(4.5)
    expect(rowXToTime(spans, 93)).toBe(8.75)
  })

  it('is undefined where no beat is drawn', () => {
    const partial = rowSpans(input({ cells: [null, null, null, null, null, null, 0, 1] }))
    expect(rowXToTime(partial, 10)).toBeUndefined()
    expect(rowXToTime(partial, 98)).toBeUndefined()
    expect(rowXToTime(partial, -1)).toBeUndefined()
  })
})

describe('rowPeaks', () => {
  /** 10 slices per second; slice i has height i / 100. */
  const peaks = Array.from({ length: 100 }, (_, i) => i / 100)

  it('takes the highest slice each column covers, at the scale of the whole song', () => {
    const spans = rowSpans(input({ cells: [0], beats: [2, 3], columnLefts: [0], width: 5 }))
    // Beat 0 (2 s to 3 s) over 5 columns: 0.2 s per column, 2 slices each.
    expect(rowPeaks({ peaks, peaksPerSecond: 10, spans, ratio: 1, columns: 5 })).toEqual([
      0.21, 0.23, 0.25, 0.27, 0.29,
    ])
  })

  it('works in device pixels', () => {
    const spans = rowSpans(input({ cells: [0], beats: [2, 3], columnLefts: [0], width: 5 }))
    const heights = rowPeaks({ peaks, peaksPerSecond: 10, spans, ratio: 2, columns: 10 })
    expect(heights).toHaveLength(10)
    expect(heights[0]).toBeCloseTo(0.2)
    expect(heights[9]).toBeCloseTo(0.29)
  })

  it('leaves columns without a beat at 0 and still reads a slice when zoomed in', () => {
    const spans = rowSpans(
      input({ cells: [null, 0], beats: [2, 2.05], columnLefts: [0, 4], width: 8, duration: 2.05 }),
    )
    const heights = rowPeaks({ peaks, peaksPerSecond: 10, spans, ratio: 1, columns: 8 })
    expect(heights.slice(0, 4)).toEqual([0, 0, 0, 0])
    expect(heights.slice(4)).toEqual([0.2, 0.2, 0.2, 0.2])
  })

  it('reads 0 past the decoded samples and returns nothing for no columns', () => {
    const spans = rowSpans(input({ cells: [0], beats: [20, 21], columnLefts: [0], width: 2 }))
    expect(rowPeaks({ peaks, peaksPerSecond: 10, spans, ratio: 1, columns: 2 })).toEqual([0, 0])
    expect(rowPeaks({ peaks, peaksPerSecond: 10, spans, ratio: 1, columns: 0 })).toEqual([])
  })
})

describe('rowIndexOfBeat', () => {
  it('finds the row of a beat, also with beats before the origin', () => {
    const rows = layoutRows(40, 2)
    expect(rowIndexOfBeat(rows, 0)).toBe(0)
    expect(rowIndexOfBeat(rows, 2)).toBe(1)
    expect(rowIndexOfBeat(rows, 17)).toBe(1)
    expect(rowIndexOfBeat(rows, 18)).toBe(2)
  })

  it('is -1 before the first beat or past the last', () => {
    const rows = layoutRows(40, 0)
    expect(rowIndexOfBeat(rows, -1)).toBe(-1)
    expect(rowIndexOfBeat(rows, 40)).toBe(-1)
  })
})
