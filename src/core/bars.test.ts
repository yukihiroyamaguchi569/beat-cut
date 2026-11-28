import { describe, expect, it } from 'vitest'
import { barBeatOf, beatIndexAt, formatBarBeat, layoutRows, ROW_COLUMNS } from './bars'

describe('barBeatOf', () => {
  it('counts bars of 4 beats from beat 0 by default', () => {
    expect(barBeatOf(0, 0)).toEqual({ bar: 1, beat: 1 })
    expect(barBeatOf(3, 0)).toEqual({ bar: 1, beat: 4 })
    expect(barBeatOf(4, 0)).toEqual({ bar: 2, beat: 1 })
    expect(barBeatOf(25, 0)).toEqual({ bar: 7, beat: 2 })
  })

  it('defaults origin to beat 0', () => {
    expect(barBeatOf(25)).toEqual({ bar: 7, beat: 2 })
    expect(formatBarBeat(25)).toBe('7 小節 2 拍目')
    expect(layoutRows(32)).toEqual(layoutRows(32, 0))
  })

  it('counts from origin', () => {
    expect(barBeatOf(3, 3)).toEqual({ bar: 1, beat: 1 })
    expect(barBeatOf(8, 3)).toEqual({ bar: 2, beat: 2 })
  })

  it('gives bar 0 or less before origin', () => {
    expect(barBeatOf(2, 3)).toEqual({ bar: 0, beat: 4 })
    expect(barBeatOf(0, 3)).toEqual({ bar: 0, beat: 2 })
    expect(barBeatOf(0, 5)).toEqual({ bar: -1, beat: 4 })
  })
})

describe('formatBarBeat', () => {
  it('shows bar and beat', () => {
    expect(formatBarBeat(25, 0)).toBe('7 小節 2 拍目')
    expect(formatBarBeat(3, 3)).toBe('1 小節 1 拍目')
  })

  it('shows how many beats before origin', () => {
    expect(formatBarBeat(0, 3)).toBe('頭の 3 拍前')
    expect(formatBarBeat(2, 3)).toBe('頭の 1 拍前')
  })
})

describe('layoutRows', () => {
  const range = (from: number, to: number) => Array.from({ length: to - from }, (_, i) => from + i)

  it('fills rows of 16 from beat 0 with origin 0', () => {
    const rows = layoutRows(32, 0)
    expect(rows).toHaveLength(2)
    expect(rows[0]).toEqual({ cells: range(0, 16), bars: [1, 2, 3, 4] })
    expect(rows[1]).toEqual({ cells: range(16, 32), bars: [5, 6, 7, 8] })
  })

  it('leaves the end of the last row empty when the beats are not a multiple of 16', () => {
    const rows = layoutRows(19, 0)
    expect(rows).toHaveLength(2)
    expect(rows[1]?.cells).toEqual([16, 17, 18, ...Array<null>(13).fill(null)])
    expect(rows[1]?.bars).toEqual([5, 6, 7, 8])
  })

  it('right-aligns the beats before origin in the first row', () => {
    const rows = layoutRows(20, 3)
    expect(rows).toHaveLength(3)
    expect(rows[0]?.cells).toEqual([...Array<null>(13).fill(null), 0, 1, 2])
    expect(rows[0]?.bars).toEqual([null, null, null, null])
    expect(rows[1]?.cells).toEqual(range(3, 19))
    expect(rows[1]?.bars).toEqual([1, 2, 3, 4])
    expect(rows[2]?.cells).toEqual([19, ...Array<null>(15).fill(null)])
  })

  it('puts origin 15 in column 0 of the second row', () => {
    const rows = layoutRows(20, 15)
    expect(rows[0]?.cells).toEqual([null, ...range(0, 15)])
    expect(rows[1]?.cells.slice(0, 5)).toEqual([15, 16, 17, 18, 19])
  })

  it('adds a full row before origin when origin is 16 or more', () => {
    const rows = layoutRows(40, 18)
    expect(rows).toHaveLength(4)
    expect(rows[0]?.cells).toEqual([...Array<null>(14).fill(null), 0, 1])
    expect(rows[0]?.bars).toEqual([null, null, null, null])
    expect(rows[1]?.cells).toEqual(range(2, 18))
    expect(rows[1]?.bars).toEqual([null, null, null, null])
    expect(rows[2]?.cells[0]).toBe(18)
    expect(rows[2]?.bars).toEqual([1, 2, 3, 4])
  })

  it('starts on a fresh row when origin is exactly 16', () => {
    const rows = layoutRows(20, 16)
    expect(rows).toHaveLength(2)
    expect(rows[0]?.cells).toEqual(range(0, 16))
    expect(rows[1]?.cells.slice(0, 4)).toEqual([16, 17, 18, 19])
  })

  it('places every beat exactly once with origin in column 0', () => {
    for (const origin of [0, 1, 7, 15, 16, 17, 33]) {
      const rows = layoutRows(50, origin)
      const placed = rows.flatMap((row) => row.cells.filter((c) => c !== null))
      expect(placed).toEqual(range(0, 50))
      expect(rows.every((row) => row.cells.length === ROW_COLUMNS)).toBe(true)
      expect(rows.some((row) => row.cells[0] === origin)).toBe(true)
    }
  })

  it('is empty without beats', () => {
    expect(layoutRows(0, 0)).toEqual([])
  })

  it('accepts the last beat as origin', () => {
    const rows = layoutRows(10, 9)
    expect(rows).toHaveLength(2)
    expect(rows[1]?.cells[0]).toBe(9)
  })

  it('rejects an origin past the last beat', () => {
    expect(() => layoutRows(10, 10)).toThrow('origin must be a beat index below 10: 10')
  })

  it.each([
    [-1, 0],
    [1.5, 0],
    [10, -1],
    [10, 0.5],
  ])('rejects beatCount %s with origin %s', (beatCount, origin) => {
    expect(() => layoutRows(beatCount, origin)).toThrow(/must be a non-negative integer/)
  })
})

describe('beatIndexAt', () => {
  const beats = [0.5, 1, 1.5, 2]

  it('is -1 before the first beat', () => {
    expect(beatIndexAt(beats, 0)).toBe(-1)
    expect(beatIndexAt(beats, 0.4999)).toBe(-1)
  })

  it('picks the beat that starts exactly at the time', () => {
    expect(beatIndexAt(beats, 0.5)).toBe(0)
    expect(beatIndexAt(beats, 1.5)).toBe(2)
  })

  it('picks the last beat at or before the time', () => {
    expect(beatIndexAt(beats, 1.2)).toBe(1)
  })

  it('stays on the last beat after it', () => {
    expect(beatIndexAt(beats, 2)).toBe(3)
    expect(beatIndexAt(beats, 99)).toBe(3)
  })

  it('is -1 without beats', () => {
    expect(beatIndexAt([], 1)).toBe(-1)
  })
})
