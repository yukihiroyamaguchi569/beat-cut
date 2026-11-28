<script setup lang="ts">
import type { SectionRow } from '../core/sectionRows'

const rows = defineModel<(SectionRow & { id: number })[]>('rows', { required: true })
const emit = defineEmits<{ add: []; remove: [id: number] }>()
</script>

<template>
  <section class="panel">
    <h2>区間</h2>
    <table class="sections">
      <thead>
        <tr>
          <th>開始（秒）</th>
          <th>何拍で 1 枚</th>
          <th>枚数</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id">
          <td><input v-model="row.start" type="number" min="0" step="0.001" /></td>
          <td><input v-model="row.beatsPerImage" type="number" min="1" step="1" /></td>
          <td>
            <input v-model="row.count" type="number" min="1" step="1" placeholder="次の区間まで" />
          </td>
          <td>
            <button type="button" class="secondary" @click="emit('remove', row.id)">消す</button>
          </td>
        </tr>
      </tbody>
    </table>
    <button type="button" class="secondary" @click="emit('add')">区間を足す</button>
  </section>
</template>
