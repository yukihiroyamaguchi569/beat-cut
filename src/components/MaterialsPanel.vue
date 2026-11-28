<script setup lang="ts">
import type { BeatDensity } from '../core/beatDensity'
import type { BeatsResult } from '../core/beatsResponse'
import { formatSeconds } from '../core/cutPlan'

defineProps<{
  audioName: string | undefined
  imageCount: number
  loading: boolean
  error: string | undefined
  analysis: BeatsResult | undefined
  beatCount: number
  interval: number | undefined
}>()
const density = defineModel<BeatDensity>('density', { required: true })
const emit = defineEmits<{
  audio: [file: File | undefined]
  images: [files: File[]]
  analyze: []
}>()

const densityOptions: { value: BeatDensity; label: string }[] = [
  { value: 'half', label: '半分' },
  { value: 'normal', label: 'そのまま' },
  { value: 'double', label: '倍' },
]

function selectedFiles(event: Event): File[] {
  return event.target instanceof HTMLInputElement ? Array.from(event.target.files ?? []) : []
}
</script>

<template>
  <section class="panel">
    <h2>素材</h2>
    <div class="field">
      <span>曲</span>
      <label class="file-button">
        ファイルを選択
        <input type="file" accept="audio/*" @change="emit('audio', selectedFiles($event)[0])" />
      </label>
    </div>
    <p class="note">{{ audioName ?? '曲を選んでください' }}</p>
    <div class="field">
      <span>画像のフォルダ</span>
      <label class="file-button">
        フォルダを選択
        <input type="file" webkitdirectory @change="emit('images', selectedFiles($event))" />
      </label>
    </div>
    <p class="note">画像 {{ imageCount }} 枚</p>

    <button type="button" :disabled="!audioName || loading" @click="emit('analyze')">
      {{ loading ? '拍を調べています…' : '拍を調べる' }}
    </button>
    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <template v-if="analysis">
      <dl class="stats">
        <dt>BPM</dt>
        <dd>{{ analysis.tempo.toFixed(1) }}</dd>
        <dt>曲の長さ</dt>
        <dd>{{ formatSeconds(analysis.duration) }} 秒</dd>
        <dt>拍の数</dt>
        <dd>{{ beatCount }}</dd>
        <dt>拍の間隔</dt>
        <dd>{{ interval === undefined ? '—' : `${formatSeconds(interval)} 秒` }}</dd>
      </dl>
      <fieldset class="density">
        <legend>拍の細かさ</legend>
        <label v-for="option in densityOptions" :key="option.value">
          <input v-model="density" type="radio" name="density" :value="option.value" />
          {{ option.label }}
        </label>
      </fieldset>
    </template>
  </section>
</template>
