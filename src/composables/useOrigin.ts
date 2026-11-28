import { computed, ref, watch, type Ref } from 'vue'
import type { BeatDensity } from '../core/beatDensity'
import { originWithin } from '../core/selection'
import { rescaleBeat } from '../core/switches'

/**
 * The beat index that is the first beat of bar 1. It moves with the density, starts over
 * at 0 for new beats, and reads as 0 whenever it is not one of the current beats.
 */
export function useOrigin(
  analysis: Ref<unknown>,
  beatCount: Ref<number>,
  density: Ref<BeatDensity>,
) {
  const chosen = ref(0)

  watch(analysis, () => {
    chosen.value = 0
  })
  watch(density, (to, from) => {
    chosen.value = rescaleBeat(chosen.value, from, to)
  })

  const origin = computed(() => originWithin(chosen.value, beatCount.value))

  function setOrigin(beat: number): void {
    chosen.value = beat
  }

  return { origin, setOrigin }
}
