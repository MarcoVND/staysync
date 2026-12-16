import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import {
  Button,
  Checkbox,
  DatePicker,
  DateRangePicker,
  FormField,
  IconButton,
  Select,
  Switch,
  TextField,
  type DateRange,
} from '../../../shared/design-system'
import { GallerySample, GallerySection } from '../GallerySection'
import styles from './ControlsSection.module.css'

const ROOM_TYPES = [
  { value: 'single', label: 'Sencilla' },
  { value: 'double', label: 'Doble' },
  { value: 'suite', label: 'Suite' },
]

export function ControlsSection() {
  const [arrival, setArrival] = useState<Date | undefined>(new Date(2026, 2, 10))
  const [stay, setStay] = useState<DateRange | undefined>()

  return (
    <>
      <GallerySection id="botones" title="Botones">
        <GallerySample label="Variantes">
          <Button>Primario</Button>
          <Button variant="secondary">Secundario</Button>
          <Button variant="ghost">Fantasma</Button>
          <Button variant="danger">Peligro</Button>
        </GallerySample>
        <GallerySample label="Tamaños (44 px y 48 px), con ícono">
          <Button icon={Plus}>Nueva reservación</Button>
          <Button size="lg" icon={Plus}>
            Tamaño limpieza
          </Button>
          <IconButton icon={Trash2} label="Eliminar" />
        </GallerySample>
        <GallerySample label="Estados">
          <Button loading>Guardando</Button>
          <Button disabled>Deshabilitado</Button>
          <Button fullWidth>Ancho completo</Button>
        </GallerySample>
      </GallerySection>

      <GallerySection id="campos" title="Campos de formulario">
        <div className={styles.grid}>
          <FormField label="Nombre del huésped" help="Como aparece en su identificación" required>
            <TextField placeholder="Ana López" />
          </FormField>
          <FormField label="Correo" error="Ingresa un correo válido">
            <TextField type="email" defaultValue="ana@" />
          </FormField>
          <FormField label="Tipo de habitación">
            <Select options={ROOM_TYPES} placeholder="Selecciona un tipo" />
          </FormField>
          <FormField label="Deshabilitado">
            <TextField disabled defaultValue="No editable" />
          </FormField>
          <FormField label="Fecha de llegada">
            <DatePicker value={arrival} onChange={setArrival} />
          </FormField>
          <FormField label="Estancia">
            <DateRangePicker value={stay} onChange={setStay} />
          </FormField>
        </div>
        <GallerySample label="Casillas e interruptores">
          <Checkbox label="Incluye desayuno" />
          <Checkbox label="Seleccionada" defaultChecked />
          <Switch label="Habitación activa" defaultChecked />
        </GallerySample>
      </GallerySection>
    </>
  )
}
