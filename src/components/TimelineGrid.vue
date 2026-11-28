<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, shallowRef, watch } from 'vue'
import { BEATS_PER_BAR, beatIndexAt, formatBarBeat, layoutRows } from '../core/bars'
import { cancel, dragTo, endDrag, IDLE, press, startDrag, type PickState } from '../core/beatPicker'
import { formatRange, isSelected, selectionRange } from '../core/selection'
import { clearRange, fillRange, toggleSwitch } from '../core/switches'
import {
  beatCells,
  continuesBand,
  imageLabel,
  unusedSwitchCount,
  usedImageCount,
} from '../core/timelineCells'

const props = defineProps<{
  /** Beat times after the density is applied. */
  beats: readonly number[]
  /** Beat indices to switch on, ascending. */
  switches: readonly number[]
  imageCount: number
  currentTime: number
  /** Beat index of the first beat of bar 1. */
  origin: number
}>()
const emit = defineEmits<{ change: [switches: number[]]; origin: [beat: number] }>()

const FILL_STEPS = [1, 2, 4]

const rows = computed(() => layoutRows(props.beats.length, props.origin))
const cells = computed(() => beatCells(props.beats.length, props.switches, props.imageCount))
const used = computed(() => usedImageCount(props.switches.length, props.imageCount))
const unused = computed(() => unusedSwitchCount(props.switches.length, props.imageCount))
const playingBeat = computed(() => beatIndexAt(props.beats, props.currentTime))

const pick = shallowRef<PickState>(IDLE)
const selection = computed(() => pick.value.selection)
const range = computed(() => selection.value && selectionRange(selection.value))

// The beat indices mean other beats after a density change or a new analysis.
watch(
  () => props.beats,
  () => (pick.value = cancel(pick.value)),
)

function onPointerDown(event: PointerEvent, beat: number): void {
  if (event.button === 0 && !event.shiftKey) pick.value = startDrag(pick.value, beat)
}

function onPointerEnter(event: PointerEvent, beat: number): void {
  if ((event.buttons & 1) !== 0) pick.value = dragTo(pick.value, beat)
}

function onPointerUp(): void {
  pick.value = endDrag(pick.value)
}

function onClick(event: MouseEvent, beat: number): void {
  // detail 0 is a click from the keyboard.
  const result = press(pick.value, { beat, shift: event.shiftKey, keyboard: event.detail === 0 })
  pick.value = result.state
  if (result.toggle) emit('change', toggleSwitch(props.switches, beat))
}

function fill(step: number): void {
  if (range.value)
    emit('change', fillRange(props.switches, range.value.first, range.value.last, step))
}

function clear(): void {
  if (range.value) emit('change', clearRange(props.switches, range.value.first, range.value.last))
}

function onKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') pick.value = cancel(pick.value)
}

onMounted(() => {
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('keydown', onKey)
})

/** The 4 columns of one bar in a row. */
function barColumns(cells: readonly (number | null)[], bar: number): (number | null)[] {
  return cells.slice(bar * BEATS_PER_BAR, (bar + 1) * BEATS_PER_BAR)
}

function cellClass(beat: number, column: number) {
  const cell = cells.value[beat]
  if (!cell) return []
  return [
    cell.kind,
    {
      held: cell.kind === 'unused' && cell.held,
      joined: column > 0 && continuesBand(cell),
      playing: beat === playingBeat.value,
      selected: isSelected(selection.value, beat),
    },
  ]
}

function cellText(beat: number): string {
  const cell = cells.value[beat]
  return cell?.kind === 'switch' ? imageLabel(cell.image) : ''
}
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <h2>タイムライン</h2>
      <span class="note">画像 {{ used }} / {{ imageCount }} 枚を使用</span>
    </div>
    <div class="tools">
      <span>選んだ範囲を</span>
      <span class="range"
        >（{{ range ? formatRange(range, origin) : 'マスをドラッグして選ぶ' }}）</span
      >
      <button
        v-for="step in FILL_STEPS"
        :key="step"
        type="button"
        class="secondary"
        :disabled="!range"
        @click="fill(step)"
      >
        {{ step }} 拍ごと
      </button>
      <button type="button" class="secondary" :disabled="!range" @click="clear">
        切り替えなし
      </button>
    </div>
    <div class="tools">
      <span>1 小節目の頭: 選んだ拍を</span>
      <button
        type="button"
        class="secondary"
        :disabled="!range"
        @click="range && emit('origin', range.first)"
      >
        1 小節目の 1 拍目にする
      </button>
    </div>
    <ul class="legend">
      <li><span class="swatch switch"></span>切り替える拍</li>
      <li><span class="swatch hold"></span>同じ画像が続く</li>
      <li><span class="swatch playing"></span>再生中の拍</li>
      <li><span class="swatch selected"></span>選択中</li>
    </ul>
    <p v-if="unused > 0" class="note">
      切り替えが画像より {{ unused }} 個多いので、余りは使われません
    </p>
    <div class="timeline">
      <div v-for="(row, r) in rows" :key="r" class="timeline-row">
        <div v-for="(bar, b) in row.bars" :key="b" class="timeline-bar">
          <span class="bar-number">{{
            bar !== null && barColumns(row.cells, b).some((beat) => beat !== null) ? bar : ''
          }}</span>
          <div class="bar-cells">
            <template v-for="(beat, c) in barColumns(row.cells, b)" :key="c">
              <button
                v-if="beat !== null"
                type="button"
                class="beat"
                :class="cellClass(beat, b * BEATS_PER_BAR + c)"
                :aria-pressed="switches.includes(beat)"
                :aria-label="formatBarBeat(beat, origin)"
                @pointerdown="onPointerDown($event, beat)"
                @pointerenter="onPointerEnter($event, beat)"
                @click="onClick($event, beat)"
              >
                {{ cellText(beat) }}
              </button>
              <span v-else class="beat blank"></span>
            </template>
          </div>
        </div>
      </div>
    </div>
    <p class="note">
      マスを押すと、その拍で切り替える・切り替えないが入れ替わります。ドラッグで範囲を選べます（Shift
      を押しながら押すと、1 つだけ選べます）。
    </p>
  </section>
</template>
