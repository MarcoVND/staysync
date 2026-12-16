import { menuItemsForRole, HOUSEKEEPING_MENU, STAFF_MENU } from '../../../app/layouts/menu-config'
import { HousekeepingShell } from '../../../app/layouts/housekeeping/HousekeepingShell'
import { CashShiftIndicator } from '../../../app/layouts/parts/CashShiftIndicator'
import { LocationSelector } from '../../../app/layouts/parts/LocationSelector'
import { NotificationBell } from '../../../app/layouts/parts/NotificationBell'
import { UserMenu } from '../../../app/layouts/parts/UserMenu'
import { StaffShell } from '../../../app/layouts/staff/StaffShell'
import { GallerySample, GallerySection } from '../GallerySection'
import styles from './LayoutSection.module.css'

const TIME_ZONE = 'America/Mexico_City'
const LOCATIONS = [
  { id: 1, name: 'Torre Norte' },
  { id: 2, name: 'Torre Sur' },
]

function StaffPreview({ navigation, role }: { navigation: 'sidebar' | 'bottom-bar'; role: 'manager' | 'receptionist' }) {
  return (
    <StaffShell
      navigation={navigation}
      menuItems={menuItemsForRole(STAFF_MENU, role)}
      hotelName="Hotel Real del Gorrión"
      locationSelector={<LocationSelector locations={LOCATIONS} selectedLocationId={1} onSelectLocation={() => undefined} />}
      cashShift={<CashShiftIndicator shift={{ openedAt: '2026-03-01T15:00:00Z', openingFloat: 1500 }} timeZone={TIME_ZONE} onOpenShift={() => undefined} />}
      notifications={<NotificationBell unreadCount={3} />}
      userMenu={<UserMenu fullName="Ana López" roleLabel={role === 'manager' ? 'Gerente' : 'Recepcionista'} onLogout={() => undefined} />}
    >
      <p>Contenido de ejemplo de la pantalla.</p>
      <p>El mismo diseño funciona sin desplazamiento horizontal.</p>
    </StaffShell>
  )
}

export function LayoutSection() {
  return (
    <>
      <GallerySection id="barra-superior" title="Piezas de la barra superior">
        <GallerySample label="Turno de caja (abierto y sin turno)">
          <CashShiftIndicator shift={{ openedAt: '2026-03-01T15:00:00Z', openingFloat: 1500 }} timeZone={TIME_ZONE} onOpenShift={() => undefined} />
          <CashShiftIndicator shift={null} timeZone={TIME_ZONE} onOpenShift={() => undefined} />
        </GallerySample>
        <GallerySample label="Campana (0, 3 y 120 sin leer)">
          <NotificationBell unreadCount={0} />
          <NotificationBell unreadCount={3} />
          <NotificationBell unreadCount={120} />
        </GallerySample>
        <GallerySample label="Selector de locación (con una sola locación no se muestra) y menú de usuario">
          <div className={styles.narrow}>
            <LocationSelector locations={LOCATIONS} selectedLocationId={2} onSelectLocation={() => undefined} />
          </div>
          <UserMenu fullName="Ana López" roleLabel="Gerente" onLogout={() => undefined} />
        </GallerySample>
      </GallerySection>

      <GallerySection id="layouts" title="Layouts" description="Vista previa en 360 px (celular) y 1280 px (escritorio). El menú del recepcionista no incluye Reportes ni Configuración.">
        <>
          <GallerySample label="Gerente o recepcionista · 360 px">
            <div className={styles.frame} style={{ width: 360 }}>
              <StaffPreview navigation="bottom-bar" role="receptionist" />
            </div>
          </GallerySample>
          <GallerySample label="Gerente · 1280 px">
            <div className={styles.frameScroller}>
              <div className={styles.frame} style={{ width: 1280 }}>
                <StaffPreview navigation="sidebar" role="manager" />
              </div>
            </div>
          </GallerySample>
          <GallerySample label="Limpieza · 360 px">
            <div className={styles.frame} style={{ width: 360 }}>
              <HousekeepingShell
                menuItems={menuItemsForRole(HOUSEKEEPING_MENU, 'housekeeping')}
                locationName="Torre Norte"
                userMenu={<UserMenu size="lg" fullName="Luis Pérez" roleLabel="Personal de limpieza" onLogout={() => undefined} />}
              >
                <p>Contenido de ejemplo.</p>
              </HousekeepingShell>
            </div>
          </GallerySample>
        </>
      </GallerySection>
    </>
  )
}
