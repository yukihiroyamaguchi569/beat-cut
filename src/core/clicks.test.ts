import { describe, expect, it } from 'vitest'
import { beatsInRange, clickBeats, dueClicks, songInStep, songToContextTime } from './clicks'

const beats = [0.5, 1, 1.5, 2, 2.5]

describe('clickBeats', () => {
  it('gives no beats when off', () => {
    expect(clickBeats(beats, 'off')).toEqual([])
  })

  it('gives every beat', () => {
    expect(clickBeats(beats, 'every')).toEqual(beats)
  })

  it('gives every other beat starting from the first', () => {
    expect(clickBeats(beats, 'alternate')).toEqual([0.5, 1.5, 2.5])
    expect(clickBeats([0.5, 1], 'alternate')).toEqual([0.5])
  })

  it('handles no beats', () => {
    expect(clickBeats([], 'every')).toEqual([])
    expect(clickBeats([], 'alternate')).toEqual([])
  })

  it('does not hand back the input array', () => {
    const result = clickBeats(beats, 'every')
    result.push(9)
    expect(beats).toHaveLength(5)
  })
})

describe('beatsInRange', () => {
  it('includes the start and excludes the end', () => {
    expect(beatsInRange(beats, 1, 2)).toEqual([1, 1.5])
    expect(beatsInRange(beats, 1.0001, 2.0001)).toEqual([1.5, 2])
  })

  it('returns nothing for an empty or reversed range', () => {
    expect(beatsInRange(beats, 1, 1)).toEqual([])
    expect(beatsInRange(beats, 2, 1)).toEqual([])
  })

  it('returns nothing before the first and after the last beat', () => {
    expect(beatsInRange(beats, 0, 0.5)).toEqual([])
    expect(beatsInRange(beats, 2.5001, 10)).toEqual([])
  })

  it('covers all beats with a wide range', () => {
    expect(beatsInRange(beats, -1, 10)).toEqual(beats)
  })

  it('handles no beats', () => {
    expect(beatsInRange([], 0, 10)).toEqual([])
  })
})

describe('dueClicks', () => {
  it('starts at the play position without a previous tick', () => {
    expect(dueClicks(beats, undefined, 0.9, 0.2)).toEqual({ beats: [1], until: 1.1 })
  })

  it('schedules each beat once across overlapping ticks', () => {
    const scheduled: number[] = []
    let until: number | undefined
    for (let now = 0; now < 3; now += 0.025) {
      const due = dueClicks(beats, until, now, 0.1)
      scheduled.push(...due.beats)
      until = due.until
    }
    expect(scheduled).toEqual(beats)
  })

  it('does not repeat beats when the position wobbles back a little', () => {
    const first = dueClicks(beats, undefined, 0.95, 0.1)
    expect(first.beats).toEqual([1])
    const wobble = dueClicks(beats, first.until, 0.94, 0.1)
    expect(wobble.beats).toEqual([])
    expect(wobble.until).toBeCloseTo(1.05)
  })

  it('starts again from the new position after seeking back', () => {
    const before = dueClicks(beats, undefined, 2.45, 0.1)
    expect(before.beats).toEqual([2.5])
    expect(dueClicks(beats, before.until, 0.95, 0.1).beats).toEqual([1])
  })

  it('skips beats left behind after a jump forward', () => {
    const before = dueClicks(beats, undefined, 0.4, 0.05)
    expect(dueClicks(beats, before.until, 1.95, 0.1).beats).toEqual([2])
  })

  it('never schedules a beat before the play position', () => {
    expect(dueClicks(beats, undefined, 1.0001, 0.1).beats).toEqual([])
  })

  it('schedules a beat exactly at the play position', () => {
    expect(dueClicks(beats, undefined, 1, 0.1).beats).toEqual([1])
  })

  it('handles no beats', () => {
    expect(dueClicks([], undefined, 1, 0.1)).toEqual({ beats: [], until: 1.1 })
  })
})

describe('songInStep', () => {
  const prev = { song: 10, wall: 100 }

  it('is true when the song moves with the wall clock', () => {
    expect(songInStep(prev, { song: 10.025, wall: 100.025 }, 0.005)).toBe(true)
  })

  it('is false while the song stands still', () => {
    expect(songInStep(prev, { song: 10, wall: 100.025 }, 0.005)).toBe(false)
  })

  it('is false while the song moves too slowly or jumps ahead', () => {
    expect(songInStep(prev, { song: 10.012, wall: 100.025 }, 0.005)).toBe(false)
    expect(songInStep(prev, { song: 10.04, wall: 100.025 }, 0.005)).toBe(false)
  })

  it('accepts a difference up to the tolerance', () => {
    expect(songInStep(prev, { song: 10.02, wall: 100.024 }, 0.005)).toBe(true)
    expect(songInStep(prev, { song: 10.03, wall: 100.024 }, 0.005)).toBe(false)
  })

  it('is false when the song went back, even if the wall clock did too', () => {
    expect(songInStep(prev, { song: 9.99, wall: 99.99 }, 0.005)).toBe(false)
  })
})

describe('songToContextTime', () => {
  it('shifts song time by the gap between the clocks', () => {
    expect(songToContextTime(10.5, 10, 100)).toBeCloseTo(100.5)
    expect(songToContextTime(10, 10, 3)).toBe(3)
  })
})
