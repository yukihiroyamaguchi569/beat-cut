import { describe, expect, it } from 'vitest'
import { applyBeatDensity } from './beatDensity'
import {
  clearRange,
  fillRange,
  initialSwitches,
  rescaleBeat,
  rescaleSwitches,
  toggleSwitch,
} from './switches'

describe('toggleSwitch', () => {
  it('adds a missing switch in ascending order', () => {
    expect(toggleSwitch([0, 4, 8], 6)).toEqual([0, 4, 6, 8])
    expect(toggleSwitch([4, 8], 0)).toEqual([0, 4, 8])
    expect(toggleSwitch([], 3)).toEqual([3])
  })

  it('removes a switch that is already there', () => {
    expect(toggleSwitch([0, 4, 8], 4)).toEqual([0, 8])
    expect(toggleSwitch([5], 5)).toEqual([])
  })

  it('does not change its input', () => {
    const switches = [0, 4]
    toggleSwitch(switches, 2)
    toggleSwitch(switches, 4)
    expect(switches).toEqual([0, 4])
  })
})

describe('clearRange', () => {
  it('removes the switches inside the range, ends included', () => {
    expect(clearRange([0, 2, 4, 6, 8, 10], 2, 8)).toEqual([0, 10])
  })

  it('accepts the range in either order', () => {
    expect(clearRange([0, 2, 4, 6], 4, 2)).toEqual([0, 6])
  })

  it('returns a copy when nothing is in the range', () => {
    const switches = [0, 10]
    const cleared = clearRange(switches, 2, 8)
    expect(cleared).toEqual([0, 10])
    expect(cleared).not.toBe(switches)
  })
})

describe('fillRange', () => {
  it('replaces the switches in the range and keeps the ones outside', () => {
    expect(fillRange([0, 4, 5, 7, 20], 4, 12, 2)).toEqual([0, 4, 6, 8, 10, 12, 20])
  })

  it('counts from the first beat of the range', () => {
    expect(fillRange([], 3, 12, 4)).toEqual([3, 7, 11])
  })

  it('includes both ends when the step lands on them', () => {
    expect(fillRange([2, 13], 3, 12, 3)).toEqual([2, 3, 6, 9, 12, 13])
  })

  it('switches on every beat with step 1', () => {
    expect(fillRange([0], 1, 4, 1)).toEqual([0, 1, 2, 3, 4])
  })

  it('switches only on the first beat when the step is longer than the range', () => {
    expect(fillRange([0, 5, 6, 9], 5, 8, 16)).toEqual([0, 5, 9])
  })

  it('handles a range of one beat', () => {
    expect(fillRange([0, 8], 4, 4, 2)).toEqual([0, 4, 8])
  })

  it('accepts the range in either order', () => {
    expect(fillRange([], 8, 4, 2)).toEqual([4, 6, 8])
  })

  it('does not change its input', () => {
    const switches = [0, 5]
    fillRange(switches, 0, 8, 4)
    expect(switches).toEqual([0, 5])
  })

  it.each([0, -1, 1.5, Number.NaN])('rejects step %s', (step) => {
    expect(() => fillRange([], 0, 8, step)).toThrow(/step must be a positive integer/)
  })
})

describe('initialSwitches', () => {
  it('switches every 4 beats from beat 0 until the beats run out', () => {
    expect(initialSwitches(13, 100)).toEqual([0, 4, 8, 12])
    expect(initialSwitches(12, 100)).toEqual([0, 4, 8])
  })

  it('stops when the images run out', () => {
    expect(initialSwitches(100, 3)).toEqual([0, 4, 8])
  })

  it('is empty without beats or images', () => {
    expect(initialSwitches(0, 10)).toEqual([])
    expect(initialSwitches(10, 0)).toEqual([])
  })

  it('switches on beat 0 with a single beat', () => {
    expect(initialSwitches(1, 1)).toEqual([0])
  })
})

describe('rescaleSwitches', () => {
  it('doubles the indices going finer: half -> normal -> double', () => {
    const normal = rescaleSwitches([0, 1, 3], 'half', 'normal')
    expect(normal).toEqual([0, 2, 6])
    expect(rescaleSwitches(normal, 'normal', 'double')).toEqual([0, 4, 12])
    expect(rescaleSwitches([0, 1, 3], 'half', 'double')).toEqual([0, 4, 12])
  })

  it('halves the indices going coarser: double -> normal -> half', () => {
    const normal = rescaleSwitches([0, 4, 12], 'double', 'normal')
    expect(normal).toEqual([0, 2, 6])
    expect(rescaleSwitches(normal, 'normal', 'half')).toEqual([0, 1, 3])
    expect(rescaleSwitches([0, 4, 12], 'double', 'half')).toEqual([0, 1, 3])
  })

  it('drops switches that do not land on a coarser beat', () => {
    expect(rescaleSwitches([0, 3, 4, 7], 'normal', 'half')).toEqual([0, 2])
    expect(rescaleSwitches([2, 4, 6, 8], 'double', 'half')).toEqual([1, 2])
  })

  it('keeps the same indices for the same density', () => {
    expect(rescaleSwitches([1, 3], 'normal', 'normal')).toEqual([1, 3])
  })

  it('points at the same beat time after the move', () => {
    const detected = [0, 0.5, 1, 1.5, 2, 2.5, 3]
    const half = applyBeatDensity(detected, 'half')
    const double = applyBeatDensity(detected, 'double')
    const switches = [1, 2, 3]
    const moved = rescaleSwitches(switches, 'half', 'double')
    expect(moved.map((s) => double[s])).toEqual(switches.map((s) => half[s]))
  })

  it('does not change its input', () => {
    const switches = [1, 2]
    rescaleSwitches(switches, 'normal', 'half')
    expect(switches).toEqual([1, 2])
  })
})

describe('rescaleBeat', () => {
  it('multiplies going finer and divides going coarser', () => {
    expect(rescaleBeat(3, 'half', 'normal')).toBe(6)
    expect(rescaleBeat(3, 'half', 'double')).toBe(12)
    expect(rescaleBeat(12, 'double', 'half')).toBe(3)
    expect(rescaleBeat(5, 'normal', 'normal')).toBe(5)
  })

  it('moves a beat between two coarser beats to the earlier one', () => {
    expect(rescaleBeat(7, 'normal', 'half')).toBe(3)
    expect(rescaleBeat(7, 'double', 'half')).toBe(1)
    expect(rescaleBeat(1, 'double', 'normal')).toBe(0)
  })
})
