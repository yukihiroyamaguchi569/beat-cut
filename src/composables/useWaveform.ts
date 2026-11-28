import { ref, shallowRef, watch, type Ref } from 'vue'

/** Enough for the outline of the waveform, and keeps a long song small in memory. */
export const WAVEFORM_SAMPLE_RATE = 8000

export type WaveformStatus = 'none' | 'loading' | 'ready' | 'error'

/** Decodes the selected song in the browser and keeps its samples for drawing the waveform. */
export function useWaveform(file: Readonly<Ref<File | undefined>>) {
  const channels = shallowRef<Float32Array[]>([])
  const status = ref<WaveformStatus>('none')

  watch(
    file,
    async (next) => {
      channels.value = []
      status.value = next ? 'loading' : 'none'
      if (!next) return
      try {
        // An offline context needs no user action and holds no audio device.
        const context = new OfflineAudioContext(1, 1, WAVEFORM_SAMPLE_RATE)
        const buffer = await context.decodeAudioData(await next.arrayBuffer())
        if (file.value !== next) return
        channels.value = Array.from({ length: buffer.numberOfChannels }, (_, i) =>
          buffer.getChannelData(i),
        )
        status.value = 'ready'
      } catch {
        if (file.value === next) status.value = 'error'
      }
    },
    { immediate: true },
  )

  return { channels, status }
}
