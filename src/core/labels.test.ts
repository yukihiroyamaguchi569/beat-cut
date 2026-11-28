import { describe, expect, it } from 'vitest'
import { cutBeats, formatClock, materialSummary, nowLabel } from './labels'

describe('formatClock', () => {
  it('shows minutes and seconds to a tenth', () => {
    expect(formatClock(0)).toBe('0:00.0')
    expect(formatClock(17.94)).toBe('0:17.9')
    expect(formatClock(47.16)).toBe('0:47.2')
    expect(formatClock(65.3)).toBe('1:05.3')
    expect(formatClock(600)).toBe('10:00.0')
  })

  it('carries into the next minute when the tenth rounds up', () => {
    expect(formatClock(59.96)).toBe('1:00.0')
  })

  it('does not go below zero', () => {
    expect(formatClock(-0.3)).toBe('0:00.0')
  })
})

describe('nowLabel', () => {
  const beats = [1, 2, 3, 4, 5, 6]

  it('names the beat sounding now, counted from the origin', () => {
    expect(nowLabel(beats, 1, 0)).toBe('いま 1 小節 1 拍目')
    expect(nowLabel(beats, 5.5, 0)).toBe('いま 2 小節 1 拍目')
    expect(nowLabel(beats, 5.5, 2)).toBe('いま 1 小節 3 拍目')
    expect(nowLabel(beats, 1.5, 2)).toBe('いま 頭の 2 拍前')
  })

  it('shows a dash before the first beat', () => {
    expect(nowLabel(beats, 0.99, 0)).toBe('いま —')
    expect(nowLabel([], 3, 0)).toBe('いま —')
  })
})

describe('materialSummary', () => {
  it('lists the song, images, tempo and beats', () => {
    expect(
      materialSummary({ audioName: 'どやドヤ.mp3', imageCount: 31, tempo: 75.9, beatCount: 52 }),
    ).toBe('どやドヤ.mp3 ・ 画像 31 枚 ・ 76 BPM ・ 拍 52 個')
  })
})

describe('cutBeats', () => {
  const cuts = (indices: number[]) => indices.map((imageIndex) => ({ imageIndex }))

  it('starts each cut on its switch and lasts until the next one', () => {
    expect(cutBeats(cuts([0, 1, 2]), [1, 3, 7], 10, 12)).toEqual([
      { start: 1, length: 2 },
      { start: 3, length: 4 },
      { start: 7, length: 5 },
    ])
  })

  it('runs the last image to the end of the beats past unused switches', () => {
    expect(cutBeats(cuts([0, 1]), [0, 4, 8, 10], 2, 16)).toEqual([
      { start: 0, length: 4 },
      { start: 4, length: 12 },
    ])
  })

  it('matches cuts by image index, not by row, when a cut was dropped', () => {
    // Image 1 rounded to 0 frames and is not in the table.
    expect(cutBeats(cuts([0, 2]), [0, 5, 6], 3, 10)).toEqual([
      { start: 0, length: 5 },
      { start: 6, length: 4 },
    ])
  })

  it('returns nothing for no cuts', () => {
    expect(cutBeats([], [0, 4], 2, 8)).toEqual([])
  })
})
