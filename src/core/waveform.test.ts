import { describe, expect, it } from 'vitest'
import { cutStartTimes, timeToX, waveformPeaks, xToTime } from './waveform'

describe('waveformPeaks', () => {
  it('takes the largest absolute sample in each slice', () => {
    expect(waveformPeaks([[0.1, -0.5, 0.2, 0.3, -0.9, 0.4]], 3)).toEqual([0.5, 0.3, 0.9])
  })

  it('takes the larger of the channels', () => {
    const left = [0.1, 0.1, 0.8, 0.1]
    const right = [-0.6, 0.2, 0.1, 0.1]
    expect(waveformPeaks([left, right], 2)).toEqual([0.6, 0.8])
  })

  it('splits samples that do not divide evenly without losing any', () => {
    // 5 samples into 2 slices: [0, 2) and [2, 5).
    expect(waveformPeaks([[0.1, 0.2, 0.3, 0.4, 0.5]], 2)).toEqual([0.2, 0.5])
    expect(waveformPeaks([[0, 0, 0, 0, 0.7]], 3)).toEqual([0, 0, 0.7])
    expect(waveformPeaks([[0.7, 0, 0, 0, 0]], 3)).toEqual([0.7, 0, 0])
  })

  it('gives 0 for slices with no samples', () => {
    expect(waveformPeaks([[0.5, -0.25]], 4)).toEqual([0, 0.5, 0, 0.25])
  })

  it('gives one slice for the whole song', () => {
    expect(waveformPeaks([[0.1, -0.3, 0.2]], 1)).toEqual([0.3])
  })

  it('gives zeros for silence, no samples or no channels', () => {
    expect(waveformPeaks([[0, 0, 0, 0]], 2)).toEqual([0, 0])
    expect(waveformPeaks([[]], 2)).toEqual([0, 0])
    expect(waveformPeaks([], 2)).toEqual([0, 0])
  })

  it('gives nothing for a slice count that is not a positive integer', () => {
    expect(waveformPeaks([[0.5]], 0)).toEqual([])
    expect(waveformPeaks([[0.5]], -1)).toEqual([])
    expect(waveformPeaks([[0.5]], 1.5)).toEqual([])
    expect(waveformPeaks([[0.5]], Number.NaN)).toEqual([])
  })

  it('reads typed arrays', () => {
    expect(waveformPeaks([new Float32Array([0.5, -1])], 1)).toEqual([1])
  })

  it('adds only the samples a shorter channel has', () => {
    expect(waveformPeaks([[0.1, 0.1, 0.1, 0.1], [0.9]], 2)).toEqual([0.9, 0.1])
  })
})

describe('timeToX', () => {
  it('maps the song onto the width', () => {
    expect(timeToX(0, 100, 500)).toBe(0)
    expect(timeToX(25, 100, 500)).toBe(125)
    expect(timeToX(100, 100, 500)).toBe(500)
  })

  it('clamps times outside the song', () => {
    expect(timeToX(-1, 100, 500)).toBe(0)
    expect(timeToX(101, 100, 500)).toBe(500)
  })

  it('gives 0 while the length is unknown', () => {
    expect(timeToX(5, 0, 500)).toBe(0)
    expect(timeToX(5, Number.NaN, 500)).toBe(0)
    expect(timeToX(5, Infinity, 500)).toBe(0)
  })
})

describe('xToTime', () => {
  it('maps the width onto the song', () => {
    expect(xToTime(0, 100, 500)).toBe(0)
    expect(xToTime(125, 100, 500)).toBe(25)
    expect(xToTime(500, 100, 500)).toBe(100)
  })

  it('undoes timeToX', () => {
    expect(xToTime(timeToX(18, 64.5, 731), 64.5, 731)).toBeCloseTo(18)
  })

  it('clamps positions outside the strip', () => {
    expect(xToTime(-3, 100, 500)).toBe(0)
    expect(xToTime(503, 100, 500)).toBe(100)
  })

  it('gives 0 with no width or no length', () => {
    expect(xToTime(10, 100, 0)).toBe(0)
    expect(xToTime(10, 0, 500)).toBe(0)
    expect(xToTime(10, Number.NaN, 500)).toBe(0)
  })
})

describe('cutStartTimes', () => {
  it('gives the time of each first frame', () => {
    expect(cutStartTimes([{ startFrame: 0 }, { startFrame: 299 }], 30)).toEqual([0, 299 / 30])
  })

  it('gives nothing for no cuts', () => {
    expect(cutStartTimes([], 30)).toEqual([])
  })
})
