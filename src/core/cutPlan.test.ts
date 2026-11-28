import { describe, expect, it } from 'vitest'
import {
  FPS,
  formatSeconds,
  planCuts,
  planCutsFromSwitches,
  type CutPlanInput,
  type SwitchPlanInput,
} from './cutPlan'

function input(overrides: Partial<CutPlanInput> = {}): CutPlanInput {
  return {
    beats: [0, 1, 2, 3, 4, 5],
    density: 'normal',
    rows: [{ start: 0, beatsPerImage: 1, count: '' }],
    imageCount: 10,
    duration: 6,
    ...overrides,
  }
}

describe('planCuts', () => {
  it('builds cuts at 30 fps from the form rows', () => {
    const plan = planCuts(input({ duration: 2 }))
    expect(FPS).toBe(30)
    expect(plan).toEqual({
      ok: true,
      cuts: [
        { imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 30 },
        { imageIndex: 1, startTime: 1, startFrame: 30, frameCount: 30 },
      ],
    })
  })

  it('applies the beat density before building the table', () => {
    const times = (density: CutPlanInput['density']) => {
      const plan = planCuts(input({ density, duration: 3 }))
      return plan.ok ? plan.cuts.map((c) => c.startTime) : plan.reason
    }
    expect(times('half')).toEqual([0, 2])
    expect(times('normal')).toEqual([0, 1, 2])
    expect(times('double')).toEqual([0, 0.5, 1, 1.5, 2, 2.5])
  })

  it('returns an empty table when there are no images', () => {
    expect(planCuts(input({ imageCount: 0 }))).toEqual({ ok: true, cuts: [] })
  })

  it('returns the reason instead of throwing for a half-typed row', () => {
    expect(planCuts(input({ rows: [{ start: '', beatsPerImage: 1, count: '' }] }))).toEqual({
      ok: false,
      reason: '区間 1の開始時刻を入れてください',
    })
  })

  it('returns the reason instead of throwing for input buildCutTable rejects', () => {
    const plan = planCuts(input({ rows: [{ start: 7, beatsPerImage: 1, count: '' }] }))
    expect(plan.ok).toBe(false)
    expect(plan.ok ? '' : plan.reason).toContain('sections[0].start')
  })
})

describe('planCutsFromSwitches', () => {
  function switchInput(overrides: Partial<SwitchPlanInput> = {}): SwitchPlanInput {
    return {
      beats: [0, 1, 2, 3, 4, 5],
      density: 'normal',
      switches: [0, 2],
      imageCount: 10,
      duration: 6,
      ...overrides,
    }
  }

  it('builds cuts at 30 fps from the switch beats', () => {
    expect(planCutsFromSwitches(switchInput())).toEqual({
      ok: true,
      cuts: [
        { imageIndex: 0, startTime: 0, startFrame: 0, frameCount: 60 },
        { imageIndex: 1, startTime: 2, startFrame: 60, frameCount: 120 },
      ],
    })
  })

  it('reads the switch indices against the beats after the density', () => {
    const times = (density: SwitchPlanInput['density']) => {
      const plan = planCutsFromSwitches(switchInput({ density, switches: [1, 2] }))
      return plan.ok ? plan.cuts.map((c) => c.startTime) : plan.reason
    }
    expect(times('half')).toEqual([2, 4])
    expect(times('normal')).toEqual([1, 2])
    expect(times('double')).toEqual([0.5, 1])
  })

  it('returns the reason instead of throwing for input the table rejects', () => {
    const plan = planCutsFromSwitches(switchInput({ density: 'half', switches: [3] }))
    expect(plan).toEqual({ ok: false, reason: 'switches[0] must be a beat index below 3: 3' })
  })
})

describe('formatSeconds', () => {
  it('shows three decimals', () => {
    expect(formatSeconds(9.9671)).toBe('9.967')
    expect(formatSeconds(0)).toBe('0.000')
    expect(formatSeconds(12)).toBe('12.000')
  })
})
