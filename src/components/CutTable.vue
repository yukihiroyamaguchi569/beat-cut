<script setup lang="ts">
import { formatSeconds, type CutPlan } from '../core/cutPlan'

defineProps<{
  plan: CutPlan | undefined
  images: readonly { name: string; url: string }[]
}>()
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
    <table v-else class="cuts">
      <thead>
        <tr>
          <th>画像</th>
          <th>画像名</th>
          <th class="num">開始（秒）</th>
          <th class="num">開始フレーム</th>
          <th class="num">フレーム数</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="cut in plan.cuts" :key="cut.imageIndex">
          <td><img class="thumb" :src="images[cut.imageIndex]?.url" alt="" /></td>
          <td>{{ images[cut.imageIndex]?.name }}</td>
          <td class="num">{{ formatSeconds(cut.startTime) }}</td>
          <td class="num">{{ cut.startFrame }}</td>
          <td class="num">{{ cut.frameCount }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>
