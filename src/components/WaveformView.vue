<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watchPostEffect } from 'vue'
import type { WaveformStatus } from '../composables/useWaveform'
import { waveformPeaks, xToTime } from '../core/waveform'
import { drawWaveform } from './drawWaveform'

const props = defineProps<{
  channels: readonly Float32Array[]
  status: WaveformStatus
  duration: number
  beats: readonly number[]
  /** Time each cut comes on screen. */
  cutTimes: readonly number[]
  currentTime: number
}>()
const emit = defineEmits<{ seek: [time: number] }>()

const canvas = ref<HTMLCanvasElement>()
/** Size on screen in CSS pixels, and device pixels per CSS pixel. */
const size = ref({ width: 0, height: 0, ratio: 1 })
// One peak per device pixel column; recomputed only when the samples or the width change.
const peaks = computed(() =>
  waveformPeaks(props.channels, Math.round(size.value.width * size.value.ratio)),
)

let observer: ResizeObserver | undefined
// Matches only at the current ratio, so it reports when the window moves to another screen.
let ratioQuery: MediaQueryList | undefined

function updateRatio(): void {
  size.value = { ...size.value, ratio: window.devicePixelRatio || 1 }
  ratioQuery?.removeEventListener('change', updateRatio)
  ratioQuery = window.matchMedia(`(resolution: ${size.value.ratio}dppx)`)
  ratioQuery.addEventListener('change', updateRatio)
}

onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    if (!entry) return
    const { width, height } = entry.contentRect
    size.value = { width, height, ratio: window.devicePixelRatio || 1 }
  })
  if (canvas.value) observer.observe(canvas.value)
  updateRatio()
})
onBeforeUnmount(() => {
  observer?.disconnect()
  ratioQuery?.removeEventListener('change', updateRatio)
})

watchPostEffect(() => {
  if (!canvas.value) return
  drawWaveform(canvas.value, {
    ...size.value,
    peaks: peaks.value,
    beats: props.beats,
    cutTimes: props.cutTimes,
    currentTime: props.currentTime,
    duration: props.duration,
  })
})

function seekTo(event: MouseEvent): void {
  if (!canvas.value) return
  // Both measured unrounded, so a fractional width does not shift the time.
  const box = canvas.value.getBoundingClientRect()
  emit('seek', xToTime(event.clientX - box.left, props.duration, box.width))
}
</script>

<template>
  <div class="waveform">
    <canvas ref="canvas" aria-label="曲の波形。押すとその位置へ飛ぶ" @click="seekTo" />
    <p v-if="status === 'loading'" class="waveform-note">波形を読み込んでいます…</p>
    <p v-else-if="status === 'error'" class="waveform-note">この曲は波形を出せません</p>
  </div>
</template>
