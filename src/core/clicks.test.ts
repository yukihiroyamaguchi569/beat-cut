import { describe, expect, it } from 'vitest'
import {
  beatsInRange,
  bookingDelay,
  clickBeats,
  dueClicks,
  outputDelay,
  songInStep,
  songToContextTime,
} from './clicks'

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

describe('outputDelay', () => {
  it('adds the base and output latency', () => {
    expect(outputDelay({ baseLatency: 0.01, outputLatency: 0.15 })).toBeCloseTo(0.16)
  })

  it('counts a missing figure as 0', () => {
    expect(outputDelay({})).toBe(0)
    expect(outputDelay({ baseLatency: 0.01 })).toBeCloseTo(0.01)
    expect(outputDelay({ outputLatency: 0.2 })).toBeCloseTo(0.2)
  })

  it('counts a non-finite or negative figure as 0', () => {
    expect(outputDelay({ baseLatency: Number.NaN, outputLatency: 0.1 })).toBeCloseTo(0.1)
    expect(outputDelay({ baseLatency: 0.01, outputLatency: Number.POSITIVE_INFINITY })).toBeCloseTo(
      0.01,
    )
    expect(outputDelay({ baseLatency: -0.01, outputLatency: -1 })).toBe(0)
  })

  it('is 0 when both are 0', () => {
    expect(outputDelay({ baseLatency: 0, outputLatency: 0 })).toBe(0)
  })
})

describe('bookingDelay', () => {
  it('takes the delay now, unmoved, when nothing is booked', () => {
    expect(bookingDelay(undefined, 0.15, 0.005)).toEqual({ delay: 0.15, moved: false })
    expect(bookingDelay(undefined, 0, 0.005)).toEqual({ delay: 0, moved: false })
  })

  it('keeps the booked delay while the delay now stays within the tolerance', () => {
    expect(bookingDelay(0.15, 0.153, 0.005)).toEqual({ delay: 0.15, moved: false })
    expect(bookingDelay(0.15, 0.147, 0.005)).toEqual({ delay: 0.15, moved: false })
    expect(bookingDelay(0.25, 0.25, 0.005)).toEqual({ delay: 0.25, moved: false })
  })

  it('accepts a move of exactly the tolerance', () => {
    expect(bookingDelay(0.25, 0.25 + 0.125, 0.125)).toEqual({ delay: 0.25, moved: false })
    expect(bookingDelay(0.25, 0.25 - 0.125, 0.125)).toEqual({ delay: 0.25, moved: false })
  })

  it('takes the delay now and says it moved once it grew or dropped beyond the tolerance', () => {
    expect(bookingDelay(0.15, 0.16, 0.005)).toEqual({ delay: 0.16, moved: true })
    expect(bookingDelay(0.15, 0.14, 0.005)).toEqual({ delay: 0.14, moved: true })
    expect(bookingDelay(0, 0.2, 0.005)).toEqual({ delay: 0.2, moved: true })
  })
})

describe('songToContextTime', () => {
  it('shifts song time by the gap between the clocks', () => {
    expect(songToContextTime(10.5, 10, 100, 0)).toBeCloseTo(100.5)
    expect(songToContextTime(10, 10, 3, 0)).toBe(3)
  })

  it('books earlier by the output delay', () => {
    expect(songToContextTime(10.5, 10, 100, 0.15)).toBeCloseTo(100.35)
  })

  it('books the beat heard one delay from now at the context time now', () => {
    expect(songToContextTime(10.2, 10, 100, 0.2)).toBeCloseTo(100)
  })
})

interface Booked {
  beat: number
  when: number
  contextNow: number
  delay: number
}

/**
 * Runs the look-ahead scheduler as useClicks does, with the song and context clocks moving
 * together and the output delay given per song time. When the delay moves, clicks not yet played
 * are dropped and booking starts over on the same tick. Returns the clicks that stay booked.
 */
function simulate(start: number, delayAt: (songNow: number) => number, lookahead: number) {
  const contextOffset = 50
  let booked: Booked[] = []
  let until: number | undefined
  let bookedDelay: number | undefined
  for (let songNow = start; songNow < 3; songNow += 0.025) {
    const contextNow = songNow + contextOffset
    const { delay, moved } = bookingDelay(bookedDelay, delayAt(songNow), 0.005)
    if (moved) {
      booked = booked.filter((b) => b.when < contextNow)
      until = undefined
    }
    bookedDelay = delay
    const due = dueClicks(beats, until, songNow + delay, lookahead)
    until = due.until
    for (const beat of due.beats) {
      const when = songToContextTime(beat, songNow, contextNow, delay)
      booked.push({ beat, when, contextNow, delay })
    }
  }
  return { booked, contextOffset }
}

/**
 * Every booked click is booked ahead of the context clock and heard on its beat, timed with the
 * delay the output has when it plays.
 */
function expectOnTheBeat(
  { booked, contextOffset }: ReturnType<typeof simulate>,
  delayAt: (songNow: number) => number,
): void {
  for (const { beat, when, contextNow, delay } of booked) {
    expect(when).toBeGreaterThanOrEqual(contextNow - 1e-9)
    expect(delay).toBe(delayAt(when - contextOffset))
    // Heard `delay` after the booked time, which is when the song reaches the beat.
    expect(when + delay - contextOffset).toBeCloseTo(beat)
  }
}

describe('scheduling with an output delay', () => {
  for (const delay of [0, 0.05, 0.1, 0.25, 0.5]) {
    it(`books every beat once, never in the past, heard on the beat (delay ${delay})`, () => {
      const run = simulate(0, () => delay, 0.1)
      expect(run.booked.map((b) => b.beat)).toEqual(beats)
      expectOnTheBeat(run, () => delay)
    })
  }

  it('skips only the beats too close to be heard on time when it starts', () => {
    // Starting at 0.4 with 0.25 s of delay, the beat at 0.5 would be heard 0.15 s late.
    const { booked } = simulate(0.4, () => 0.25, 0.1)
    expect(booked.map((b) => b.beat)).toEqual([1, 1.5, 2, 2.5])
  })

  it('books a beat exactly one delay ahead at once', () => {
    const { booked } = simulate(0.25, () => 0.25, 0.1)
    expect(booked[0]).toEqual({ beat: 0.5, when: 50.25, contextNow: 50.25, delay: 0.25 })
  })

  it('books each beat once, on the beat, when the delay drops while playing', () => {
    // At 1.25 the beat at 1.5 is already booked for 0.2 s of delay, to play at 1.3; it must be
    // booked again for the new delay, and only once.
    const delayAt = (now: number): number => (now < 1.25 ? 0.2 : 0.05)
    const run = simulate(0, delayAt, 0.1)
    expect(run.booked.map((b) => b.beat)).toEqual(beats)
    expectOnTheBeat(run, delayAt)
  })

  it('drops a click booked with the old delay when the delay grows while playing', () => {
    // At 1.4 the beat at 1.5 is booked for 0.05 s of delay; with 0.2 s it would be heard late,
    // and it is too close to book again in time, so it goes without a click.
    const delayAt = (now: number): number => (now < 1.4 ? 0.05 : 0.2)
    const run = simulate(0, delayAt, 0.1)
    expect(run.booked.map((b) => b.beat)).toEqual([0.5, 1, 2, 2.5])
    expectOnTheBeat(run, delayAt)
  })

  it('books a close beat again on the same tick the delay grows', () => {
    // From 1.275 on, 0.21 s of delay leaves the beat at 1.5 to be booked on that tick; one tick
    // later it would already be too close.
    const delayAt = (now: number): number => (now < 1.27 ? 0.05 : 0.21)
    const run = simulate(0, delayAt, 0.1)
    expect(run.booked.map((b) => b.beat)).toEqual(beats)
    expectOnTheBeat(run, delayAt)
  })

  it('keeps the booked clicks while the delay only wobbles', () => {
    let flip = false
    const { booked } = simulate(
      0,
      () => {
        flip = !flip
        return flip ? 0.15 : 0.154
      },
      0.1,
    )
    expect(booked.map((b) => b.beat)).toEqual(beats)
    expect(new Set(booked.map((b) => b.delay))).toEqual(new Set([0.15]))
  })
})
