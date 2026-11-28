<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BEATS_PER_BAR, type TimelineRow } from '../core/bars'
import { rowPeaks, rowSpans, rowTimeToX, rowXToTime } from '../core/rowWave'
import { drawRowWave } from './drawRowWave'

const props = defineProps<{
  row: TimelineRow
  /** Beat times after the density is applied. */
  beats: readonly number[]
  duration: number
  origin: number
  /** Waveform heights of the whole song, `peaksPerSecond` slices a second. */
  peaks: readonly number[]
  peaksPerSecond: number
  ratio: number
  /** Only read to redraw in the new colours when the scheme changes. */
  dark: boolean
  /** The play position is in this row. */
  playing: boolean
  currentTime: number
}>()
const emit = defineEmits<{ seek: [time: number] }>()
defineSlots<{ cell(props: { beat: number | null; column: number }): unknown }>()

const root = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const cellsEl = ref<HTMLElement>()
/** Measured column edges and canvas size, in CSS pixels. */
const box = ref({ lefts: [] as number[], width: 0, height: 0 })

const spans = computed(() =>
  rowSpans({
    cells: props.row.cells,
    beats: props.beats,
    duration: props.duration,
    origin: props.origin,
    columnLefts: box.value.lefts,
    width: box.value.width,
  }),
)
const heights = computed(() =>
  rowPeaks({
    peaks: props.peaks,
    peaksPerSecond: props.peaksPerSecond,
    spans: spans.value,
    ratio: props.ratio,
    columns: Math.round(box.value.width * props.ratio),
  }),
)
// Moves an element instead of redrawing the canvas on every frame.
const lineX = computed(() =>
  props.playing ? rowTimeToX(spans.value, props.currentTime) : undefined,
)

/** Read where the cells really are, so the waveform follows any layout. */
function measure(): void {
  if (!canvas.value || !cellsEl.value) return
  const origin = canvas.value.getBoundingClientRect()
  const columns = cellsEl.value.querySelectorAll('.bar-cells > *')
  box.value = {
    lefts: Array.from(columns, (column) => column.getBoundingClientRect().left - origin.left),
    width: origin.width,
    height: origin.height,
  }
}

let observer: ResizeObserver | undefined
onMounted(() => {
  observer = new ResizeObserver(measure)
  if (root.value) observer.observe(root.value)
  measure()
})
onBeforeUnmount(() => observer?.disconnect())
watch(
  () => props.row,
  () => nextTick(measure),
)

function draw(): void {
  if (!canvas.value) return
  drawRowWave(canvas.value, {
    width: box.value.width,
    height: box.value.height,
    ratio: props.ratio,
    peaks: heights.value,
    spans: spans.value,
    playing: props.playing,
  })
}
// The colours come from CSS variables, so a scheme change redraws too. Moving the play position
// within the row does not; only entering or leaving the row does.
watch([heights, spans, () => props.ratio, () => props.dark, () => props.playing], draw, {
  flush: 'post',
})

function seekAt(event: MouseEvent): void {
  if (!canvas.value) return
  const time = rowXToTime(spans.value, event.clientX - canvas.value.getBoundingClientRect().left)
  if (time !== undefined) emit('seek', time)
}

/** The 4 columns of one bar in the row, with their column numbers. */
function barColumns(bar: number): { beat: number | null; column: number }[] {
  return props.row.cells
    .slice(bar * BEATS_PER_BAR, (bar + 1) * BEATS_PER_BAR)
    .map((beat, i) => ({ beat, column: bar * BEATS_PER_BAR + i }))
}
</script>

<template>
  <div ref="root" class="timeline-row" :class="{ playing }">
    <div class="row-bars">
      <span v-for="(bar, b) in row.bars" :key="b" class="bar-number">{{
        bar !== null && barColumns(b).some((c) => c.beat !== null) ? bar : ''
      }}</span>
    </div>
    <canvas
      ref="canvas"
      class="row-wave"
      aria-label="この行の波形。押すとその位置へ飛ぶ"
      @click="seekAt"
    />
    <div ref="cellsEl" class="row-cells">
      <div v-for="(_, b) in row.bars" :key="b" class="bar-cells">
        <template v-for="c in barColumns(b)" :key="c.column">
          <slot name="cell" :beat="c.beat" :column="c.column" />
        </template>
      </div>
    </div>
    <div v-if="lineX !== undefined" class="playhead" :style="{ left: `${lineX}px` }"></div>
  </div>
</template>
