import { describe, expect, it } from 'vitest'
import { planCutsFromSwitches } from './cutPlan'
import { initialSwitches } from './switches'
import {
  beatCells,
  beatsBeforeEnd,
  continuesBand,
  imageLabel,
  unusedSwitchCount,
  usedImageCount,
  type BeatCell,
} from './timelineCells'

const E: BeatCell = { kind: 'empty' }
const H: BeatCell = { kind: 'hold' }
const S = (image: number): BeatCell => ({ kind: 'switch', image })
const U = (held: boolean): BeatCell => ({ kind: 'unused', held })

describe('beatCells', () => {
  it('leaves the beats before the first switch empty and holds each image until the next', () => {
    expect(beatCells(7, [2, 3, 5], 10)).toEqual([E, E, S(0), S(1), H, S(2), H])
  })

  it('starts with image 0 on beat 0', () => {
    expect(beatCells(3, [0], 1)).toEqual([S(0), H, H])
  })

  it('marks switches past the last image as unused and keeps the last image held', () => {
    expect(beatCells(6, [0, 2, 4], 2)).toEqual([S(0), H, S(1), H, U(true), H])
  })

  it('marks every switch unused and nothing held when there are no images', () => {
    expect(beatCells(4, [1, 2], 0)).toEqual([E, U(false), U(false), E])
  })

  it('leaves every beat empty without switches', () => {
    expect(beatCells(3, [], 5)).toEqual([E, E, E])
  })

  it('returns no cells for no beats and ignores switches past the beats', () => {
    expect(beatCells(0, [0], 1)).toEqual([])
    expect(beatCells(2, [1, 5], 1)).toEqual([E, S(0)])
  })

  it('does not change its input', () => {
    const switches = [0, 2]
    beatCells(4, switches, 1)
    expect(switches).toEqual([0, 2])
  })
})

describe('continuesBand', () => {
  it('joins held beats and held unused switches to the beat before', () => {
    expect(continuesBand(H)).toBe(true)
    expect(continuesBand(U(true))).toBe(true)
  })

  it('does not join empty beats, switches, or unused switches with nothing on screen', () => {
    expect(continuesBand(E)).toBe(false)
    expect(continuesBand(S(0))).toBe(false)
    expect(continuesBand(U(false))).toBe(false)
  })
})

describe('usedImageCount / unusedSwitchCount', () => {
  it.each([
    [3, 5, 3, 0],
    [5, 5, 5, 0],
    [7, 5, 5, 2],
    [0, 5, 0, 0],
    [2, 0, 0, 2],
  ])('%i switches and %i images use %i images and leave %i switches', (s, i, used, unused) => {
    expect(usedImageCount(s, i)).toBe(used)
    expect(unusedSwitchCount(s, i)).toBe(unused)
  })
})

describe('imageLabel', () => {
  it('numbers images from 01 with two digits at least', () => {
    expect(imageLabel(0)).toBe('01')
    expect(imageLabel(8)).toBe('09')
    expect(imageLabel(9)).toBe('10')
    expect(imageLabel(120)).toBe('121')
  })
})

describe('beatsBeforeEnd', () => {
  it('drops a beat at the song end and keeps the ones before it', () => {
    expect(beatsBeforeEnd([0, 1, 2, 3], 3)).toEqual([0, 1, 2])
    expect(beatsBeforeEnd([0, 1, 2], 3)).toEqual([0, 1, 2])
    expect(beatsBeforeEnd([], 3)).toEqual([])
  })

  it('keeps the initial and the last offered switches acceptable to the cut table', () => {
    const beats = [0, 1, 2, 3, 4]
    const plan = (switches: number[]) =>
      planCutsFromSwitches({ beats, density: 'normal', switches, imageCount: 10, duration: 4 })
    // Offering every beat would put the initial second switch on the song end.
    expect(plan(initialSwitches(beats.length, 10)).ok).toBe(false)
    const offered = beatsBeforeEnd(beats, 4)
    expect(plan(initialSwitches(offered.length, 10)).ok).toBe(true)
    expect(plan([0, offered.length - 1]).ok).toBe(true)
  })
})
