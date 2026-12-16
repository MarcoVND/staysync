import { Inbox } from 'lucide-react'
import { useState } from 'react'

import {
  Button,
  EmptyState,
  Modal,
  PageState,
  SidePanel,
  Skeleton,
  useToast,
  type ToastTone,
} from '../../../shared/design-system'
import { GallerySample, GallerySection } from '../GallerySection'

const TOASTS: { tone: ToastTone; title: string; description: string }[] = [
  { tone: 'success', title: 'Reservación guardada', description: 'Folio 1024 para Ana López.' },
  { tone: 'info', title: 'Habitación 204 liberada', description: 'Ya está lista para recibir huéspedes.' },
  { tone: 'warning', title: 'Anticipo pendiente', description: 'La reservación vence hoy a las 18:00.' },
  { tone: 'danger', title: 'No se pudo guardar', description: 'Revisa tu conexión e intenta de nuevo.' },
]

export function FeedbackSection() {
  const { notify } = useToast()
  const [modalOpen, setModalOpen] = useState(false)
  const [panelOpen, setPanelOpen] = useState(false)

  return (
    <>
      <GallerySection id="superposiciones" title="Modal, panel lateral y avisos">
        <GallerySample label="Abrir">
          <Button
            variant="secondary"
            onClick={() => {
              setModalOpen(true)
            }}
          >
            Abrir modal
          </Button>
          <Button
            variant="secondary"
            onClick={() => {
              setPanelOpen(true)
            }}
          >
            Abrir panel lateral
          </Button>
        </GallerySample>
        <GallerySample label="Avisos">
          {TOASTS.map(({ tone, title, description }) => (
            <Button
              key={tone}
              variant="ghost"
              onClick={() => {
                notify({ tone, title, description })
              }}
            >
              Aviso: {tone}
            </Button>
          ))}
        </GallerySample>
        <Modal
          open={modalOpen}
          onOpenChange={setModalOpen}
          title="¿Cancelar la reservación?"
          description="Se liberarán las habitaciones y esta acción no se puede deshacer."
          footer={
            <>
              <Button
                variant="ghost"
                onClick={() => {
                  setModalOpen(false)
                }}
              >
                Volver
              </Button>
              <Button variant="danger">Sí, cancelar</Button>
            </>
          }
        >
          <p>Huésped: Ana López · 3 noches</p>
        </Modal>
        <SidePanel
          open={panelOpen}
          onOpenChange={setPanelOpen}
          title="Detalle de la reservación"
          description="Folio 1024"
          footer={<Button>Guardar cambios</Button>}
        >
          <p>Habitación 101 · Llegada 10 mar 2026</p>
        </SidePanel>
      </GallerySection>

      <GallerySection id="estados-de-pantalla" title="Estados de pantalla (PageState)" description="Toda pantalla pasa por PageState: cargando, vacío y error con reintento.">
        <GallerySample label="Cargando">
          <div style={{ width: '100%' }}>
            <PageState isLoading>{null}</PageState>
          </div>
        </GallerySample>
        <GallerySample label="Vacío">
          <div style={{ width: '100%' }}>
            <PageState isEmpty empty={{ icon: Inbox, title: 'Sin reservaciones', description: 'No hay reservaciones para estas fechas.', action: <Button>Nueva reservación</Button> }}>
              {null}
            </PageState>
          </div>
        </GallerySample>
        <GallerySample label="Error con reintento">
          <div style={{ width: '100%' }}>
            <PageState isError errorMessage="No se pudo conectar con la API." onRetry={() => undefined}>
              {null}
            </PageState>
          </div>
        </GallerySample>
        <GallerySample label="Esqueletos">
          <Skeleton width="12rem" height="1.25rem" />
          <Skeleton width="3rem" height="3rem" shape="circle" />
          <Skeleton width="100%" height="5rem" />
        </GallerySample>
        <GallerySample label="Estado vacío suelto">
          <EmptyState title="Nada por aquí" description="Cuando haya información, aparecerá en este lugar." />
        </GallerySample>
      </GallerySection>
    </>
  )
}
