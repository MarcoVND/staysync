import { Camera, ImageOff, Trash2 } from 'lucide-react'
import { useId, useRef, useState } from 'react'

import { BlobImage, Button } from '../../shared/design-system'
import styles from './Maintenance.module.css'

const ACCEPTED_TYPES = 'image/jpeg,image/png,image/heic,image/heif'
const MAX_PHOTO_BYTES = 10 * 1024 * 1024
const TOO_HEAVY_MESSAGE = 'La foto pesa más de 10 MB'

export interface PhotoFieldProps {
  photo: File | null
  onChange: (photo: File | null) => void
  /** The message of the API about the photo (422). */
  error?: string
  disabled?: boolean
}

/** The optional photo of a failure: the camera of the phone (or a file on a computer), its preview and «Quitar foto». */
export function PhotoField({ photo, onChange, error, disabled = false }: PhotoFieldProps) {
  const input = useRef<HTMLInputElement>(null)
  const errorId = useId()
  const [tooHeavy, setTooHeavy] = useState(false)
  const message = tooHeavy ? TOO_HEAVY_MESSAGE : error

  function choose(file: File | undefined) {
    if (!file) return
    const heavy = file.size > MAX_PHOTO_BYTES
    setTooHeavy(heavy)
    onChange(heavy ? null : file)
  }

  return (
    <div className={styles.photoField} role="group" aria-label="Foto de la falla">
      <p className={styles.photoLabel}>Foto (opcional)</p>
      <input
        ref={input}
        type="file"
        accept={ACCEPTED_TYPES}
        capture="environment"
        hidden
        data-testid="photo-input"
        onChange={(event) => {
          choose(event.target.files?.[0])
          // The same photo can be chosen again after removing it.
          event.target.value = ''
        }}
      />
      {photo && <PhotoPreview key={`${photo.name}-${String(photo.lastModified)}`} photo={photo} />}
      <div className={styles.photoActions}>
        <Button
          variant="secondary"
          size="lg"
          disabled={disabled}
          aria-describedby={message ? errorId : undefined}
          onClick={() => {
            input.current?.click()
          }}
        >
          <Camera size={18} aria-hidden="true" /> {photo ? 'Cambiar foto' : 'Tomar foto'}
        </Button>
        {photo && (
          <Button
            variant="ghost"
            size="lg"
            disabled={disabled}
            onClick={() => {
              onChange(null)
            }}
          >
            <Trash2 size={18} aria-hidden="true" /> Quitar foto
          </Button>
        )}
      </div>
      {message && (
        <p id={errorId} role="alert" className={styles.photoError}>
          {message}
        </p>
      )}
    </div>
  )
}

/** A browser that cannot show the format (HEIC outside Safari) says so: the photo is still sent. */
function PhotoPreview({ photo }: { photo: File }) {
  const [unreadable, setUnreadable] = useState(false)
  if (unreadable) {
    return (
      <p className={styles.noPreview}>
        <ImageOff size={18} aria-hidden="true" /> {photo.name}: tu navegador no puede mostrarla, pero
        se enviará.
      </p>
    )
  }
  return (
    <BlobImage
      blob={photo}
      alt="Vista previa de la foto"
      className={styles.preview}
      onError={() => {
        setUnreadable(true)
      }}
    />
  )
}
