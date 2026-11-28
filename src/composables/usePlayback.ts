import { onScopeDispose, ref, watch, type Ref } from 'vue'

/** Plays the selected song in an <audio> element and tracks the play position every frame. */
export function usePlayback(file: Readonly<Ref<File | undefined>>) {
  const audio = new Audio()
  const currentTime = ref(0)
  const duration = ref(0)
  const playing = ref(false)
  const error = ref<string>()
  let url: string | undefined
  const syncTime = (): void => {
    currentTime.value = audio.currentTime
  }
  const ticker = everyFrame(syncTime)

  audio.addEventListener('play', () => {
    playing.value = true
    ticker.start()
  })
  // Also fires when the song ends.
  audio.addEventListener('pause', () => {
    playing.value = false
    ticker.stop()
    syncTime()
  })
  // The browser may land the seek elsewhere than asked; show where it really is.
  audio.addEventListener('seeked', syncTime)
  audio.addEventListener('loadedmetadata', () => {
    duration.value = audio.duration
  })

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

  function toggle(): void {
    if (!audio.paused) return audio.pause()
    error.value = undefined
    audio.play().catch((e: unknown) => {
      playing.value = !audio.paused
      error.value = e instanceof Error ? e.message : String(e)
    })
  }

  function seek(time: number): void {
    audio.currentTime = time
    currentTime.value = time
  }

  onScopeDispose(release)

  return { currentTime, duration, playing, error, toggle, pause: () => audio.pause(), seek }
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
