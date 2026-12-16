import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Skeleton } from './Skeleton'

describe('Skeleton', () => {
  it('is hidden from assistive technology and takes the requested size', () => {
    const { container } = render(<Skeleton width={120} height="2rem" />)

    const skeleton = container.firstElementChild
    expect(skeleton).toHaveAttribute('aria-hidden', 'true')
    expect(skeleton).toHaveStyle({ width: '120px', height: '2rem' })
  })
})
