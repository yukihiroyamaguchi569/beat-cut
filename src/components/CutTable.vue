<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { formatSeconds, type CutPlan } from '../core/cutPlan'
import { revealScrollTop } from '../core/playhead'

const props = defineProps<{
  plan: CutPlan | undefined
  images: readonly { name: string; url: string }[]
  /** Index in plan.cuts of the row on screen now, or -1. */
  activeIndex: number
}>()
const emit = defineEmits<{ seek: [index: number] }>()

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
    <h2>カット表</h2>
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
            <th class="num">開始（秒）</th>
            <th class="num">開始フレーム</th>
            <th class="num">フレーム数</th>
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
            <td class="num">{{ formatSeconds(cut.startTime) }}</td>
            <td class="num">{{ cut.startFrame }}</td>
            <td class="num">{{ cut.frameCount }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
