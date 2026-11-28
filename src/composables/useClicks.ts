import { computed, onScopeDispose, watch, type Ref } from 'vue'
import {
  clickBeats,
  dueClicks,
  songInStep,
  songToContextTime,
  type ClickMode,
  type ClockReading,
} from '../core/clicks'

/** How far ahead clicks are scheduled (seconds). */
const LOOKAHEAD = 0.1
/** How often the scheduler looks ahead (ms); well under LOOKAHEAD so no beat falls between. */
const TICK_MS = 25
/** How far the song may drift from the wall clock between ticks and still count as running. */
const IN_STEP = 0.005
const CLICK_FREQUENCY = 1000
const CLICK_LENGTH = 0.03
const CLICK_GAIN = 0.4

export interface SongClock {
  playing: Readonly<Ref<boolean>>
  /** Changes whenever the play position jumps. */
  seeks: Readonly<Ref<number>>
  /** Play position of the song now (seconds). */
  position: () => number
}

/**
 * Plays a short click on the beats while the song plays. Clicks are booked a little ahead on the
 * AudioContext clock; pausing, seeking, new beats or another mode drop every booked click.
 */
export function useClicks(
  mode: Readonly<Ref<ClickMode>>,
  beats: Readonly<Ref<readonly number[]>>,
  clock: SongClock,
): { unlock: () => void } {
  const clicked = computed(() => clickBeats(beats.value, mode.value))
  let context: AudioContext | undefined
  // Booked clicks go through this node; disconnecting it silences them all.
  let bus: GainNode | undefined
  let timer: ReturnType<typeof setInterval> | undefined
  let scheduledUntil: number | undefined
  let lastReading: ClockReading | undefined
  /** Whether the song has run steadily since this run (play or seek) began. */
  let steady = false

  function stop(): void {
    if (timer !== undefined) clearInterval(timer)
    timer = undefined
    scheduledUntil = undefined
    lastReading = undefined
    steady = false
    bus?.disconnect()
    bus = undefined
  }

  /**
   * Create or resume the context. Call it from a user action such as pressing play:
   * browsers keep a context made or resumed outside one silent.
   */
  function unlock(): AudioContext {
    context ??= new AudioContext()
    void context.resume()
    return context
  }

  function start(): void {
    const running = unlock()
    bus = new GainNode(running)
    bus.connect(running.destination)
    tick()
    timer = setInterval(tick, TICK_MS)
  }

  function tick(): void {
    // A suspended context's clock stands still, so booking against it would land too early.
    if (!context || !bus || context.state !== 'running') return
    const songNow = clock.position()
    if (!steady) {
      // Right after play or a seek the song position stands still, jumps and stalls; booking
      // against it then lands off the beat, so wait until it runs with the wall clock.
      const reading = { song: songNow, wall: performance.now() / 1000 }
      steady = lastReading !== undefined && songInStep(lastReading, reading, IN_STEP)
      lastReading = reading
      if (!steady) return
    }
    const due = dueClicks(clicked.value, scheduledUntil, songNow, LOOKAHEAD)
    scheduledUntil = due.until
    for (const beat of due.beats) {
      playClick(bus, songToContextTime(beat, songNow, context.currentTime))
    }
  }

  watch([clicked, clock.playing, clock.seeks], () => {
    stop()
    if (clock.playing.value && clicked.value.length > 0) start()
  })

  onScopeDispose(() => {
    stop()
    void context?.close()
  })

  return { unlock: () => void unlock() }
}

/** Book one click at `when` on the context clock: a short sine that fades out. */
function playClick(bus: GainNode, when: number): void {
  const context = bus.context
  const oscillator = new OscillatorNode(context, { frequency: CLICK_FREQUENCY })
  const envelope = new GainNode(context, { gain: 0 })
  envelope.gain.setValueAtTime(CLICK_GAIN, when)
  envelope.gain.exponentialRampToValueAtTime(0.001, when + CLICK_LENGTH)
  oscillator.connect(envelope).connect(bus)
  oscillator.start(when)
  oscillator.stop(when + CLICK_LENGTH)
}
