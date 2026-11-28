import { describe, expect, it } from 'vitest'
import { buildCutTable, type CutTableInput } from './cutTable'

/** Beats every `interval` seconds from 0 up to and including `last`. */
function evenBeats(interval: number, last: number): number[] {
  const beats: number[] = []
  for (let i = 0; i * interval <= last + 1e-9; i++) beats.push(Number((i * interval).toFixed(6)))
  return beats
}

const oneSecondBeats = evenBeats(1, 20)

function base(overrides: Partial<CutTableInput> = {}): CutTableInput {
  return {
    beats: oneSecondBeats,
    sections: [{ start: 0, beatsPerImage: 1 }],
    imageCount: 100,
    duration: 10,
    fps: 10,
    ...overrides,
  }
}

function frameSum(cuts: { frameCount: number }[]): number {
  return cuts.reduce((sum, c) => sum + c.frameCount, 0)
}

describe('buildCutTable: normal cases', () => {
  it('switches on every beat until the song ends when count is omitted', () => {
    const cuts = buildCutTable(base({ duration: 3 }))
    expect(cuts).toEqual([
      { imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 10 },
      { imageIndex: 1, startTime: 1, startFrame: 10, frameCount: 10 },
      { imageIndex: 2, startTime: 2, startFrame: 20, frameCount: 10 },
    ])
  })

  it('uses start itself for the first switch and counts beats from the nearest beat', () => {
    const cuts = buildCutTable(
      base({ sections: [{ start: 2.3, beatsPerImage: 2, count: 3 }], duration: 9 }),
    )
    // nearest beat to 2.3 is 2 -> following switches at beats 4 and 6
    expect(cuts.map((c) => c.startTime)).toEqual([2.3, 4, 6])
    expect(cuts.map((c) => c.startFrame)).toEqual([23, 40, 60])
    // the last image stays until the song ends
    expect(cuts.at(-1)?.frameCount).toBe(30)
  })

  it('counts from a nearest beat that is after start', () => {
    const cuts = buildCutTable(
      base({ sections: [{ start: 2.7, beatsPerImage: 2, count: 2 }], duration: 9 }),
    )
    expect(cuts.map((c) => c.startTime)).toEqual([2.7, 5])
  })

  it('picks the earlier beat when start is exactly between two beats', () => {
    const cuts = buildCutTable(
      base({ sections: [{ start: 2.5, beatsPerImage: 1, count: 2 }], duration: 9 }),
    )
    expect(cuts.map((c) => c.startTime)).toEqual([2.5, 3])
  })

  it('keeps the last image of a used-up section until the next section starts', () => {
    const cuts = buildCutTable(
      base({
        sections: [
          { start: 0, beatsPerImage: 1, count: 2 },
          { start: 5, beatsPerImage: 1, count: 1 },
        ],
        duration: 8,
      }),
    )
    expect(cuts).toEqual([
      { imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 10 },
      { imageIndex: 1, startTime: 1, startFrame: 10, frameCount: 40 },
      { imageIndex: 2, startTime: 5, startFrame: 50, frameCount: 30 },
    ])
  })

  it('stops switching before the next section starts when count is omitted', () => {
    const cuts = buildCutTable(
      base({
        sections: [
          { start: 0, beatsPerImage: 2 },
          { start: 5, beatsPerImage: 1, count: 1 },
        ],
      }),
    )
    expect(cuts.map((c) => c.startTime)).toEqual([0, 2, 4, 5])
  })

  it('does not place a beat switch on the next section start itself', () => {
    const cuts = buildCutTable(
      base({
        sections: [
          { start: 0, beatsPerImage: 2 },
          { start: 4, beatsPerImage: 1, count: 1 },
        ],
      }),
    )
    expect(cuts.map((c) => [c.imageIndex, c.startTime])).toEqual([
      [0, 0],
      [1, 2],
      [2, 4],
    ])
  })

  it('assigns images in order across sections', () => {
    const cuts = buildCutTable(
      base({
        sections: [
          { start: 0, beatsPerImage: 1, count: 2 },
          { start: 3, beatsPerImage: 1, count: 2 },
        ],
      }),
    )
    expect(cuts.map((c) => c.imageIndex)).toEqual([0, 1, 2, 3])
  })

  it('stops switching once every image is used and shows the last one until the end', () => {
    const cuts = buildCutTable(
      base({
        sections: [
          { start: 0, beatsPerImage: 1 },
          { start: 5, beatsPerImage: 1 },
        ],
        imageCount: 3,
      }),
    )
    expect(cuts.map((c) => c.startTime)).toEqual([0, 1, 2])
    expect(cuts.at(-1)?.frameCount).toBe(80)
  })

  it('starts the table at the first section start when it is after 0', () => {
    const cuts = buildCutTable(base({ sections: [{ start: 3, beatsPerImage: 1 }], duration: 5 }))
    expect(cuts[0]).toEqual({ imageIndex: 0, startTime: 3, startFrame: 30, frameCount: 10 })
    expect(frameSum(cuts)).toBe(50 - 30)
  })

  it('defaults fps to 30', () => {
    const { beats, sections, imageCount } = base()
    const cuts = buildCutTable({ beats, sections, imageCount, duration: 2 })
    expect(cuts.map((c) => c.startFrame)).toEqual([0, 30])
    expect(frameSum(cuts)).toBe(60)
  })
})

describe('buildCutTable: frame rounding', () => {
  it('rounds absolute times so errors do not accumulate', () => {
    const beats = evenBeats(0.397, 20)
    const cuts = buildCutTable({
      beats,
      sections: [{ start: 0, beatsPerImage: 1 }],
      imageCount: 1000,
      duration: 20,
      fps: 30,
    })
    cuts.forEach((c) => expect(c.startFrame).toBe(Math.round(c.startTime * 30)))
    expect(frameSum(cuts)).toBe(600)
  })

  it('skips a switch whose display rounds to 0 frames', () => {
    const cuts = buildCutTable({
      beats: [0, 0.01, 1],
      sections: [{ start: 0, beatsPerImage: 1 }],
      imageCount: 10,
      duration: 2,
      fps: 10,
    })
    // 0 and 0.01 both round to frame 0, so image 0 is skipped
    expect(cuts).toEqual([
      { imageIndex: 1, startTime: 0.01, startFrame: 0, frameCount: 10 },
      { imageIndex: 2, startTime: 1, startFrame: 10, frameCount: 10 },
    ])
  })

  it('skips a last switch that rounds onto the end frame', () => {
    const cuts = buildCutTable({
      beats: [0, 1.99],
      sections: [{ start: 0, beatsPerImage: 1 }],
      imageCount: 10,
      duration: 2,
      fps: 10,
    })
    expect(cuts).toEqual([{ imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 20 }])
  })
})

describe('buildCutTable: real-world example', () => {
  const beats = evenBeats(0.397, 47)
  const sections = [
    { start: 9.967, beatsPerImage: 2, count: 6 },
    { start: 17.167, beatsPerImage: 4, count: 8 },
    { start: 29.867, beatsPerImage: 4, count: 4 },
  ]
  const duration = 47
  const cuts = buildCutTable({ beats, sections, imageCount: 18, duration, fps: 30 })
  const endFrame = Math.round(duration * 30)

  it('starts at frame 299', () => {
    expect(cuts[0]?.startFrame).toBe(299)
  })

  it('covers every frame from the first switch to the end', () => {
    expect(frameSum(cuts)).toBe(endFrame - 299)
  })

  it('starts each section at round(start * 30)', () => {
    const firstRows = [0, 6, 14].map((i) => cuts.find((c) => c.imageIndex === i))
    expect(firstRows.map((c) => c?.startFrame)).toEqual(
      sections.map((s) => Math.round(s.start * 30)),
    )
  })

  it('uses all 18 images in order with no gaps', () => {
    expect(cuts.map((c) => c.imageIndex)).toEqual([...Array(18).keys()])
    cuts.slice(1).forEach((c, i) => {
      const prev = cuts[i]
      expect(prev && prev.startFrame + prev.frameCount).toBe(c.startFrame)
    })
  })
})

describe('buildCutTable: empty inputs', () => {
  it.each([
    ['no beats', { beats: [] }],
    ['no images', { imageCount: 0 }],
    ['no sections', { sections: [] }],
  ])('returns an empty table for %s', (_name, overrides) => {
    expect(buildCutTable(base(overrides))).toEqual([])
  })
})

describe('buildCutTable: invalid inputs', () => {
  it.each<[string, Partial<CutTableInput>, RegExp]>([
    ['fps 0', { fps: 0 }, /fps/],
    ['negative fps', { fps: -30 }, /fps/],
    ['NaN fps', { fps: NaN }, /fps/],
    ['fractional imageCount', { imageCount: 1.5 }, /imageCount/],
    ['negative imageCount', { imageCount: -1 }, /imageCount/],
    ['negative duration', { duration: -1 }, /duration/],
    ['infinite duration', { duration: Infinity }, /duration/],
    ['negative beat', { beats: [-1, 0, 1] }, /beats\[0\]/],
    ['descending beats', { beats: [0, 2, 1] }, /ascending/],
    ['duplicate beats', { beats: [0, 1, 1] }, /ascending/],
    ['negative section start', { sections: [{ start: -1, beatsPerImage: 1 }] }, /start/],
    ['section start at the end', { sections: [{ start: 10, beatsPerImage: 1 }] }, /before/],
    ['beatsPerImage 0', { sections: [{ start: 0, beatsPerImage: 0 }] }, /beatsPerImage/],
    ['fractional beatsPerImage', { sections: [{ start: 0, beatsPerImage: 1.5 }] }, /beatsPerImage/],
    ['count 0', { sections: [{ start: 0, beatsPerImage: 1, count: 0 }] }, /count/],
    ['fractional count', { sections: [{ start: 0, beatsPerImage: 1, count: 2.5 }] }, /count/],
    [
      'sections out of order',
      {
        sections: [
          { start: 5, beatsPerImage: 1 },
          { start: 2, beatsPerImage: 1 },
        ],
      },
      /ascending/,
    ],
    [
      'sections with the same start',
      {
        sections: [
          { start: 2, beatsPerImage: 1 },
          { start: 2, beatsPerImage: 1 },
        ],
      },
      /ascending/,
    ],
  ])('throws for %s', (_name, overrides, message) => {
    expect(() => buildCutTable(base(overrides))).toThrow(message)
  })

  it('throws when the song length in frames is not a safe integer', () => {
    expect(() => buildCutTable(base({ duration: 2, fps: Number.MAX_VALUE }))).toThrow(/frames/)
  })

  it('validates even when the table would be empty', () => {
    expect(() => buildCutTable(base({ beats: [], fps: 0 }))).toThrow(/fps/)
  })
})
