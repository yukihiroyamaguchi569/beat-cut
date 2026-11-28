import { describe, expect, it } from 'vitest'
import { computed, nextTick, ref, shallowRef } from 'vue'
import { applyBeatDensity, type BeatDensity } from '../core/beatDensity'
import { useOrigin } from './useOrigin'

function setup() {
  const analysis = shallowRef<{ beats: number[] }>({
    beats: Array.from({ length: 16 }, (_, i) => i),
  })
  const density = ref<BeatDensity>('normal')
  const beatCount = computed(
    () => applyBeatDensity(analysis.value?.beats ?? [], density.value).length,
  )
  return { analysis, density, ...useOrigin(analysis, beatCount, density) }
}

describe('useOrigin', () => {
  it('starts at 0 and takes the chosen beat', () => {
    const o = setup()
    expect(o.origin.value).toBe(0)
    o.setOrigin(3)
    expect(o.origin.value).toBe(3)
  })

  it('moves with the density', async () => {
    const o = setup()
    o.setOrigin(3)
    o.density.value = 'double'
    await nextTick()
    expect(o.origin.value).toBe(6)
    o.density.value = 'half'
    await nextTick()
    expect(o.origin.value).toBe(1)
  })

  it('goes back to 0 when the beats are detected again', async () => {
    const o = setup()
    o.setOrigin(5)
    o.analysis.value = { beats: [0, 1, 2, 3, 4, 5, 6, 7] }
    await nextTick()
    expect(o.origin.value).toBe(0)
  })

  it('reads as 0 when the origin is past the beats, without throwing later', () => {
    const o = setup()
    o.setOrigin(15)
    expect(o.origin.value).toBe(15)
    o.analysis.value = { beats: [0, 1, 2] }
    // Before the watcher runs, the computed already falls back to 0.
    expect(o.origin.value).toBe(0)
  })
})
