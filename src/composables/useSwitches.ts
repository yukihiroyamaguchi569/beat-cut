import { ref, watch, type Ref } from 'vue'
import type { BeatDensity } from '../core/beatDensity'
import { initialSwitches, rescaleSwitches } from '../core/switches'

/**
 * The beats to switch images on. Until the user edits them they follow the initial layout
 * for the current beats and images; once edited they are kept, and only moved when the
 * density changes. New beats (`analysis` changes) start over from the initial layout.
 */
export function useSwitches(
  analysis: Ref<unknown>,
  beatCount: Ref<number>,
  imageCount: Ref<number>,
  density: Ref<BeatDensity>,
) {
  const switches = ref<number[]>([])
  const edited = ref(false)

  function reset(): void {
    switches.value = initialSwitches(beatCount.value, imageCount.value)
  }

  watch(analysis, () => {
    edited.value = false
    reset()
  })
  watch(imageCount, () => {
    if (!edited.value) reset()
  })
  watch(density, (to, from) => {
    if (edited.value) switches.value = rescaleSwitches(switches.value, from, to)
    else reset()
  })

  function edit(next: number[]): void {
    switches.value = next
    edited.value = true
  }

  return { switches, edit }
}
