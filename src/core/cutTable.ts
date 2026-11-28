export interface Section {
  /** Time of the first switch in this section (seconds). */
  start: number
  /** Number of beats each image stays on screen after the first switch. */
  beatsPerImage: number
  /** Maximum number of images shown in this section. Omit to keep switching until the section ends. */
  count?: number
}

export interface CutTableInput {
  /** Beat times in seconds, strictly ascending. */
  beats: readonly number[]
  /** Sections, strictly ascending by start. */
  sections: readonly Section[]
  imageCount: number
  /** Song length in seconds. */
  duration: number
  fps?: number
}

export interface Cut {
  /** 0-based index of the image shown. */
  imageIndex: number
  /** Switch time in seconds (before rounding to frames). */
  startTime: number
  startFrame: number
  frameCount: number
}

export interface SwitchCutInput {
  /** Beat times in seconds, strictly ascending. */
  beats: readonly number[]
  /** Beat indices to switch on, strictly ascending. Switches past imageCount are ignored. */
  switches: readonly number[]
  imageCount: number
  /** Song length in seconds. */
  duration: number
  fps?: number
}

const DEFAULT_FPS = 30

export function buildCutTable(input: CutTableInput): Cut[] {
  const fps = input.fps ?? DEFAULT_FPS
  validateInput(input, fps)
  if (input.beats.length === 0 || input.imageCount === 0 || input.sections.length === 0) {
    return []
  }
  const switchTimes = collectSwitchTimes(input)
  return toCuts(switchTimes, Math.round(input.duration * fps), fps)
}

/** Cuts that switch on the chosen beats; the last image stays until the song ends. */
export function buildCutTableFromSwitches(input: SwitchCutInput): Cut[] {
  const fps = input.fps ?? DEFAULT_FPS
  validateCommon(input, fps)
  validateSwitches(input.switches, input.beats, input.duration)
  const switchTimes = input.switches
    .slice(0, input.imageCount)
    .map((beat) => input.beats[beat] ?? input.duration)
  return toCuts(switchTimes, Math.round(input.duration * fps), fps)
}

function collectSwitchTimes(input: CutTableInput): number[] {
  const times: number[] = []
  input.sections.forEach((section, i) => {
    const end = input.sections[i + 1]?.start ?? input.duration
    const remaining = input.imageCount - times.length
    times.push(...sectionSwitchTimes(input.beats, section, end, remaining))
  })
  return times
}

function sectionSwitchTimes(
  beats: readonly number[],
  section: Section,
  end: number,
  remainingImages: number,
): number[] {
  const limit = Math.min(section.count ?? Infinity, remainingImages)
  if (limit <= 0) return []
  const times = [section.start]
  const anchor = nearestBeatIndex(beats, section.start)
  for (let k = anchor + section.beatsPerImage; k < beats.length; k += section.beatsPerImage) {
    const t = beats[k]
    if (t === undefined || t >= end || times.length >= limit) break
    times.push(t)
  }
  return times
}

/** Index of the beat closest to `time`; ties go to the earlier beat. */
function nearestBeatIndex(beats: readonly number[], time: number): number {
  let best = 0
  let bestDistance = Infinity
  beats.forEach((beat, i) => {
    const distance = Math.abs(beat - time)
    if (distance < bestDistance) {
      best = i
      bestDistance = distance
    }
  })
  return best
}

function toCuts(switchTimes: readonly number[], endFrame: number, fps: number): Cut[] {
  const frames = switchTimes.map((t) => Math.round(t * fps))
  const cuts: Cut[] = []
  switchTimes.forEach((startTime, imageIndex) => {
    const startFrame = frames[imageIndex] ?? endFrame
    const frameCount = (frames[imageIndex + 1] ?? endFrame) - startFrame
    if (frameCount > 0) cuts.push({ imageIndex, startTime, startFrame, frameCount })
  })
  return cuts
}

function validateInput(input: CutTableInput, fps: number): void {
  validateCommon(input, fps)
  validateSections(input.sections, input.duration)
}

function validateCommon(
  input: Pick<CutTableInput, 'beats' | 'imageCount' | 'duration'>,
  fps: number,
): void {
  if (!Number.isFinite(fps) || fps <= 0) throw new Error(`fps must be a positive number: ${fps}`)
  if (!Number.isInteger(input.imageCount) || input.imageCount < 0) {
    throw new Error(`imageCount must be a non-negative integer: ${input.imageCount}`)
  }
  assertTime(input.duration, 'duration')
  // Every switch time is checked to be below duration, so this bounds every frame number.
  if (!Number.isSafeInteger(Math.round(input.duration * fps))) {
    throw new Error(`song length in frames is too large: duration=${input.duration}, fps=${fps}`)
  }
  validateBeats(input.beats)
}

function assertTime(value: number, name: string): void {
  if (!Number.isFinite(value) || value < 0) {
    throw new Error(`${name} must be a non-negative finite number: ${value}`)
  }
}

function validateBeats(beats: readonly number[]): void {
  beats.forEach((beat, i) => {
    assertTime(beat, `beats[${i}]`)
    const prev = beats[i - 1]
    if (prev !== undefined && beat <= prev) {
      throw new Error(`beats must be strictly ascending: beats[${i}]=${beat} after ${prev}`)
    }
  })
}

function validateSections(sections: readonly Section[], duration: number): void {
  sections.forEach((section, i) => {
    const name = `sections[${i}]`
    assertTime(section.start, `${name}.start`)
    if (section.start >= duration) {
      throw new Error(`${name}.start must be before the song ends (${duration}): ${section.start}`)
    }
    assertPositiveInteger(section.beatsPerImage, `${name}.beatsPerImage`)
    if (section.count !== undefined) assertPositiveInteger(section.count, `${name}.count`)
    const prev = sections[i - 1]
    if (prev !== undefined && section.start <= prev.start) {
      throw new Error(
        `sections must be strictly ascending by start: ${name}.start=${section.start}`,
      )
    }
  })
}

function validateSwitches(
  switches: readonly number[],
  beats: readonly number[],
  duration: number,
): void {
  switches.forEach((beat, i) => {
    const name = `switches[${i}]`
    const time = beats[beat]
    if (!Number.isInteger(beat) || time === undefined) {
      throw new Error(`${name} must be a beat index below ${beats.length}: ${beat}`)
    }
    if (time >= duration) {
      throw new Error(`${name} must be a beat before the song ends (${duration}): ${time}`)
    }
    const prev = switches[i - 1]
    if (prev !== undefined && beat <= prev) {
      throw new Error(`switches must be strictly ascending: ${name}=${beat} after ${prev}`)
    }
  })
}

function assertPositiveInteger(value: number, name: string): void {
  if (!Number.isInteger(value) || value <= 0) {
    throw new Error(`${name} must be a positive integer: ${value}`)
  }
}
