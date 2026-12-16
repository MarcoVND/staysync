import { useLocation } from 'react-router'

/** Test stand-in for a page the screen navigates to: shows the path and query string it got. */
export function Destination({ title }: { title: string }) {
  const location = useLocation()
  return (
    <>
      <h1>{title}</h1>
      <p data-testid="destination">{`${location.pathname}${location.search}`}</p>
    </>
  )
}
