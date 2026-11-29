<script setup lang="ts">
defineProps<{
  /** What the materials are, once the beats are known; undefined hides it and the materials and export buttons. */
  summary: string | undefined
  materialsOpen: boolean
  exporting: boolean
  /** Some cut is on screen, so there is a video to export. */
  canExport: boolean
  exportError: string | undefined
}>()
const emit = defineEmits<{ toggleMaterials: []; export: [] }>()
</script>

<template>
  <header class="app-header">
    <h1>beat-cut</h1>
    <template v-if="summary">
      <span class="summary">{{ summary }}</span>
      <button type="button" class="secondary small" @click="emit('toggleMaterials')">
        {{ materialsOpen ? '素材を閉じる' : '素材を変更' }}
      </button>
      <button
        type="button"
        class="export"
        :disabled="exporting || !canExport"
        @click="emit('export')"
      >
        {{ exporting ? '書き出しています…' : 'MP4 を書き出す' }}
      </button>
    </template>
  </header>
  <p v-if="summary && exportError" class="error header-error" role="alert">
    書き出せません: {{ exportError }}
  </p>
</template>
