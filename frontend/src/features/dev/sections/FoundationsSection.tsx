import { useState } from 'react'

import { contrastRatio } from '../../../shared/design-system/contrast'
import { CONTRAST_PAIRS } from '../../../shared/design-system/contrast-pairs'
import {
  RESERVATION_STATUSES,
  ROOM_STATUSES,
  StatusBadge,
} from '../../../shared/design-system'
import { GallerySample, GallerySection } from '../GallerySection'
import styles from './FoundationsSection.module.css'

const SCALES = ['base', 'primary', 'secondary', 'success', 'danger', 'info'] as const
const STEPS = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900] as const
const SPACES = [1, 2, 3, 4, 5, 6, 8, 10, 12, 16] as const
const TEXT_SIZES = ['xs', 'sm', 'md', 'lg', 'xl', '2xl', '3xl'] as const

const HEX_COLOR = /^#[0-9a-f]{6}$/i

/** The color the browser resolved for a token; null where the stylesheet is not loaded (tests). */
function readColor(tokenName: string): string | null {
  const value = getComputedStyle(document.documentElement).getPropertyValue(tokenName).trim()
  return HEX_COLOR.test(value) ? value : null
}

function measureContrastPairs() {
  return CONTRAST_PAIRS.flatMap((pair) => {
    const foreground = readColor(pair.foreground)
    const background = readColor(pair.background)
    if (foreground === null || background === null) return []
    return [{ ...pair, foreground, background, ratio: contrastRatio(foreground, background) }]
  })
}

function ContrastGrid() {
  const [measuredPairs] = useState(measureContrastPairs)

  return (
    <div className={styles.contrastGrid}>
      {measuredPairs.map((pair) => (
        <div key={pair.description} className={styles.contrastRow}>
          <span
            className={styles.contrastSample}
            style={{ color: pair.foreground, background: pair.background }}
          >
            Aa
          </span>
          <span>{pair.description}</span>
          <span className={styles.ratio}>
            {pair.ratio.toFixed(2)}:1 (mín. {pair.minimum})
          </span>
        </div>
      ))}
    </div>
  )
}

export function FoundationsSection() {
  return (
    <>
      <GallerySection
        id="colores"
        title="Color"
        description="Base (azul acero) para neutros, Primary (azul) para acciones y foco, Secondary (ámbar) para resaltar y advertir, más éxito, peligro e información."
      >
        {SCALES.map((scale) => (
          <GallerySample key={scale} label={scale}>
            <div className={styles.scale}>
              {STEPS.map((step) => (
                <div key={step} className={styles.swatch} style={{ background: `var(--color-${scale}-${step})` }}>
                  <span className={step < 500 ? styles.darkText : styles.lightText}>{step}</span>
                </div>
              ))}
            </div>
          </GallerySample>
        ))}
      </GallerySection>

      <GallerySection id="estados" title="Colores de estado" description="Siempre con su texto: el color nunca es la única señal.">
        <GallerySample label="Habitaciones">
          {ROOM_STATUSES.map((status) => (
            <StatusBadge key={status} kind="room" status={status} />
          ))}
        </GallerySample>
        <GallerySample label="Reservaciones">
          {RESERVATION_STATUSES.map((status) => (
            <StatusBadge key={status} kind="reservation" status={status} />
          ))}
        </GallerySample>
      </GallerySection>

      <GallerySection id="tipografia" title="Tipografía, espaciado y radios">
        <GallerySample label="Escala de texto">
          <div className={styles.stack}>
            {TEXT_SIZES.map((size) => (
              <p key={size} style={{ fontSize: `var(--text-${size})` }}>
                text-{size} · Reservación confirmada para 3 noches
              </p>
            ))}
          </div>
        </GallerySample>
        <GallerySample label="Espaciado (base 4 px)">
          <div className={styles.stack}>
            {SPACES.map((space) => (
              <div key={space} className={styles.spaceRow}>
                <code>space-{space}</code>
                <span className={styles.spaceBar} style={{ width: `var(--space-${space})` }} />
              </div>
            ))}
          </div>
        </GallerySample>
        <GallerySample label="Radios y sombras">
          {(['sm', 'md', 'lg'] as const).map((radius) => (
            <div key={radius} className={styles.tile} style={{ borderRadius: `var(--radius-${radius})`, boxShadow: `var(--shadow-${radius})` }}>
              {radius}
            </div>
          ))}
        </GallerySample>
      </GallerySection>

      <GallerySection id="contraste" title="Contraste (WCAG AA)" description="Los pares documentados que verifica contrast.test.ts.">
        <ContrastGrid />
      </GallerySection>
    </>
  )
}
