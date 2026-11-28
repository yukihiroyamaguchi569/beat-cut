<script setup lang="ts">
import { computed } from 'vue'
import { BEATS_PER_BAR, beatIndexAt, formatBarBeat, layoutRows } from '../core/bars'
import { toggleSwitch } from '../core/switches'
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
}>()
const emit = defineEmits<{ change: [switches: number[]] }>()

const rows = computed(() => layoutRows(props.beats.length, 0))
const cells = computed(() => beatCells(props.beats.length, props.switches, props.imageCount))
const used = computed(() => usedImageCount(props.switches.length, props.imageCount))
const unused = computed(() => unusedSwitchCount(props.switches.length, props.imageCount))
const playingBeat = computed(() => beatIndexAt(props.beats, props.currentTime))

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
    <p v-if="unused > 0" class="note">
      切り替えが画像より {{ unused }} 個多いので、余りは使われません
    </p>
    <div class="timeline">
      <div v-for="(row, r) in rows" :key="r" class="timeline-row">
        <div v-for="(bar, b) in row.bars" :key="b" class="timeline-bar">
          <span class="bar-number">{{
            barColumns(row.cells, b).some((beat) => beat !== null) ? bar : ''
          }}</span>
          <div class="bar-cells">
            <template v-for="(beat, c) in barColumns(row.cells, b)" :key="c">
              <button
                v-if="beat !== null"
                type="button"
                class="beat"
                :class="cellClass(beat, b * BEATS_PER_BAR + c)"
                :aria-pressed="switches.includes(beat)"
                :aria-label="formatBarBeat(beat, 0)"
                @click="emit('change', toggleSwitch(switches, beat))"
              >
                {{ cellText(beat) }}
              </button>
              <span v-else class="beat blank"></span>
            </template>
          </div>
        </div>
      </div>
    </div>
    <p class="note">マスを押すと、その拍で切り替える・切り替えないが入れ替わります。</p>
  </section>
</template>
