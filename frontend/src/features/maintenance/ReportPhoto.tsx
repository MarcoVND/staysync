import { useState } from 'react'

import { BlobImage, Button, Modal, Skeleton } from '../../shared/design-system'
import { useReportPhoto } from './use-maintenance'
import styles from './Maintenance.module.css'

/** The photo of a report, downloaded with the session; touching it shows it bigger. */
export function ReportPhoto({ reportId, roomCode }: { reportId: number; roomCode: string }) {
  const photo = useReportPhoto(reportId)
  const [enlarged, setEnlarged] = useState(false)
  const alt = `Foto de la falla en la habitación ${roomCode}`

  if (photo.isPending) {
    return (
      <div role="status" aria-label="Cargando la foto">
        <Skeleton height="12rem" />
      </div>
    )
  }
  if (photo.isError) {
    return (
      <div className={styles.photoFailure}>
        <p className={styles.muted}>No pudimos cargar la foto.</p>
        <Button variant="secondary" onClick={() => void photo.refetch()}>
          Reintentar
        </Button>
      </div>
    )
  }
  return (
    <>
      <button
        type="button"
        className={styles.photoButton}
        aria-label="Ampliar la foto"
        onClick={() => {
          setEnlarged(true)
        }}
      >
        <BlobImage blob={photo.data} alt={alt} className={styles.preview} />
      </button>
      <Modal
        open={enlarged}
        onOpenChange={setEnlarged}
        title={`Habitación ${roomCode}`}
        size="lg"
      >
        <BlobImage blob={photo.data} alt={alt} className={styles.enlarged} />
      </Modal>
    </>
  )
}
