import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

import { contrastRatio, parseTokens, resolveColor } from './contrast'
import { CONTRAST_PAIRS } from './contrast-pairs'

const tokens = parseTokens(readFileSync(resolve(process.cwd(), 'src/shared/design-system/tokens.css'), 'utf8'))

// The panel of the StaySync team changes the accent (`data-app="platform"`): same rules.
const platformTokens = {
  ...tokens,
  ...parseTokens(
    readFileSync(resolve(process.cwd(), 'src/shared/design-system/platform-theme.css'), 'utf8'),
  ),
}

describe('contrastRatio', () => {
  it('matches the WCAG reference values', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21, 1)
    expect(contrastRatio('#ffffff', '#ffffff')).toBeCloseTo(1, 5)
    expect(contrastRatio('#777', '#fff')).toBeCloseTo(4.48, 1)
  })
})

describe('design tokens', () => {
  it.each(CONTRAST_PAIRS)('$description reaches WCAG AA ($minimum:1)', (pair) => {
    const ratio = contrastRatio(
      resolveColor(tokens, pair.foreground),
      resolveColor(tokens, pair.background),
    )
    expect(ratio).toBeGreaterThanOrEqual(pair.minimum)
  })

  it.each(CONTRAST_PAIRS)('$description reaches WCAG AA in the admin panel', (pair) => {
    const ratio = contrastRatio(
      resolveColor(platformTokens, pair.foreground),
      resolveColor(platformTokens, pair.background),
    )
    expect(ratio).toBeGreaterThanOrEqual(pair.minimum)
  })

  it('gives the admin panel another accent', () => {
    expect(resolveColor(platformTokens, '--action-primary-bg')).not.toBe(
      resolveColor(tokens, '--action-primary-bg'),
    )
  })

  it('defines every color scale from 50 to 900', () => {
    const scales = ['base', 'primary', 'secondary', 'success', 'danger', 'info']
    const steps = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900]
    for (const scale of scales) {
      for (const step of steps) {
        expect(tokens[`--color-${scale}-${step}`], `--color-${scale}-${step}`).toBeDefined()
      }
    }
  })
})
