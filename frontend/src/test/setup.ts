import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

import { mockMatchMedia } from './match-media'

// jsdom lacks the browser APIs Radix UI measures with.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

// ...and the pointer capture API used by swipe gestures.
Element.prototype.hasPointerCapture ??= () => false
Element.prototype.setPointerCapture ??= () => undefined
Element.prototype.releasePointerCapture ??= () => undefined

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', ResizeObserverStub)
  mockMatchMedia(false) // mobile unless a test says otherwise
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
