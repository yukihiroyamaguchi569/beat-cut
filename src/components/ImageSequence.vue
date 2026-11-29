<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { CutPlan } from '../core/cutPlan'
import { revealScrollTop } from '../core/playhead'
import {
  activePosition,
  appendItem,
  cutIndexOfPosition,
  dropLineGap,
  duplicateItem,
  moveItem,
  positionForGap,
  removedImages,
  removeItem,
  usedPositions,
} from '../core/sequence'
import { imageLabel } from '../core/timelineCells'

const props = defineProps<{
  plan: CutPlan
  images: readonly { name: string; url: string }[]
  /** Indices into `images`, in the order they are shown. */
  sequence: readonly number[]
  /** Index in plan.cuts of the cut on screen now, or -1. */
  activeIndex: number
}>()
const emit = defineEmits<{
  change: [sequence: number[]]
  /** Index in plan.cuts to seek to. */
  seek: [cutIndex: number]
}>()

const cuts = computed(() => (props.plan.ok ? props.plan.cuts : []))
const used = computed(() => usedPositions(cuts.value, props.sequence.length))
const active = computed(() => activePosition(cuts.value, props.activeIndex))
const removed = computed(() => removedImages(props.sequence, props.images.length))

function select(position: number): void {
  const index = cutIndexOfPosition(cuts.value, position)
  if (index >= 0) emit('seek', index)
}

/** The position being dragged, and the gap it would drop into. */
const dragFrom = ref<number>()
const dragGap = ref<number>()
const lineGap = computed(() =>
  dragFrom.value === undefined || dragGap.value === undefined
    ? undefined
    : dropLineGap(dragFrom.value, dragGap.value),
)

function onDragStart(event: DragEvent, position: number): void {
  dragFrom.value = position
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    // Firefox starts a drag only when some data is set.
    event.dataTransfer.setData('text/plain', '')
  }
}

function onDragOver(event: DragEvent, position: number): void {
  if (dragFrom.value === undefined || !(event.currentTarget instanceof HTMLElement)) return
  event.preventDefault()
  const rect = event.currentTarget.getBoundingClientRect()
  dragGap.value = position + (event.clientX > rect.left + rect.width / 2 ? 1 : 0)
}

function onDrop(event: DragEvent): void {
  event.preventDefault()
  if (dragFrom.value !== undefined && lineGap.value !== undefined) {
    emit(
      'change',
      moveItem(props.sequence, dragFrom.value, positionForGap(dragFrom.value, lineGap.value)),
    )
  }
  onDragEnd()
}

function onDragEnd(): void {
  dragFrom.value = undefined
  dragGap.value = undefined
}

function itemClass(position: number) {
  return {
    active: position === active.value,
    unused: !used.value[position],
    dragging: position === dragFrom.value,
    'drop-before': lineGap.value === position,
    'drop-after': lineGap.value === props.sequence.length && position === props.sequence.length - 1,
  }
}

const scroller = ref<HTMLElement>()

// Keep the image on screen visible inside the scrolling list, also when the order changes.
watch(
  () => [active.value, props.sequence],
  async () => {
    await nextTick()
    const view = scroller.value
    const item = view?.querySelector('.sequence-list')?.children[active.value]
    if (!view || !(item instanceof HTMLElement)) return
    const viewRect = view.getBoundingClientRect()
    const itemRect = item.getBoundingClientRect()
    view.scrollTop = revealScrollTop(
      { scrollTop: view.scrollTop, height: view.clientHeight, topInset: 0 },
      { top: itemRect.top - viewRect.top + view.scrollTop, height: itemRect.height },
    )
  },
)
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <h2>出す順</h2>
      <span v-if="sequence.length > 0" class="note">全 {{ sequence.length }} 枚</span>
    </div>
    <p v-if="!plan.ok" class="error" role="alert">表を作れません: {{ plan.reason }}</p>
    <p v-else-if="sequence.length === 0" class="note">
      {{
        images.length === 0
          ? '画像のフォルダを選ぶと、ここに並びます'
          : '出す順が空です。外した画像を押すと戻せます'
      }}
    </p>
    <div v-else ref="scroller" class="sequence-scroll">
      <ol class="sequence-list">
        <li
          v-for="(image, i) in sequence"
          :key="i"
          class="sequence-item"
          :class="itemClass(i)"
          draggable="true"
          @dragstart="onDragStart($event, i)"
          @dragover="onDragOver($event, i)"
          @drop="onDrop"
          @dragend="onDragEnd"
        >
          <button
            type="button"
            class="sequence-pick"
            :aria-disabled="!used[i]"
            :aria-current="i === active ? 'true' : undefined"
            @click="select(i)"
          >
            <img class="thumb" :src="images[image]?.url" alt="" draggable="false" />
            <span class="sequence-number">{{ imageLabel(i) }}</span>
            <span class="sequence-name">{{ images[image]?.name }}</span>
          </button>
          <div class="sequence-actions">
            <button
              type="button"
              class="secondary"
              :aria-label="`${imageLabel(i)} を複製する`"
              @click="emit('change', duplicateItem(sequence, i))"
            >
              ⧉
            </button>
            <button
              type="button"
              class="secondary"
              :aria-label="`${imageLabel(i)} を外す`"
              @click="emit('change', removeItem(sequence, i))"
            >
              ×
            </button>
          </div>
        </li>
      </ol>
    </div>
    <p v-if="plan.ok && sequence.length > 0" class="note">
      ドラッグで並べ替えられます。薄い画像は、切り替えが足りず出てきません。
    </p>
    <div v-if="removed.length > 0" class="removed">
      <h3>外した画像</h3>
      <ul class="removed-list">
        <li v-for="image in removed" :key="image">
          <button
            type="button"
            class="sequence-pick"
            :aria-label="`${images[image]?.name} を最後に戻す`"
            @click="emit('change', appendItem(sequence, image))"
          >
            <img class="thumb" :src="images[image]?.url" alt="" />
            <span class="sequence-name">{{ images[image]?.name }}</span>
          </button>
        </li>
      </ul>
      <p class="note">押すと、出す順の最後に戻ります。</p>
    </div>
  </section>
</template>
