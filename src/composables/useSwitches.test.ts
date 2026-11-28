import { describe, expect, it } from 'vitest'
import { computed, nextTick, ref, shallowRef } from 'vue'
import { applyBeatDensity, type BeatDensity } from '../core/beatDensity'
import { useSwitches } from './useSwitches'

function setup() {
  const analysis = shallowRef<{ beats: number[] }>()
  const density = ref<BeatDensity>('normal')
  const imageCount = ref(3)
  const beatCount = computed(
    () => applyBeatDensity(analysis.value?.beats ?? [], density.value).length,
  )
  const state = useSwitches(analysis, beatCount, imageCount, density)
  return { analysis, density, imageCount, ...state }
}

const sixteenBeats = { beats: Array.from({ length: 16 }, (_, i) => i) }

describe('useSwitches', () => {
  it('starts empty and lays out the initial switches when the beats arrive', async () => {
    const s = setup()
    expect(s.switches.value).toEqual([])
    s.analysis.value = sixteenBeats
    await nextTick()
    expect(s.switches.value).toEqual([0, 4, 8])
  })

  it('follows the image count and density while unedited', async () => {
    const s = setup()
    s.analysis.value = sixteenBeats
    await nextTick()
    s.imageCount.value = 5
    await nextTick()
    expect(s.switches.value).toEqual([0, 4, 8, 12])
    s.density.value = 'half'
    await nextTick()
    expect(s.switches.value).toEqual([0, 4])
  })

  it('keeps edited switches when the image count changes', async () => {
    const s = setup()
    s.analysis.value = sixteenBeats
    await nextTick()
    s.edit([1, 3])
    s.imageCount.value = 10
    await nextTick()
    expect(s.switches.value).toEqual([1, 3])
  })

  it('moves edited switches to the new density and keeps them in range', async () => {
    const s = setup()
    s.analysis.value = sixteenBeats
    await nextTick()
    s.edit([2, 15])
    s.density.value = 'double'
    await nextTick()
    expect(s.switches.value).toEqual([4, 30])
    s.density.value = 'half'
    await nextTick()
    // Double-density beat 30 falls between two half-density beats, so it is dropped.
    expect(s.switches.value).toEqual([1])
  })

  it('starts over from the initial switches when the beats are detected again', async () => {
    const s = setup()
    s.analysis.value = sixteenBeats
    await nextTick()
    s.edit([5])
    s.analysis.value = { beats: [0, 1, 2, 3, 4, 5, 6, 7, 8] }
    await nextTick()
    expect(s.switches.value).toEqual([0, 4, 8])
    s.imageCount.value = 1
    await nextTick()
    expect(s.switches.value).toEqual([0])
  })

  it('clears the switches when the beats are dropped', async () => {
    const s = setup()
    s.analysis.value = sixteenBeats
    await nextTick()
    s.edit([5])
    s.analysis.value = undefined
    await nextTick()
    expect(s.switches.value).toEqual([])
  })
})
