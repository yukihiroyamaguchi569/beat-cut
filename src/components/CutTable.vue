<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { formatBarBeat } from '../core/bars'
import type { CutPlan } from '../core/cutPlan'
import { cutBeats } from '../core/labels'
import { revealScrollTop } from '../core/playhead'

const props = defineProps<{
  plan: CutPlan | undefined
  images: readonly { name: string; url: string }[]
  /** Index in plan.cuts of the row on screen now, or -1. */
  activeIndex: number
  /** The switches the plan was made from, the beat count, and the first beat of bar 1. */
  switches: readonly number[]
  beatCount: number
  origin: number
}>()
const emit = defineEmits<{ seek: [index: number] }>()

const cuts = computed(() => (props.plan?.ok ? props.plan.cuts : []))
const beatsOfCuts = computed(() =>
  cutBeats(cuts.value, props.switches, props.images.length, props.beatCount),
)

const scroller = ref<HTMLElement>()
const body = ref<HTMLTableSectionElement>()

// Keep the highlighted row visible inside the scrolling table, also when the rows change.
watch(
  () => [props.activeIndex, props.plan],
  async () => {
    await nextTick()
    const view = scroller.value
    const row = body.value?.rows[props.activeIndex]
    if (!view || !row) return
    const viewRect = view.getBoundingClientRect()
    const rowRect = row.getBoundingClientRect()
    view.scrollTop = revealScrollTop(
      {
        scrollTop: view.scrollTop,
        height: view.clientHeight,
        topInset: view.querySelector('thead')?.getBoundingClientRect().height ?? 0,
      },
      { top: rowRect.top - viewRect.top + view.scrollTop, height: rowRect.height },
    )
  },
)
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <h2>カット表</h2>
      <span v-if="cuts.length > 0" class="note">全 {{ cuts.length }} 行</span>
    </div>
    <p v-if="!plan" class="note">曲を選んで「拍を調べる」を押すと、表が出ます</p>
    <p v-else-if="!plan.ok" class="error" role="alert">表を作れません: {{ plan.reason }}</p>
    <p v-else-if="plan.cuts.length === 0" class="note">
      {{
        images.length === 0 ? '画像のフォルダを選ぶと、表が出ます' : '表に出せるカットがありません'
      }}
    </p>
    <div v-else ref="scroller" class="cuts-scroll">
      <table class="cuts">
        <thead>
          <tr>
            <th>画像</th>
            <th>画像名</th>
            <th class="num">開始</th>
            <th class="num">長さ</th>
          </tr>
        </thead>
        <tbody ref="body">
          <tr
            v-for="(cut, i) in plan.cuts"
            :key="cut.imageIndex"
            :class="{ active: i === activeIndex }"
            @click="emit('seek', i)"
          >
            <td><img class="thumb" :src="images[cut.imageIndex]?.url" alt="" /></td>
            <td>{{ images[cut.imageIndex]?.name }}</td>
            <td class="num">{{ formatBarBeat(beatsOfCuts[i]?.start ?? 0, origin) }}</td>
            <td class="num">{{ beatsOfCuts[i]?.length }} 拍</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
