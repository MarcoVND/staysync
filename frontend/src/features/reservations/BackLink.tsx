import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'

import styles from './NewReservationPage.module.css'

export function BackLink({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className={styles.back}>
      <ArrowLeft size={18} aria-hidden="true" />
      {label}
    </Link>
  )
}
