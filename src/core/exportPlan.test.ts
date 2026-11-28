import { describe, expect, it } from 'vitest'
import type { Cut } from './cutTable'
import { buildExportRequest } from './exportPlan'

function cut(imageIndex: number, startFrame: number, frameCount: number): Cut {
  return { imageIndex, startTime: startFrame / 30, startFrame, frameCount }
}

describe('buildExportRequest', () => {
  it('uses the first start frame as the lead and keeps each frame count', () => {
    const request = buildExportRequest([cut(0, 299, 25), cut(1, 324, 26), cut(2, 350, 10)], 30)
    expect(request).toEqual({
      plan: {
        fps: 30,
        leadFrames: 299,
        cuts: [
          { imageIndex: 0, frameCount: 25 },
          { imageIndex: 1, frameCount: 26 },
          { imageIndex: 2, frameCount: 10 },
        ],
      },
      imageIndices: [0, 1, 2],
    })
  })

  it('sends a lead of 0 when the first cut starts at frame 0', () => {
    const request = buildExportRequest([cut(0, 0, 5)], 30)
    expect(request?.plan.leadFrames).toBe(0)
    expect(request?.plan.cuts).toEqual([{ imageIndex: 0, frameCount: 5 }])
  })

  it('uploads an image used twice only once and points both cuts at it', () => {
    const request = buildExportRequest([cut(3, 10, 5), cut(7, 15, 5), cut(3, 20, 5)], 30)
    expect(request?.imageIndices).toEqual([3, 7])
    expect(request?.plan.cuts.map((c) => c.imageIndex)).toEqual([0, 1, 0])
  })

  it('skips unused images and renumbers the rest in upload order', () => {
    const request = buildExportRequest([cut(2, 0, 4), cut(5, 4, 4), cut(30, 8, 4)], 30)
    expect(request?.imageIndices).toEqual([2, 5, 30])
    expect(request?.plan.cuts).toEqual([
      { imageIndex: 0, frameCount: 4 },
      { imageIndex: 1, frameCount: 4 },
      { imageIndex: 2, frameCount: 4 },
    ])
  })

  it('passes the fps through', () => {
    expect(buildExportRequest([cut(0, 0, 1)], 24)?.plan.fps).toBe(24)
  })

  it('returns undefined for an empty table', () => {
    expect(buildExportRequest([], 30)).toBeUndefined()
  })
})
