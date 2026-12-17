import { useLocation } from 'react-router'

/** Test helper: shows the current path and query string, to check what a screen puts in the URL. */
export function UrlProbe() {
  const location = useLocation()
  return <p data-testid="url">{`${location.pathname}${location.search}`}</p>
}
