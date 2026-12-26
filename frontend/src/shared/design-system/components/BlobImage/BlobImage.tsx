import { useEffect, useRef, type ComponentProps } from 'react'

export interface BlobImageProps extends Omit<ComponentProps<'img'>, 'src' | 'ref' | 'alt'> {
  blob: Blob
  alt: string
}

/**
 * An image that is in memory: a private photo downloaded with the session, or one the user has just taken.
 * Its object URL lives as long as the image is on screen.
 */
export function BlobImage({ blob, alt, ...rest }: BlobImageProps) {
  const image = useRef<HTMLImageElement>(null)

  useEffect(() => {
    const url = URL.createObjectURL(blob)
    if (image.current) image.current.src = url
    return () => {
      URL.revokeObjectURL(url)
    }
  }, [blob])

  return <img ref={image} alt={alt} {...rest} />
}
