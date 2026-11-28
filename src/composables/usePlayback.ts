import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { playErrorMessage } from '../core/playhead'

/** Plays the selected song in an <audio> element and tracks the play position every frame. */
export function usePlayback(file: Readonly<Ref<File | undefined>>) {
  const audio = new Audio()
  const currentTime = ref(0)
  const duration = ref(0)
  const playing = ref(false)
  const error = ref<string>()
  /** Counts seeks, so others can tell the play position jumped. */
  const seeks = ref(0)
  /** Play position read from the element now, finer than `currentTime`, which follows frames. */
  const position = (): number => audio.currentTime
  let url: string | undefined
  const ticker = trackAudio(audio, { currentTime, duration, playing, error })

  function release(): void {
    audio.pause()
    ticker.stop()
    if (url !== undefined) URL.revokeObjectURL(url)
    url = undefined
    audio.removeAttribute('src')
    audio.load()
  }

  watch(
    file,
    (next) => {
      release()
      currentTime.value = 0
      duration.value = 0
      error.value = undefined
      if (!next) return
      url = URL.createObjectURL(next)
      audio.src = url
    },
    { immediate: true },
  )

  // The 'pause' event comes a moment later; say so now so booked clicks are dropped at once.
  function pause(): void {
    audio.pause()
    playing.value = false
  }

  function toggle(): void {
    if (!audio.paused) return pause()
    error.value = undefined
    audio.play().catch((e: unknown) => {
      playing.value = !audio.paused
      error.value = playErrorMessage(e)
    })
  }

  function seek(time: number): void {
    audio.currentTime = time
    currentTime.value = time
    seeks.value++
  }

  onScopeDispose(release)

  return { currentTime, duration, playing, error, seeks, position, toggle, pause, seek }
}

interface PlaybackState {
  currentTime: Ref<number>
  duration: Ref<number>
  playing: Ref<boolean>
  error: Ref<string | undefined>
}

/** Mirrors the audio element into `state`; the returned ticker reads the time every frame. */
function trackAudio(audio: HTMLAudioElement, state: PlaybackState): ReturnType<typeof everyFrame> {
  const syncTime = (): void => {
    state.currentTime.value = audio.currentTime
  }
  const ticker = everyFrame(syncTime)
  audio.addEventListener('play', () => {
    state.playing.value = true
    ticker.start()
  })
  // Also fires when the song ends.
  audio.addEventListener('pause', () => {
    state.playing.value = false
    ticker.stop()
    syncTime()
  })
  // The browser may land the seek elsewhere than asked; show where it really is.
  audio.addEventListener('seeked', syncTime)
  audio.addEventListener('error', () => {
    // Without this, `paused` can stay false and the next press of play would only pause.
    audio.pause()
    state.playing.value = false
    ticker.stop()
    state.error.value = audio.error?.message || '曲を読めません'
  })
  // Fires when the metadata loads, and again if the length becomes known later.
  audio.addEventListener('durationchange', () => {
    state.duration.value = audio.duration
  })
  return ticker
}

/** Calls `callback` on every animation frame between start() and stop(). */
function everyFrame(callback: () => void): { start: () => void; stop: () => void } {
  let frame: number | undefined
  function tick(): void {
    callback()
    frame = requestAnimationFrame(tick)
  }
  function stop(): void {
    if (frame !== undefined) cancelAnimationFrame(frame)
    frame = undefined
  }
  return {
    start: () => {
      stop()
      tick()
    },
    stop,
  }
}
