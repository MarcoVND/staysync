# StaySync · Frontend

SPA con Vite, React, TypeScript, React Router, TanStack Query, React Hook Form y Zod.

```bash
npm ci
npm run dev          # http://localhost:5173 (proxy de /api a http://localhost:8000)
npm test             # Vitest + React Testing Library
npm run lint         # ESLint
npm run typecheck    # tsc
npm run build
```

## Sistema de diseño

Vive en `src/shared/design-system/`. Estilos con variables CSS (tokens) y CSS Modules por componente; sin Tailwind ni CSS-in-JS. Los primitivos accesibles son de Radix UI, las fechas de `react-day-picker` (locale `es`) y los íconos de `lucide-react`.

```
src/shared/design-system/
  tokens.css            Tokens (colores, tipografía, espaciado, radios, sombras, capas, tamaños)
  base.css              Reset, tipografía base y anillo de foco global
  breakpoints.ts        Móvil <= 767 px, escritorio >= 1024 px
  status/status-map.ts  Fuente única de los colores de estado
  contrast*.ts          Pares texto/fondo documentados y su prueba de contraste (WCAG AA)
  components/           Un componente por carpeta: .tsx + .module.css + .test.tsx
  index.ts              Todo lo público se importa de aquí
src/shared/format/      Moneda MXN y fechas/horas es-MX en la zona horaria del hotel
```

### Tokens

- **Base** (azul acero, `--color-base-50…900`): neutros, superficies, bordes y texto.
- **Primary** (azul, `--color-primary-*`): acciones y foco. **Secondary** (ámbar/latón, `--color-secondary-*`): resaltar y advertir.
- **Semánticos**: `--color-success-*`, `--color-danger-*`, `--color-info-*`.
- Los componentes usan los tokens **semánticos** (`--surface-*`, `--text-*`, `--border-*`, `--action-*`, `--status-*`, `--feedback-*`), no las escalas directamente.
- Tipografía: Figtree (variable, autoalojada) con pila de respaldo; escala `--text-xs…3xl`, pesos y alturas de línea.
- Espaciado de 4 px (`--space-1…16`), radios (`--radius-sm` controles, `md` tarjetas, `lg` modales), sombras solo para lo que flota (`--shadow-sm/md/lg`), capas (`--z-*`).
- Tamaños táctiles: `--touch-target` (44 px) y `--touch-target-housekeeping` (48 px).
- Todo elemento interactivo muestra el mismo anillo de foco (`:focus-visible`, definido en `base.css`).
- Contraste: cada par texto/fondo que usan los componentes está en `contrast-pairs.ts` y `contrast.test.ts` exige >= 4.5:1 (>= 3:1 para bordes de campos y anillo de foco). Si agregas un par, agrégalo ahí.

### Usar los componentes

```tsx
import { Button, FormField, TextField, useToast } from '../shared/design-system'

<FormField label="Correo" error={errors.email?.message} required>
  <TextField type="email" {...register('email')} />
</FormField>
<Button type="submit" loading={isSubmitting}>Guardar</Button>
```

| Componente | Notas |
| --- | --- |
| `Button`, `IconButton` | `variant`: primary, secondary, ghost, danger; `size`: `md` (44 px) o `lg` (48 px, limpieza); `loading`, `icon`. `IconButton` exige `label`. |
| `FormField` | Etiqueta + ayuda + error enlazados por id al control hijo (`TextField`, `Select`, `Checkbox`, `DatePicker`…). Funciona con `register` de React Hook Form; con `Controller` para las fechas. |
| `TextField`, `Textarea`, `Select` (nativo), `Checkbox`, `Switch` | Aceptan `ref`/`register` directamente. |
| `DatePicker`, `DateRangePicker` | Valor controlado (`Date` / `{ from, to }`), calendario en español de México. |
| `Table` + `Pagination` | Columnas tipadas; `page`/`pageSize` controlados por quien la usa; `isLoading` (filas esqueleto) y ranura `emptyState`. |
| `Card`, `CardHeader`, `PageHeader` | Superficie con borde; `PageHeader` es el único `h1` de la pantalla. |
| `BlobImage` | Imagen que está en memoria: una foto privada bajada con `hotelClient.download` o una recién tomada. Libera su URL al salir de la pantalla. |
| `StatusBadge` | `<StatusBadge kind="room" status="dirty" />`; siempre con su texto. `kind`: `room`, `reservation`, `user`, `maintenance` (Abierto / En proceso / Cerrado), `location` (Activa / Inactiva) y `room_type` (Activo / Inactivo). |
| `Modal`, `SidePanel` | Radix Dialog: foco atrapado, Escape, devuelven el foco a quien los abrió. `Modal` acepta `size="lg"` (una foto). |
| `ToastProvider` + `useToast()` | `notify({ title, description, tone })`; región viva accesible (Radix Toast). El provider ya está en `App`. |
| `EmptyState`, `Skeleton`, `Spinner`, `VisuallyHidden` | Piezas de estados vacío y de carga. |
| `PageState` | Ver la regla siguiente. |

### Regla de `PageState`

**Toda pantalla que carga datos renderiza su contenido dentro de `PageState`**, para que cargando, vacío y error se vean y se comporten igual en todo el producto:

```tsx
<PageState isLoading={query.isPending} isError={query.isError} onRetry={() => void query.refetch()}
           isEmpty={query.data?.length === 0} empty={{ title: 'Sin reservaciones', description: '…', action: <Button>…</Button> }}>
  <ReservationsTable rows={query.data} />
</PageState>
```

Prioridad: cargando, luego error (con «Reintentar» si hay `onRetry`), luego vacío. Las pantallas aún sin construir son `PlaceholderPage`, que ya usa `PageState`.

### Colores de estado

Fijos por estado, definidos en `status/status-map.ts` (etiqueta + prefijo de token) y `tokens.css`; siempre se muestran con su etiqueta.

| Tipo | Estado (`valor`) | Etiqueta | Color |
| --- | --- | --- | --- |
| Habitación | `available` | Disponible | Verde |
| Habitación | `occupied` | Ocupada | Azul |
| Habitación | `dirty` | Sucia | Ámbar |
| Habitación | `cleaning` | En limpieza | Cian |
| Habitación | `out_of_service` | Fuera de servicio | Azul acero oscuro (texto blanco) |
| Reservación | `pending_deposit` | Pendiente de anticipo | Ámbar |
| Reservación | `confirmed` | Confirmada | Azul |
| Reservación | `in_house` | En estancia | Verde |
| Reservación | `completed` | Finalizada | Azul acero claro |
| Reservación | `cancelled` | Cancelada | Rojo claro |
| Reservación | `no_show` | No-show | Rojo oscuro (texto blanco) |

### Formato

`src/shared/format/`: `formatMxn(1250.5)` da `$1,250.50`; `formatDate`, `formatTime` (24 h), `formatDateTime` y `formatLongDate` reciben un instante y la zona horaria IANA del hotel (`hotel_timezone` de la sesión).

## Layouts

- `StaffLayout` (gerente y recepcionista): navegación lateral en escritorio (>= 1024 px) y barra inferior con «Más» en celular; barra superior con hotel, selector de locación (solo si hay más de una), turno de caja, campana y menú de usuario.
- `HousekeepingLayout` (limpieza): encabezado con su locación y barra inferior Mis tareas · Pendientes · Reportar falla · Notificaciones, con áreas táctiles de 48 px.
- `PrivateLayout` elige uno u otro según el rol de la sesión. Los menús salen de `src/app/layouts/menu-config.ts` (cada ítem se muestra solo si el rol puede abrir su ruta).
- `PlatformLayout` (panel de StaySync, `/admin`): reutiliza `StaffShell` con la marca «StaySync Admin», su menú (`app/platform-access.ts`) y acento violeta. El acento son los tokens de `platform-theme.css`, que `usePlatformTheme` activa con `data-app="platform"` en `<html>`; `contrast.test.ts` también los revisa.
- Los datos de módulos aún inexistentes (locaciones) entran por `ShellDataContext` (`shell-data.ts`), hoy con valores por defecto.

## Permisos (TEC-05)

- `shared/auth/permissions.ts` es la única matriz de roles (`can(role, module)`, `canAny`, `homePathFor`); su prueba la compara con `backend/tests/fixtures/role-access.json`, la misma que verifica la API.
- `app/route-access.ts` (`PATH_MODULES`) dice qué módulos necesita cada ruta privada; lo leen el menú y el router (`handle.access`). `RouteAccessGate` muestra «403 Sin permiso» dentro del layout si el rol no puede abrir la página (sin redirecciones); una página sin declaración se niega.
- Botones condicionales: `<Can module="reports">…</Can>` o `useCan()`.
- Pantallas de sistema en `features/system/`: 403, 404, «Sin conexión» y «Algo salió mal» (con «Reintentar» y «Volver al inicio»); `RouteErrorBoundary` las elige según el error de la ruta. La sesión expirada y el hotel suspendido se explican en `/login`.
- Usuarios (HU-03): `/config/usuarios` (solo gerente, módulo `users`; entrada «Usuarios» del menú junto a Configuración) vive en `features/users/`: tabla paginada con filtros de rol y estado, panel «Nuevo usuario» (la locación aparece y es obligatoria solo para Personal de limpieza) y «Reenviar invitación» con confirmación. Editar (HU-04): `/config/usuarios/:id` (`UserDetailPage`; cada nombre de la lista enlaza ahí) muestra el **mismo formulario** del alta (`UserForm` + `user-form-schema.ts`, con los valores guardados), avisa «Se cerrarán sus sesiones abiertas» mientras el rol elegido difiera del guardado, deshabilita el rol en la propia cuenta del gerente con su explicación, muestra el 409 de correo junto al campo y, al guardar, avisa con un toast y **se queda en la pantalla** con «Última modificación: {nombre}, {fecha y hora del hotel}» o «Sin modificaciones». Desactivar (HU-05): «Desactivar» (oculto en la propia cuenta) está en cada fila de la lista y en el detalle, y abre `DeactivateUserDialog` (se cierran sus sesiones, se conserva su historial); los inactivos se ven atenuados (`Table` acepta `rowClassName`), siempre con la insignia «Inactivo», y ofrecen «Reactivar» (`useReactivateUser`, sin confirmación). Ambas acciones muestran un toast y refrescan la lista y el detalle. `StatusBadge kind="user"` muestra Activo, Inactivo y «Pendiente de activar».
- Configuración (HU-06): `/configuracion` (solo gerente, módulo `configuration`) es el **centro de configuración** (`features/settings/`): una tarjeta por sección (Locaciones, Tipos de habitación, Habitaciones, Temporadas, Políticas, Cargos extra, Usuarios) tomadas de `settings-sections.ts`; las que aún no existen (`path: null`) son tarjetas deshabilitadas con «Próximamente» (no son enlaces) y cada historia solo les asigna su ruta. **«Usuarios» se queda también en el menú** (como antes) y además tiene su tarjeta: así sigue a un clic y el centro queda completo. Las pantallas de configuración abren con `ConfigBreadcrumb` («Configuración › Locaciones»), el enlace de regreso al centro.
- Locaciones (HU-06): `/config/locaciones` (`features/locations/`, módulo `configuration`; la API se lee con el módulo `locations`, abierto a los tres roles). Tabla sin paginar (pocas filas) con filtro de estado, nombre, dirección, habitaciones activas y `StatusBadge kind="location"` (Activa / Inactiva); acciones con botones de ícono (`Editar {nombre}`, `Desactivar {nombre}`, `Reactivar {nombre}`). `LocationPanel` es **un solo panel y un solo esquema Zod** (`location-form-schema.ts`) para crear y editar; el 409 de nombre repetido sale junto al campo. «Desactivar» (`DeactivateLocationDialog`) explica que no hay opción de eliminar y muestra dentro del diálogo el motivo del 409 (habitaciones activas o personal de limpieza asignado). `['locations']` es el prefijo común de las consultas, así que guardar refresca también la lista del formulario de usuarios.
- Tipos de habitación (HU-07): `/config/tipos` (`features/room-types/`, mismo módulo y misma estructura que Locaciones). Lista con filtros de categoría y estado; columnas nombre, categoría (Habitación o Departamento), capacidad («2 incluidas · máx. 4»), precio base y persona extra (`formatMxn`), habitaciones asignadas, estado (`StatusBadge kind="room_type"`: Activo / Inactivo) y botones de ícono. `RoomTypePanel` es un solo panel y un solo esquema Zod (`room-type-form-schema.ts`) para crear y editar, y **valida mientras se escribe** (`mode: 'onChange'`): capacidad máxima ≥ incluida (se revisa también al cambiar la incluida), precios ≥ 0 y de 2 decimales como máximo; la API repite las reglas (422) y su mensaje sale junto al campo, igual que el 409 de nombre repetido. Los importes viajan como **cadenas decimales** (`"850.00"`), nunca como números de coma flotante, y las capacidades como enteros. «Desactivar» explica que no hay eliminar y muestra el 409 («Desactiva primero sus habitaciones») con el número de habitaciones activas.
- Habitaciones (HU-08): `/config/habitaciones` (`features/rooms/`, módulo `configuration`; la API se lee con el módulo `rooms`, abierto a los tres roles). Lista con filtros de locación, tipo, estado operativo y activa (se filtra en el cliente sobre el catálogo completo); columnas número o nombre, locación, tipo (con la etiqueta «Departamento» si lo es), estado (`StatusBadge kind="room"`), activa (Activa / Inactiva) y botones de ícono (`Editar {código} de {locación}`, `Desactivar…`, `Reactivar…`); cabe en 1280 px. `RoomPanel` es un solo panel y un solo esquema Zod (`room-form-schema.ts`) para crear y editar; las locaciones y los tipos del formulario salen de los mismos catálogos de las pantallas de Locaciones y Tipos (solo los activos, más el propio de la habitación si está cerrado). **El estado no se edita aquí**: al editar se muestra de solo lectura y una habitación nueva nace «Disponible». El 409 de código repetido en la locación sale junto al campo. Desactivar (o cambiar la locación o el tipo) con reservaciones futuras activas responde 409 con los folios, que `HoldingReservationsNotice` muestra como enlaces a `/reservaciones/{id}` (la ruta llega con HU-13).
- Departamento (HU-09): no tiene pantalla ni endpoint propio. **Cómo registrarlo:** en `/config/tipos` crea un tipo con categoría «Departamento» (nombre, capacidad incluida y máxima, precio base); luego en `/config/habitaciones` crea su habitación eligiendo ese tipo (aparece en el selector como «Loft · Departamento»). **La etiqueta «Departamento» sale siempre de `shared/room-kind/`**: `RoomKindLabel` (nombre del tipo + etiqueta, para tablas, calendario y detalle de la reservación), `roomTypeCategoryLabel`, `roomKindMark` y `roomTypeNameWithKind` (para selectores). Las pantallas futuras (disponibilidad, calendario, detalle) deben usarlos y recibir la categoría de `room.room_type.category`. **La categoría solo cambia la etiqueta**: `category-is-only-a-label.test.ts` falla si algún archivo fuera de `shared/room-kind/` compara la categoría con `room` o `apartment`.
- Temporadas (HU-10): `/config/temporadas` (`features/seasons/`, módulo `configuration`; la API se lee con el módulo `seasons`, abierto al gerente y la recepcionista). Arriba, el aviso «Los cambios aplican solo a reservaciones nuevas». La **línea de tiempo anual** (`SeasonTimeline`, selector de año con la zona horaria del hotel) dibuja una barra por temporada **activa** sobre 12 meses; cada barra va bajo una línea de texto con nombre, fechas, prioridad y, si se cruza con otra, «Se traslapa con …» (la lista es la versión accesible: las barras son decoración; una barra traslapada va rayada y con contorno, no solo de otro color). Un traslape **no bloquea**: la temporada se guarda, el toast sale en tono de advertencia con las temporadas que cruza y la página muestra el aviso «Hay temporadas que se traslapan» con cada par una vez (sale de `overlapping_seasons` de la API). Tabla con filtro de estado; columnas nombre, fechas (`formatCalendarDate`: día de calendario sin zona), prioridad, precios («1 de 2 tipos» o «Precio base en todos»), estado (`StatusBadge kind="season"`) y botones de ícono. `SeasonPanel` es un solo panel y un solo esquema Zod (`season-form-schema.ts`) para crear y editar: nombre, fechas (`<input type="date">`; la final no puede ser anterior), prioridad (0–999) y una **tabla de precio por tipo** con el precio base como referencia (solo tipos activos; vacío = usa el precio base). Los precios son cadenas decimales; un precio de un tipo ya cerrado no se muestra pero se conserva al guardar. Los 409/422 salen junto al campo (`rates.<id>` junto al precio de ese tipo). Desactivar no tiene bloqueos y explica que las reservaciones ya hechas conservan su precio. El esquema comparte las reglas de importe con Tipos de habitación (`shared/forms/field-rules.ts`).
- Políticas (HU-11): `/config/politicas` (`features/policies/`, módulo `configuration`; la API se lee con el módulo `policies`). Una sola página con un formulario (`PoliciesForm`, un esquema Zod en `policies-form-schema.ts` con las reglas de la API): anticipo 0–100 %, horas de apartado (> 0), vigencia del anticipo para reprogramar (> 0, en días o meses), horas de check-in y check-out (`<input type="time">`) y zona horaria. Muestra «Aplica a las reservaciones nuevas» y «Último cambio: {nombre}, {fecha}» (`lastChangeText`, en la zona del hotel; sin cambios dice que son los valores iniciales). **Selector de zona horaria** (`TimeZonePicker`): un buscador que filtra por nombre o id IANA sin importar acentos ni mayúsculas, y la lista (`<select>` nativo) con las zonas de México primero y con su nombre común (`time-zones.ts`: Ciudad de México, Cancún, Mérida, Monterrey, Chihuahua, Hermosillo, Mazatlán, Tijuana, Matamoros, Ojinaga, Ciudad Juárez, Bahía de Banderas) y después el resto de `Intl.supportedValuesOf('timeZone')`; la zona elegida nunca sale de la lista. Al guardar (`PUT`) se avisa con un toast y se llama a `refreshHotelUser()` (`GET /api/auth/me` → `hotelSessionStore`), así las fechas de toda la app usan la zona nueva sin volver a iniciar sesión. Los 422 salen junto al campo.
- Mantenimiento (HU-28): `features/maintenance/`. `/reportar-falla` (los tres roles; `?habitacion=<id>` preselecciona la habitación) con cámara, vista previa y «Quitar foto»; el formulario viaja como `FormData`, que `hotelClient.request` envía tal cual. `/mantenimiento` (lista con filtros en la URL; empieza en «Sin cerrar») y `/mantenimiento/:id` son del gerente y la recepcionista; solo el gerente ve «Pasar a En proceso» y «Cerrar reporte».
- Cargos extra (HU-11): `/config/cargos-extra` (`features/extra-charges/`, mismo módulo y misma estructura que Locaciones y Tipos). Tabla con filtro de estado; columnas nombre (con la marca de texto **«Del sistema»** en los cargos con `system_code`), monto sugerido (`formatMxn`), estado (`StatusBadge kind="extra_charge"`: Activo / Inactivo) y botones de ícono. `ExtraChargePanel` es un solo panel y un solo esquema Zod (`extra-charge-form-schema.ts`) para crear y editar; el 409 de nombre repetido sale junto al campo y el importe viaja como cadena decimal. Un cargo del sistema se puede renombrar y cambiarle el monto, pero **«Desactivar» responde 409** y `DeactivateExtraChargeDialog` muestra el motivo («Los cargos del sistema no se pueden desactivar») dentro del diálogo. El hub de Configuración ya no tiene tarjetas «Próximamente» (`SettingsGrid` conserva ese caso por si llega una sección nueva).
- Pruebas de pantallas con API: `shared/testing/` (`mockApi`, `apiFailure`, `signInAsManager`, `renderWithProviders`) las comparten usuarios y locaciones.
- Recuperar contraseña y activar cuenta (HU-02), rutas públicas en `features/password/`: `/recuperar` (correo; siempre el mismo mensaje) y `/restablecer?token=` / `/activar-cuenta?token=`, que son **una sola página** (`SetPasswordPage`, sobre `SetPasswordScreen`): valida el token con la API al abrir (carga, y para 404/410 el aviso con «Pedir otro enlace»), el título depende del `purpose` que responde la API, dos campos con mostrar/ocultar e indicador en vivo (mínimo 10 caracteres, barra y texto). Al guardar va a `/login?motivo=contrasena-actualizada` o `cuenta-activada`. Comparten con el login `shared/standalone` (`StandalonePage`, `Notice`).
- Mi cuenta (HU-44): `/mi-cuenta` (`features/account/`) está abierta a todos los roles del hotel: `route-access.ts` la declara con `accessForAnyRole()` (`handle.access = { anyRole: true }`; `roleCanOpen` decide). Muestra nombre, correo, rol y hotel, y el formulario «Cambiar contraseña» (actual, nueva con el mismo `PasswordStrengthIndicator` de HU-02 y confirmación; cada campo con su mostrar/ocultar vía `PasswordInput`, compartido con `SetPasswordPage`). Los 422 se asignan a su campo (`ApiError.fieldMessage`), el 429 se muestra en el formulario y el éxito avisa con un toast y limpia el formulario. El menú de usuario (`UserMenu`, de ambos layouts, con áreas de 48 px en limpieza) trae «Mi cuenta» antes de «Cerrar sesión».
- Panel de StaySync (HU-34 y HU-36): `features/platform/`. Tiene su propia matriz (`shared/auth/panel-permissions.ts`), sesión y cliente (`panelClient`, en `panel-session.ts`): **una pantalla del panel nunca usa `hotelClient`**. Cada página declara su módulo en `PLATFORM_PATH_MODULES`. `/admin/login` pide la contraseña y después el código o la configuración del segundo factor; `/admin/cuenta/seguridad` lo activa o desactiva; `IdleSessionWarning` avisa un minuto antes de cerrar por inactividad. `/admin/activar-cuenta` comparte `SetPasswordScreen` con la app de los hoteles.
- Tras el login: gerente y recepcionista a `/`, limpieza a `/mis-tareas` (`homePathFor`; el formulario es HU-01).

## Notificaciones push (TEC-09)

- `public/sw.js` es el service worker: solo muestra el push y abre su pantalla al tocarlo. No guarda nada en caché ni intercepta peticiones. Se sirve tal cual, sin pasar por Vite ni TypeScript; lo prueba `shared/push/service-worker.test.ts`.
- `PushNotificationsCard` (`shared/push`, en «Mi cuenta» y en `/notificaciones`) activa y desactiva el push de este navegador. El permiso se pide solo al tocar el botón. Brave trae apagado su servicio push: hay que activar «Usar los servicios de Google para la mensajería push» en `brave://settings/privacy`; la tarjeta lo explica al fallar.
- `PushSync` (en `PrivateLayout`) vuelve a registrar un navegador ya activo para quien entró, y lo da de baja al cerrar sesión (`setLogoutCleanup` en `shared/auth`).
- `public/manifest.webmanifest` y `public/icons/` permiten agregar la app a la pantalla de inicio, requisito del push en iPhone.

## Notificaciones del usuario (HU-46)

- `features/notifications/`: `/notificaciones` (los tres roles) con la lista paginada, «Marcar todas como leídas» y la tarjeta del push. Tocar un aviso lo marca como leído y abre el `path` que da la API.
- La campana de `StaffLayout` abre `NotificationsPanel` con los 10 más recientes. Limpieza no tiene campana: su contador va en la pestaña «Notificaciones» (`unreadCounts` de `BottomBar`).
- La campana y la primera página comparten la consulta (`useLatestNotifications`); `notification.created` la refresca. La clave incluye al usuario, para que en un celular compartido nadie vea los avisos de la sesión anterior.

## Galería de componentes

Solo en desarrollo (`import.meta.env.DEV`; no existe en `npm run build`):

```bash
npm run dev
# abrir http://localhost:5173/dev/componentes
```

Muestra colores, estados, tipografía, contraste medido, todos los componentes y sus estados, las piezas de la barra superior y los layouts en 360 px y 1280 px.
