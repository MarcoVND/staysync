import { NotFoundScreen } from '../system/system-screens'

/** Address that matches no route. Outside the private layout, so it also works without a session. */
export function Component() {
  return (
    <main>
      <NotFoundScreen />
    </main>
  )
}
