import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * Device pixels per CSS pixel and the colour scheme, kept current so canvases can redraw
 * when the window moves to another screen or the system switches between light and dark.
 */
export function useDisplay() {
  const ratio = ref(1)
  const dark = ref(false)
  // Matches only at the current ratio, so it reports when the window moves to another screen.
  let ratioQuery: MediaQueryList | undefined
  let schemeQuery: MediaQueryList | undefined

  function updateRatio(): void {
    ratio.value = window.devicePixelRatio || 1
    ratioQuery?.removeEventListener('change', updateRatio)
    ratioQuery = window.matchMedia(`(resolution: ${ratio.value}dppx)`)
    ratioQuery.addEventListener('change', updateRatio)
  }

  function updateScheme(): void {
    dark.value = schemeQuery?.matches ?? false
  }

  onMounted(() => {
    updateRatio()
    schemeQuery = window.matchMedia('(prefers-color-scheme: dark)')
    schemeQuery.addEventListener('change', updateScheme)
    updateScheme()
  })
  onBeforeUnmount(() => {
    ratioQuery?.removeEventListener('change', updateRatio)
    schemeQuery?.removeEventListener('change', updateScheme)
  })

  return { ratio, dark }
}
