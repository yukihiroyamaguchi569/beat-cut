<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { fetchBeats } from './api/beats'
import AppHeader from './components/AppHeader.vue'
import ImageSequence from './components/ImageSequence.vue'
import MaterialsPanel from './components/MaterialsPanel.vue'
import PreviewPlayer from './components/PreviewPlayer.vue'
import TimelineGrid from './components/TimelineGrid.vue'
import { applyBeatDensity, medianInterval, type BeatDensity } from './core/beatDensity'
import type { BeatsResult } from './core/beatsResponse'
import type { ClickMode } from './core/clicks'
import { FPS, planCutsFromSwitches } from './core/cutPlan'
import { pickImageFiles } from './core/imageFiles'
import { materialSummary, nowLabel } from './core/labels'
import { cutIndexAt, cutSeekTime } from './core/playhead'
import { initialSequence, resolveCuts } from './core/sequence'
import { beatsBeforeEnd } from './core/timelineCells'
import { useClicks } from './composables/useClicks'
import { useExport } from './composables/useExport'
import { useOrigin } from './composables/useOrigin'
import { usePlayback } from './composables/usePlayback'
import { useSwitches } from './composables/useSwitches'
import { useWaveform } from './composables/useWaveform'

const audio = shallowRef<File>()
const images = shallowRef<{ name: string; url: string; file: File }[]>([])
/** Indices into `images` in the order they are shown; the k-th switch shows sequence[k]. */
const sequence = ref<number[]>([])
const analysis = shallowRef<BeatsResult>()
/** The song whose beats are being fetched. */
const pendingAudio = shallowRef<File>()
// Only the current song's request counts, so picking another song re-enables the button.
const loading = computed(
  () => pendingAudio.value !== undefined && pendingAudio.value === audio.value,
)
const error = ref<string>()
const density = ref<BeatDensity>('normal')
const clickMode = ref<ClickMode>('off')

const beats = computed(() => applyBeatDensity(analysis.value?.beats ?? [], density.value))
const interval = computed(() => medianInterval(beats.value))
const switchableBeats = computed(() => beatsBeforeEnd(beats.value, analysis.value?.duration ?? 0))
const { switches, edit: editSwitches } = useSwitches(
  analysis,
  computed(() => switchableBeats.value.length),
  computed(() => sequence.value.length),
  density,
)
const { origin, setOrigin } = useOrigin(
  analysis,
  computed(() => switchableBeats.value.length),
  density,
)
const plan = computed(() =>
  analysis.value
    ? planCutsFromSwitches({
        beats: analysis.value.beats,
        density: density.value,
        switches: switches.value,
        imageCount: sequence.value.length,
        duration: analysis.value.duration,
      })
    : undefined,
)

const playback = usePlayback(audio)
const clicks = useClicks(clickMode, beats, playback)
const waveform = useWaveform(audio)
const cuts = computed(() => (plan.value?.ok ? plan.value.cuts : []))
const activeIndex = computed(() => cutIndexAt(cuts.value, playback.currentTime.value, FPS))
const activeImageUrl = computed(() => {
  const cut = cuts.value[activeIndex.value]
  const image = cut && sequence.value[cut.imageIndex]
  return image === undefined ? undefined : images.value[image]?.url
})

const summary = computed(() =>
  analysis.value && audio.value
    ? materialSummary({
        audioName: audio.value.name,
        imageCount: images.value.length,
        tempo: analysis.value.tempo,
        beatCount: beats.value.length,
      })
    : undefined,
)
/** The materials panel, folded away once the beats are known; always shown before that. */
const materialsOpen = ref(false)
watch(analysis, () => (materialsOpen.value = false))

// The controls disappear with the beats, so do not leave the song playing unseen.
watch(
  () => analysis.value === undefined,
  (gone) => {
    if (gone) playback.pause()
  },
)

function togglePlayback(): void {
  playback.toggle()
  // Inside the click, so the browser lets the click sound start.
  clicks.unlock()
}

const exporter = useExport()

function exportCuts(): void {
  void exporter.start(
    audio.value,
    images.value.map((image) => image.file),
    resolveCuts(cuts.value, sequence.value),
    FPS,
  )
}

function seekToCut(index: number): void {
  const cut = cuts.value[index]
  if (cut) playback.seek(cutSeekTime(cut, FPS))
}

function selectAudio(file: File | undefined): void {
  audio.value = file
  analysis.value = undefined
  error.value = undefined
}

function revokeImages(): void {
  images.value.forEach((image) => URL.revokeObjectURL(image.url))
}

function selectImages(files: File[]): void {
  revokeImages()
  images.value = pickImageFiles(files).map((file) => ({
    name: file.name,
    url: URL.createObjectURL(file),
    file,
  }))
  sequence.value = initialSequence(images.value.length)
}

async function analyze(): Promise<void> {
  const file = audio.value
  if (!file) return
  pendingAudio.value = file
  error.value = undefined
  try {
    const result = await fetchBeats(file)
    if (audio.value === file) analysis.value = result
  } catch (e) {
    if (audio.value === file) error.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (pendingAudio.value === file) pendingAudio.value = undefined
  }
}

onBeforeUnmount(revokeImages)
</script>

<template>
  <AppHeader
    :summary="summary"
    :materials-open="materialsOpen"
    :exporting="exporter.exporting.value"
    :can-export="cuts.length > 0"
    :export-error="exporter.error.value"
    @toggle-materials="materialsOpen = !materialsOpen"
    @export="exportCuts"
  />
  <main class="layout">
    <MaterialsPanel
      v-if="!analysis || materialsOpen"
      v-model:density="density"
      class="materials"
      :audio-name="audio?.name"
      :image-count="images.length"
      :loading="loading"
      :error="error"
      :analysis="analysis"
      :beat-count="beats.length"
      :interval="interval"
      @audio="selectAudio"
      @images="selectImages"
      @analyze="analyze"
    />
    <div v-if="analysis && plan" class="columns">
      <div class="column">
        <PreviewPlayer
          v-model:click="clickMode"
          :image-url="activeImageUrl"
          :current-time="playback.currentTime.value"
          :duration="playback.duration.value"
          :now="nowLabel(switchableBeats, playback.currentTime.value, origin)"
          :playing="playback.playing.value"
          :error="playback.error.value"
          @toggle="togglePlayback"
          @seek="playback.seek"
        />
        <ImageSequence
          :plan="plan"
          :images="images"
          :sequence="sequence"
          :active-index="activeIndex"
          @change="sequence = $event"
          @seek="seekToCut"
        />
      </div>
      <div class="column">
        <TimelineGrid
          :beats="switchableBeats"
          :switches="switches"
          :image-count="sequence.length"
          :current-time="playback.currentTime.value"
          :origin="origin"
          :duration="analysis.duration"
          :channels="waveform.channels.value"
          :wave-status="waveform.status.value"
          @change="editSwitches"
          @origin="setOrigin"
          @seek="playback.seek"
        />
      </div>
    </div>
  </main>
</template>
