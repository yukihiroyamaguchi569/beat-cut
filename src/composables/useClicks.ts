import { computed, onScopeDispose, watch, type Ref } from 'vue'
import {
  bookingDelay,
  clickBeats,
  dueClicks,
  outputDelay,
  songInStep,
  songToContextTime,
  type BookingDelay,
  type ClickMode,
  type ClockReading,
} from '../core/clicks'

/** How far ahead clicks are scheduled (seconds). */
const LOOKAHEAD = 0.1
/** How often the scheduler looks ahead (ms); well under LOOKAHEAD so no beat falls between. */
const TICK_MS = 25
/** How far the song may drift from the wall clock between ticks and still count as running. */
const IN_STEP = 0.005
/** How far the output delay may move from the one booked clicks were timed with (seconds). */
const DELAY_TOLERANCE = 0.005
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
  const output = clickOutput()
  let timer: ReturnType<typeof setInterval> | undefined
  let scheduledUntil: number | undefined
  let lastReading: ClockReading | undefined

  /** Forget the clock and silence every booked click. */
  function dropBooked(): void {
    output.drop()
    scheduledUntil = undefined
    lastReading = undefined
  }

  function stop(): void {
    if (timer !== undefined) clearInterval(timer)
    timer = undefined
    dropBooked()
  }

  function start(): void {
    output.unlock()
    tick()
    timer = setInterval(tick, TICK_MS)
  }

  function tick(): void {
    // A suspended context's clock stands still, so booking against it would land too early,
    // and clicks booked before it stopped would sound off the beat once it runs again.
    const context = output.running()
    if (!context) return dropBooked()
    const songNow = clock.position()
    // The song position stands still, jumps and stalls right after play or a seek, and stops
    // while the song waits for data. Booking against it then lands off the beat, so book only
    // while it runs with the wall clock, and drop what is booked once it does not.
    const reading = { song: songNow, wall: performance.now() / 1000 }
    const inStep = lastReading !== undefined && songInStep(lastReading, reading, IN_STEP)
    if (!inStep) dropBooked()
    lastReading = reading
    if (!inStep) return
    // Clicks already booked went out with the delay of their run; once it moves, they would sound
    // off the beat, and booking on with the new one could book a beat twice. The output drops
    // them, so book again from scratch, right away, as the song clock itself is still in step.
    const { delay, moved } = output.delay(context)
    if (moved) scheduledUntil = undefined
    // A click is heard `delay` after its booked time, so the earliest beat it can still meet is
    // the one heard `delay` from now; look ahead from there, however large the delay is.
    const due = dueClicks(clicked.value, scheduledUntil, songNow + delay, LOOKAHEAD)
    scheduledUntil = due.until
    for (const beat of due.beats) {
      output.book(songToContextTime(beat, songNow, context.currentTime, delay))
    }
  }

  // Synchronous, so a pause, seek or mode change drops booked clicks before anything else runs.
  watch(
    [clicked, clock.playing, clock.seeks],
    () => {
      stop()
      if (clock.playing.value && clicked.value.length > 0) start()
    },
    { flush: 'sync' },
  )

  onScopeDispose(() => {
    stop()
    output.close()
  })

  return {
    unlock: () => {
      if (clicked.value.length > 0) output.unlock()
    },
  }
}

/** The AudioContext, made on first use, and the node every booked click goes through. */
function clickOutput() {
  let context: AudioContext | undefined
  // Disconnecting this node silences every click booked through it.
  let bus: GainNode | undefined
  // Output delay the clicks booked through `bus` were timed with.
  let bookedDelay: number | undefined

  function drop(): void {
    bus?.disconnect()
    bus = undefined
    bookedDelay = undefined
  }

  return {
    /**
     * Create or resume the context. Call it from a user action such as pressing play:
     * browsers keep a context made or resumed outside one silent.
     */
    unlock(): void {
      context ??= new AudioContext()
      void context.resume()
    },
    /** The context while its clock runs. */
    running: (): AudioContext | undefined => (context?.state === 'running' ? context : undefined),
    /**
     * Output delay to time new clicks with. Once the context's delay moved off the one booked
     * clicks were timed with, those are dropped first.
     */
    delay(running: AudioContext): BookingDelay {
      const next = bookingDelay(bookedDelay, outputDelay(running), DELAY_TOLERANCE)
      if (next.moved) drop()
      bookedDelay = next.delay
      return next
    },
    /** Book one click at `when` on the context clock. */
    book(when: number): void {
      if (!context) return
      bus ??= connectedBus(context)
      playClick(bus, when)
    },
    drop,
    close(): void {
      drop()
      void context?.close()
    },
  }
}

/** A gain node wired to the speakers, for clicks to go through. */
function connectedBus(context: AudioContext): GainNode {
  const bus = new GainNode(context)
  bus.connect(context.destination)
  return bus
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
