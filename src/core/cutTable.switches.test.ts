import { describe, expect, it } from 'vitest'
import { buildCutTableFromSwitches, type Cut, type SwitchCutInput } from './cutTable'

/** 120 BPM with a little jitter, so the times do not land on whole frames. */
const beats = Array.from({ length: 64 }, (_, i) =>
  Number((1.013 + i * 0.5 + (i % 3) * 0.007).toFixed(4)),
)
const duration = 33.37

function base(overrides: Partial<SwitchCutInput> = {}): SwitchCutInput {
  return { beats, switches: [0, 4, 8], imageCount: 100, duration, ...overrides }
}

function frameSum(cuts: readonly Cut[]): number {
  return cuts.reduce((sum, c) => sum + c.frameCount, 0)
}

/** Switches every gap in `gaps` beats, repeating, from `first` while below `beatCount`. */
function pattern(first: number, gaps: readonly number[], beatCount: number): number[] {
  const switches: number[] = []
  for (let beat = first, i = 0; beat < beatCount; beat += gaps[i++ % gaps.length] ?? 1) {
    switches.push(beat)
  }
  return switches
}

describe('buildCutTableFromSwitches: patterns at 30 fps', () => {
  it.each([
    ['every 2 beats', pattern(5, [2], beats.length)],
    ['every 4 beats', pattern(0, [4], beats.length)],
    ['irregular 3, 1, 2', pattern(1, [3, 1, 2], beats.length)],
  ])('%s: starts on round(beat * 30) and covers to the end', (_, switches) => {
    const cuts = buildCutTableFromSwitches(base({ switches }))
    expect(cuts.map((c) => c.startFrame)).toEqual(
      switches.map((s) => Math.round((beats[s] ?? 0) * 30)),
    )
    expect(cuts.map((c) => c.startTime)).toEqual(switches.map((s) => beats[s]))
    expect(cuts.map((c) => c.imageIndex)).toEqual(switches.map((_, i) => i))
    const firstFrame = Math.round((beats[switches[0] ?? 0] ?? 0) * 30)
    expect(frameSum(cuts)).toBe(Math.round(duration * 30) - firstFrame)
  })

  it('defaults fps to 30 and honours another fps', () => {
    expect(buildCutTableFromSwitches(base({ switches: [2] }))[0]?.startFrame).toBe(
      Math.round((beats[2] ?? 0) * 30),
    )
    const cuts = buildCutTableFromSwitches(base({ switches: [2], fps: 10 }))
    expect(cuts[0]?.startFrame).toBe(Math.round((beats[2] ?? 0) * 10))
    expect(cuts[0]?.frameCount).toBe(Math.round(duration * 10) - Math.round((beats[2] ?? 0) * 10))
  })

  it('keeps the last image until the song ends', () => {
    const cuts = buildCutTableFromSwitches({
      beats: [0, 1, 2, 3],
      switches: [0, 3],
      imageCount: 5,
      duration: 10,
      fps: 10,
    })
    expect(cuts).toEqual([
      { imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 30 },
      { imageIndex: 1, startTime: 3, startFrame: 30, frameCount: 70 },
    ])
  })

  it('skips a switch whose display rounds to 0 frames', () => {
    const cuts = buildCutTableFromSwitches({
      beats: [0, 1, 1.01],
      switches: [0, 1, 2],
      imageCount: 5,
      duration: 3,
      fps: 10,
    })
    expect(cuts.map((c) => c.imageIndex)).toEqual([0, 2])
    expect(frameSum(cuts)).toBe(30)
  })

  it('skips a last switch that rounds onto the end frame', () => {
    const cuts = buildCutTableFromSwitches({
      beats: [0, 1.99],
      switches: [0, 1],
      imageCount: 5,
      duration: 2,
      fps: 10,
    })
    expect(cuts).toEqual([{ imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 20 }])
  })
})

describe('buildCutTableFromSwitches: images and empty inputs', () => {
  it('uses only the first imageCount switches when there are fewer images', () => {
    const cuts = buildCutTableFromSwitches(base({ switches: [0, 2, 4, 6, 8], imageCount: 3 }))
    expect(cuts.map((c) => c.imageIndex)).toEqual([0, 1, 2])
    expect(cuts.at(-1)?.startFrame).toBe(Math.round((beats[4] ?? 0) * 30))
    expect(frameSum(cuts)).toBe(Math.round(duration * 30) - Math.round((beats[0] ?? 0) * 30))
  })

  it('is empty without images', () => {
    expect(buildCutTableFromSwitches(base({ imageCount: 0 }))).toEqual([])
  })

  it('is empty without switches', () => {
    expect(buildCutTableFromSwitches(base({ switches: [] }))).toEqual([])
  })

  it('is empty without beats', () => {
    expect(buildCutTableFromSwitches(base({ beats: [], switches: [] }))).toEqual([])
  })

  it('does not change its input', () => {
    const switches = [0, 4, 8]
    buildCutTableFromSwitches(base({ switches, imageCount: 2 }))
    expect(switches).toEqual([0, 4, 8])
  })
})

describe('buildCutTableFromSwitches: invalid inputs', () => {
  it.each([
    [[1.5], /switches\[0\] must be a beat index below 64/],
    [[-1], /switches\[0\] must be a beat index below 64/],
    [[0, 64], /switches\[1\] must be a beat index below 64/],
    [[Number.NaN], /switches\[0\] must be a beat index/],
    [[4, 4], /switches must be strictly ascending: switches\[1\]=4 after 4/],
    [[8, 4], /switches must be strictly ascending/],
  ])('rejects switches %s', (switches, message) => {
    expect(() => buildCutTableFromSwitches(base({ switches }))).toThrow(message)
  })

  it('rejects a switch on a beat at or after the song end', () => {
    expect(() =>
      buildCutTableFromSwitches({ beats: [0, 1, 2], switches: [0, 2], imageCount: 5, duration: 2 }),
    ).toThrow(/switches\[1\] must be a beat before the song ends \(2\): 2/)
  })

  it('rejects any switch, even a switch past imageCount', () => {
    expect(() => buildCutTableFromSwitches(base({ switches: [0, 99], imageCount: 1 }))).toThrow(
      /switches\[1\]/,
    )
  })

  it('rejects a switch when there are no beats', () => {
    expect(() => buildCutTableFromSwitches(base({ beats: [], switches: [0] }))).toThrow(
      /switches\[0\] must be a beat index below 0/,
    )
  })

  it.each([
    [{ fps: 0 }, /fps must be a positive number/],
    [{ fps: -30 }, /fps must be a positive number/],
    [{ fps: Number.NaN }, /fps must be a positive number/],
    [{ imageCount: -1 }, /imageCount must be a non-negative integer/],
    [{ imageCount: 1.5 }, /imageCount must be a non-negative integer/],
    [{ duration: Number.NaN }, /duration must be a non-negative finite number/],
    [{ duration: -1 }, /duration must be a non-negative finite number/],
    [{ duration: Infinity }, /duration must be a non-negative finite number/],
    [{ beats: [-1, 0, 1] }, /beats\[0\] must be a non-negative finite number/],
    [{ beats: [0, 1, 1] }, /beats must be strictly ascending/],
    [{ beats: [0, 2, 1] }, /beats must be strictly ascending/],
    [{ duration: 1e300 }, /song length in frames is too large/],
  ])('rejects %o', (overrides, message) => {
    expect(() => buildCutTableFromSwitches(base({ switches: [], ...overrides }))).toThrow(message)
  })

  it('validates even when the table would be empty', () => {
    expect(() => buildCutTableFromSwitches(base({ switches: [99], imageCount: 0 }))).toThrow(
      /switches\[0\]/,
    )
  })
})
