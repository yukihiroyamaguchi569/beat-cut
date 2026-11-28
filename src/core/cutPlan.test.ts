import { describe, expect, it } from 'vitest'
import { FPS, formatSeconds, planCutsFromSwitches, type SwitchPlanInput } from './cutPlan'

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
    expect(FPS).toBe(30)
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
