/** WCAG 2.x contrast helpers. They read colors straight from tokens.css so the docs cannot drift. */

export type TokenMap = Record<string, string>

const CUSTOM_PROPERTY = /(--[\w-]+)\s*:\s*([^;]+);/g
const VAR_REFERENCE = /^var\((--[\w-]+)\)$/
const HEX_COLOR = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i

export function parseTokens(css: string): TokenMap {
  const withoutComments = css.replace(/\/\*[\s\S]*?\*\//g, '')
  const tokens: TokenMap = {}
  for (const match of withoutComments.matchAll(CUSTOM_PROPERTY)) {
    const [, name, value] = match
    if (name !== undefined && value !== undefined) tokens[name] = value.trim()
  }
  return tokens
}

/** Follows `var(--other)` aliases until a hex color is found. */
export function resolveColor(tokens: TokenMap, name: string): string {
  let value = tokens[name]
  for (let hops = 0; hops < 10 && value !== undefined; hops += 1) {
    if (HEX_COLOR.test(value)) return normalizeHex(value)
    const reference = VAR_REFERENCE.exec(value)
    if (reference?.[1] === undefined) break
    value = tokens[reference[1]]
  }
  throw new Error(`The token ${name} does not resolve to a hex color.`)
}

function normalizeHex(hex: string): string {
  const digits = hex.slice(1)
  const full =
    digits.length === 3 ? [...digits].map((digit) => `${digit}${digit}`).join('') : digits
  return `#${full.toLowerCase()}`
}

function channelLuminance(channel: number): number {
  const scaled = channel / 255
  return scaled <= 0.03928 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4
}

export function relativeLuminance(hex: string): number {
  const digits = normalizeHex(hex).slice(1)
  const [red, green, blue] = [0, 2, 4].map((start) =>
    channelLuminance(Number.parseInt(digits.slice(start, start + 2), 16)),
  ) as [number, number, number]
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue
}

export function contrastRatio(firstHex: string, secondHex: string): number {
  const first = relativeLuminance(firstHex)
  const second = relativeLuminance(secondHex)
  const [lighter, darker] = first >= second ? [first, second] : [second, first]
  return (lighter + 0.05) / (darker + 0.05)
}
