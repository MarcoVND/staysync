import { useQuery } from '@tanstack/react-query'
import { CircleDollarSign, PackageMinus, Pencil, Plus, Power } from 'lucide-react'
import { useState } from 'react'

import {
  Button,
  FormField,
  IconButton,
  PageHeader,
  PageState,
  Select,
  StatusBadge,
  Table,
  type SelectOption,
  type TableColumn,
} from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { DeactivateExtraChargeDialog } from './DeactivateExtraChargeDialog'
import { ExtraChargePanel } from './ExtraChargePanel'
import {
  extraChargesQueryKeys,
  fetchExtraCharges,
  type ExtraCharge,
} from './extra-charges-api'
import { useReactivateExtraCharge } from './use-reactivate-extra-charge'
import styles from './ExtraChargesPage.module.css'

type StatusFilter = '' | 'active' | 'inactive'

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos' },
  { value: 'active', label: 'Activos' },
  { value: 'inactive', label: 'Inactivos' },
]

export const SYSTEM_CHARGE_LABEL = 'Del sistema'

/** `/config/cargos-extra`: the catalog of extra charges with their suggested amount. */
export function Component() {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('')
  const [isPanelOpen, setIsPanelOpen] = useState(false)
  // Kept after the panel closes, so its title does not flip to «Nuevo cargo» while it slides out.
  const [chargeInPanel, setChargeInPanel] = useState<ExtraCharge | null>(null)
  const [chargeToDeactivate, setChargeToDeactivate] = useState<ExtraCharge | null>(null)
  const reactivation = useReactivateExtraCharge()

  const charges = useQuery({
    queryKey: extraChargesQueryKeys.catalog,
    queryFn: fetchExtraCharges,
  })

  const isReactivating = (charge: ExtraCharge) =>
    reactivation.isPending && reactivation.variables === charge.id
  const visibleCharges = (charges.data ?? []).filter((charge) =>
    statusFilter === '' ? true : charge.is_active === (statusFilter === 'active'),
  )

  function openPanel(charge: ExtraCharge | null) {
    setChargeInPanel(charge)
    setIsPanelOpen(true)
  }

  const columns: TableColumn<ExtraCharge>[] = [
    {
      id: 'name',
      header: 'Nombre',
      cell: (charge) => (
        <span className={styles.nameCell}>
          <span className={styles.name}>{charge.name}</span>
          {charge.is_system && <span className={styles.systemTag}>{SYSTEM_CHARGE_LABEL}</span>}
        </span>
      ),
    },
    {
      id: 'amount',
      header: 'Monto sugerido',
      align: 'end',
      cell: (charge) => formatMxn(charge.suggested_amount),
    },
    {
      id: 'status',
      header: 'Estado',
      cell: (charge) => (
        <StatusBadge kind="extra_charge" status={charge.is_active ? 'active' : 'inactive'} />
      ),
    },
    {
      // Icon buttons keep the column narrow enough for 1280 px; each carries its full accessible name.
      id: 'actions',
      header: 'Acciones',
      cell: (charge) => (
        <div className={styles.actions}>
          <IconButton
            icon={Pencil}
            label={`Editar ${charge.name}`}
            title="Editar"
            onClick={() => {
              openPanel(charge)
            }}
          />
          {charge.is_active ? (
            <IconButton
              icon={PackageMinus}
              label={`Desactivar ${charge.name}`}
              title="Desactivar"
              onClick={() => {
                setChargeToDeactivate(charge)
              }}
            />
          ) : (
            <IconButton
              requiresConnection
              icon={Power}
              label={`Reactivar ${charge.name}`}
              title="Reactivar"
              disabled={isReactivating(charge)}
              aria-busy={isReactivating(charge)}
              onClick={() => {
                reactivation.mutate(charge.id)
              }}
            />
          )}
        </div>
      ),
    },
  ]

  return (
    <>
      <ConfigBreadcrumb current="Cargos extra" />
      <PageHeader
        title="Cargos extra"
        description="Catálogo de cargos con un monto sugerido, que se puede ajustar al aplicarlos a una reservación."
        actions={
          <Button
            icon={Plus}
            onClick={() => {
              openPanel(null)
            }}
          >
            Nuevo cargo
          </Button>
        }
      />
      <div className={styles.filters}>
        <div className={styles.filter}>
          <FormField label="Estado">
            <Select
              options={STATUS_FILTER_OPTIONS}
              value={statusFilter}
              onChange={(event) => {
                setStatusFilter(event.target.value as StatusFilter)
              }}
            />
          </FormField>
        </div>
      </div>
      <PageState
        isLoading={charges.isPending}
        isError={charges.isError}
        onRetry={() => {
          void charges.refetch()
        }}
        isEmpty={visibleCharges.length === 0}
        empty={
          statusFilter !== ''
            ? {
                icon: CircleDollarSign,
                title: 'Ningún cargo coincide con el filtro',
                description: 'Cambia el estado para ver los demás.',
              }
            : {
                icon: CircleDollarSign,
                title: 'Aún no hay cargos extra',
                description: 'Crea el primero para poder aplicarlo a las reservaciones.',
                action: (
                  <Button
                    icon={Plus}
                    onClick={() => {
                      openPanel(null)
                    }}
                  >
                    Nuevo cargo
                  </Button>
                ),
              }
        }
      >
        <Table
          caption="Cargos extra del hotel"
          columns={columns}
          rows={visibleCharges}
          getRowId={(charge) => charge.id}
          rowClassName={(charge) => (charge.is_active ? undefined : styles.inactiveRow)}
        />
      </PageState>
      <ExtraChargePanel open={isPanelOpen} onOpenChange={setIsPanelOpen} extraCharge={chargeInPanel} />
      <DeactivateExtraChargeDialog
        extraCharge={chargeToDeactivate}
        onClose={() => {
          setChargeToDeactivate(null)
        }}
      />
    </>
  )
}
