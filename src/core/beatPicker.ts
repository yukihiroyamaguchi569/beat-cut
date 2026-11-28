import { extendSelection, type Selection } from './selection'

/**
 * What the pointer and keys have done on the timeline cells. Every function returns a new
 * state; the component only feeds events in and reads `selection` and `toggle` out.
 */
export interface PickState {
  selection?: Selection
  /** Where a drag started, while the primary button is held. */
  dragAnchor?: number
  /** The drag moved off its first cell, so the click that ends it must not toggle. */
  dragged: boolean
}

export const IDLE: PickState = { dragged: false }

/** Primary button down on `beat` without Shift: a drag may start here. */
export function startDrag(state: PickState, beat: number): PickState {
  return { selection: state.selection, dragAnchor: beat, dragged: false }
}

/** The held pointer is over `beat`: once it leaves the first cell, select from there to here. */
export function dragTo(state: PickState, beat: number): PickState {
  const anchor = state.dragAnchor
  if (anchor === undefined) return state
  const dragged = state.dragged || beat !== anchor
  return { ...state, dragged, selection: dragged ? { anchor, focus: beat } : state.selection }
}

export function endDrag(state: PickState): PickState {
  return { ...state, dragAnchor: undefined }
}

export interface Press {
  beat: number
  shift: boolean
  /** The click came from Enter or Space, which never ends a drag. */
  keyboard: boolean
}

/**
 * A click on a cell. Shift picks or stretches the selection; a click that did not end a drag
 * toggles the switch (`toggle`) and drops the selection; the click ending a drag does nothing.
 */
export function press(state: PickState, input: Press): { state: PickState; toggle: boolean } {
  if (input.shift) {
    return {
      state: { selection: extendSelection(state.selection, input.beat), dragged: false },
      toggle: false,
    }
  }
  if (!state.dragged || input.keyboard) return { state: { dragged: false }, toggle: true }
  return { state: { ...state, dragged: false }, toggle: false }
}

/**
 * Esc, or beats that now mean other beats: drop the selection and any drag in progress.
 * The click that ends a cancelled drag still must not toggle.
 */
export function cancel(state: PickState): PickState {
  return { dragged: state.dragged || state.dragAnchor !== undefined }
}
