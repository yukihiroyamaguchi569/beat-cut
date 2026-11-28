import { describe, expect, it } from 'vitest'
import {
  cutIndexAt,
  cutSeekTime,
  formatClock,
  playErrorMessage,
  playheadFrame,
  frameAt,
  revealScrollTop,
  type ScrollView,
} from './playhead'

// Cuts start at frames 30, 60 and 90 at 30 fps: 1 s, 2 s and 3 s.
const cuts = [{ startFrame: 30 }, { startFrame: 60 }, { startFrame: 90 }]

describe('cutIndexAt', () => {
  it('returns -1 before the first cut', () => {
    expect(cutIndexAt(cuts, 0, 30)).toBe(-1)
    expect(cutIndexAt(cuts, 0.999, 30)).toBe(-1)
  })

  it('switches exactly at startFrame / fps', () => {
    expect(cutIndexAt(cuts, 1, 30)).toBe(0)
    expect(cutIndexAt(cuts, 1.999, 30)).toBe(0)
    expect(cutIndexAt(cuts, 2, 30)).toBe(1)
    expect(cutIndexAt(cuts, 3, 30)).toBe(2)
  })

  it('uses the frame boundary, not the unrounded switch time', () => {
    // A switch at 9.967 s rounds to frame 299, which starts at 9.9666… s.
    const rounded = [{ startFrame: 299 }]
    expect(cutIndexAt(rounded, 299 / 30, 30)).toBe(0)
    expect(cutIndexAt(rounded, 9.966, 30)).toBe(-1)
  })

  it('keeps the last cut on screen at and after the end of the song', () => {
    expect(cutIndexAt(cuts, 3.5, 30)).toBe(2)
    expect(cutIndexAt(cuts, 1000, 30)).toBe(2)
  })

  it('returns -1 for an empty table', () => {
    expect(cutIndexAt([], 0, 30)).toBe(-1)
    expect(cutIndexAt([], 5, 30)).toBe(-1)
  })

  it('handles a single cut', () => {
    expect(cutIndexAt([{ startFrame: 0 }], 0, 30)).toBe(0)
    expect(cutIndexAt([{ startFrame: 15 }], 0.4, 30)).toBe(-1)
  })

  it('depends on fps', () => {
    // Frame 60 is 2 s at 30 fps but 2.5 s at 24 fps.
    expect(cutIndexAt(cuts, 2.2, 30)).toBe(1)
    expect(cutIndexAt(cuts, 2.2, 24)).toBe(0)
    expect(cutIndexAt(cuts, 2.5, 24)).toBe(1)
    expect(cutIndexAt(cuts, 1, 60)).toBe(1)
  })

  it('agrees with a linear scan on a long table', () => {
    const long = Array.from({ length: 1000 }, (_, i) => ({ startFrame: 10 + i * 7 }))
    for (let t = 0; t < 250; t += 0.37) {
      const expected = long.filter((cut) => cut.startFrame / 30 <= t).length - 1
      expect(cutIndexAt(long, t, 30)).toBe(expected)
    }
  })
})

describe('cutSeekTime', () => {
  // How Chrome reports media time after a seek.
  const truncateToMicroseconds = (t: number) => Math.floor(t * 1e6) / 1e6

  it('lands on the cut it belongs to, even after the browser truncates the time', () => {
    for (const fps of [24, 25, 30, 60]) {
      const many = Array.from({ length: 3000 }, (_, i) => ({ startFrame: i * 3 + 1 }))
      for (const [i, cut] of many.entries()) {
        const landed = truncateToMicroseconds(cutSeekTime(cut, fps))
        expect(cutIndexAt(many, landed, fps)).toBe(i)
        expect(frameAt(landed, fps)).toBe(cut.startFrame)
      }
    }
  })

  it('stays within a few microseconds of the frame start', () => {
    for (const startFrame of [0, 299, 515, 540, 1039]) {
      const late = cutSeekTime({ startFrame }, 30) - startFrame / 30
      expect(late).toBeGreaterThan(1e-6)
      expect(late).toBeLessThan(3e-6)
    }
  })
})

describe('frameAt', () => {
  it('floors to the frame being shown', () => {
    expect(frameAt(0, 30)).toBe(0)
    expect(frameAt(1, 30)).toBe(30)
    expect(frameAt(1.0333, 30)).toBe(30)
    expect(frameAt(18, 30)).toBe(540)
    expect(frameAt(1, 24)).toBe(24)
  })
})

describe('frameAt at frame boundaries', () => {
  it('matches the frame whose start time it is given, for common frame rates', () => {
    // e.g. 29 / 25 * 25 is 28.999999999999996, which a plain floor turns into frame 28.
    for (const fps of [24, 25, 30, 60]) {
      for (let f = 0; f < 20000; f++) expect(frameAt(f / fps, fps)).toBe(f)
    }
  })
})

describe('playheadFrame', () => {
  // A 10 s song at 30 fps: frames 0 to 299, the last cut covers 270 to 299.
  const table = [
    { startFrame: 30, frameCount: 240 },
    { startFrame: 270, frameCount: 30 },
  ]

  it('follows the time while the song plays', () => {
    expect(playheadFrame(table, 0, 30)).toBe(0)
    expect(playheadFrame(table, 9.99, 30)).toBe(299)
  })

  it('stays on the last frame when the song ends on a whole second', () => {
    expect(playheadFrame(table, 10, 30)).toBe(299)
    expect(playheadFrame(table, 12, 30)).toBe(299)
  })

  it('does not clamp without a table', () => {
    expect(playheadFrame([], 10, 30)).toBe(300)
  })
})

describe('formatClock', () => {
  it('shows 2 decimals', () => {
    expect(formatClock(0)).toBe('0.00')
    expect(formatClock(18)).toBe('18.00')
    expect(formatClock(47.159)).toBe('47.16')
  })
})

describe('revealScrollTop', () => {
  const view: ScrollView = { scrollTop: 100, height: 200, topInset: 20 }

  it('keeps the scroll position when the row is fully visible', () => {
    expect(revealScrollTop(view, { top: 120, height: 40 })).toBe(100)
    expect(revealScrollTop(view, { top: 260, height: 40 })).toBe(100)
  })

  it('scrolls up so the row sits just below the sticky header', () => {
    expect(revealScrollTop(view, { top: 119, height: 40 })).toBe(99)
    expect(revealScrollTop(view, { top: 0, height: 40 })).toBe(0)
  })

  it('scrolls down so the row bottom meets the view bottom', () => {
    expect(revealScrollTop(view, { top: 261, height: 40 })).toBe(101)
    expect(revealScrollTop(view, { top: 500, height: 40 })).toBe(340)
  })
})

describe('playErrorMessage', () => {
  it('ignores a play request cut short by pause or a new song', () => {
    const aborted = new DOMException(
      'The play() request was interrupted by a call to pause().',
      'AbortError',
    )
    expect(playErrorMessage(aborted)).toBeUndefined()
  })

  it('reports real failures', () => {
    expect(playErrorMessage(new DOMException('denied', 'NotAllowedError'))).toBe('denied')
    expect(playErrorMessage(new DOMException('no source', 'NotSupportedError'))).toBe('no source')
    expect(playErrorMessage(new Error('boom'))).toBe('boom')
    expect(playErrorMessage('odd')).toBe('odd')
  })
})
