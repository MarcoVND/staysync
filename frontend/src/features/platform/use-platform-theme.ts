import { useLayoutEffect } from 'react'

/** Paints the page with the accent of the panel (`platform-theme.css`) while it is on screen. */
export function usePlatformTheme() {
  useLayoutEffect(() => {
    const root = document.documentElement
    const previousTitle = document.title
    root.dataset.app = 'platform'
    document.title = 'StaySync Admin'
    return () => {
      delete root.dataset.app
      document.title = previousTitle
    }
  }, [])
}
