<script setup lang="ts">
import type { ClickMode } from '../core/clicks'
import { formatClock } from '../core/playhead'

defineProps<{
  /** Image on screen now; undefined shows black. */
  imageUrl: string | undefined
  currentTime: number
  duration: number
  frame: number
  playing: boolean
  error: string | undefined
  exporting: boolean
  exportError: string | undefined
}>()
const click = defineModel<ClickMode>('click', { required: true })
const emit = defineEmits<{ toggle: []; seek: [time: number]; export: [] }>()

const clickOptions: { value: ClickMode; label: string }[] = [
  { value: 'off', label: 'なし' },
  { value: 'every', label: '拍ごと' },
  { value: 'alternate', label: '1 拍おき' },
]

function seekTo(event: Event): void {
  if (event.target instanceof HTMLInputElement) emit('seek', event.target.valueAsNumber)
}
</script>

<template>
  <section class="panel">
    <h2>プレビュー</h2>
    <div class="screen">
      <img v-if="imageUrl" :src="imageUrl" alt="" />
    </div>
    <div class="transport">
      <button type="button" @click="emit('toggle')">{{ playing ? '一時停止' : '再生' }}</button>
      <input
        class="seek"
        type="range"
        min="0"
        :max="duration"
        step="0.01"
        :value="currentTime"
        aria-label="再生位置"
        @input="seekTo"
      />
      <span class="clock">{{ formatClock(currentTime) }} / {{ formatClock(duration) }} 秒</span>
      <span class="clock">フレーム {{ frame }}</span>
    </div>
    <slot />
    <fieldset class="choice">
      <legend>クリック</legend>
      <label v-for="option in clickOptions" :key="option.value">
        <input v-model="click" type="radio" name="click" :value="option.value" />
        {{ option.label }}
      </label>
    </fieldset>
    <p v-if="error" class="error" role="alert">再生できません: {{ error }}</p>
    <div class="transport">
      <button type="button" :disabled="exporting" @click="emit('export')">
        {{ exporting ? '書き出しています…' : 'MP4 を書き出す' }}
      </button>
    </div>
    <p v-if="exportError" class="error" role="alert">書き出せません: {{ exportError }}</p>
  </section>
</template>
