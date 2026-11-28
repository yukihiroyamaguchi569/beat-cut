import { describe, expect, it } from 'vitest'
import { applyBeatDensity, medianInterval } from './beatDensity'

describe('applyBeatDensity', () => {
  const beats = [0, 1, 2, 3, 4]

  it('keeps the beats as they are for normal, as a copy', () => {
    const result = applyBeatDensity(beats, 'normal')
    expect(result).toEqual(beats)
    expect(result).not.toBe(beats)
  })

  it('keeps every other beat starting from the first for half', () => {
    expect(applyBeatDensity(beats, 'half')).toEqual([0, 2, 4])
    expect(applyBeatDensity([0, 1, 2, 3], 'half')).toEqual([0, 2])
  })

  it('adds the midpoint between neighbouring beats for double', () => {
    expect(applyBeatDensity([0, 1, 3], 'double')).toEqual([0, 0.5, 1, 2, 3])
  })

  it('handles empty and single-beat input', () => {
    for (const density of ['half', 'normal', 'double'] as const) {
      expect(applyBeatDensity([], density)).toEqual([])
      expect(applyBeatDensity([1.5], density)).toEqual([1.5])
    }
  })

  it('does not change the input array', () => {
    const input = [0, 1, 2]
    applyBeatDensity(input, 'double')
    applyBeatDensity(input, 'half')
    expect(input).toEqual([0, 1, 2])
  })
})

describe('medianInterval', () => {
  it('returns undefined with fewer than two beats', () => {
    expect(medianInterval([])).toBeUndefined()
    expect(medianInterval([3])).toBeUndefined()
  })

  it('returns the only gap for two beats', () => {
    expect(medianInterval([1, 1.5])).toBe(0.5)
  })

  it('returns the middle gap for an odd number of gaps, ignoring order of gaps', () => {
    // gaps: 3, 1, 2
    expect(medianInterval([0, 3, 4, 6])).toBe(2)
  })

  it('averages the two middle gaps for an even number of gaps', () => {
    // gaps: 1, 4, 2, 10 -> sorted 1, 2, 4, 10
    expect(medianInterval([0, 1, 5, 7, 17])).toBe(3)
  })

  it('is not pulled by one outlier gap', () => {
    expect(medianInterval([0, 0.5, 1, 1.5, 10])).toBe(0.5)
  })
})
