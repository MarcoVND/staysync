import { ChevronLeft, ChevronRight } from 'lucide-react'

import { Button } from '../Button/Button'
import { Select } from '../Select/Select'
import styles from './Pagination.module.css'

export interface PaginationProps {
  /** Current page, starting at 1. */
  page: number
  pageSize: number
  totalRows: number
  onPageChange: (page: number) => void
  /** When given, shows the «Filas por página» selector. */
  onPageSizeChange?: (pageSize: number) => void
  pageSizeOptions?: readonly number[]
}

const DEFAULT_PAGE_SIZE_OPTIONS = [10, 25, 50] as const

/** Controlled pagination: the parent owns `page` and `pageSize`. */
export function Pagination({
  page,
  pageSize,
  totalRows,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = DEFAULT_PAGE_SIZE_OPTIONS,
}: PaginationProps) {
  const pageCount = Math.max(1, Math.ceil(totalRows / pageSize))
  const firstRow = totalRows === 0 ? 0 : (page - 1) * pageSize + 1
  const lastRow = Math.min(page * pageSize, totalRows)

  return (
    <nav aria-label="Paginación" className={styles.pagination}>
      <p className={styles.summary}>
        Mostrando {firstRow}–{lastRow} de {totalRows}
      </p>
      <div className={styles.controls}>
        {onPageSizeChange && (
          <label className={styles.pageSize}>
            <span>Filas por página</span>
            <Select
              value={String(pageSize)}
              options={pageSizeOptions.map((size) => ({ value: String(size), label: String(size) }))}
              onChange={(event) => {
                onPageSizeChange(Number(event.target.value))
              }}
            />
          </label>
        )}
        <Button
          variant="ghost"
          icon={ChevronLeft}
          disabled={page <= 1}
          onClick={() => {
            onPageChange(page - 1)
          }}
        >
          Anterior
        </Button>
        <span className={styles.position} aria-current="page">
          Página {page} de {pageCount}
        </span>
        <Button
          variant="ghost"
          disabled={page >= pageCount}
          onClick={() => {
            onPageChange(page + 1)
          }}
        >
          Siguiente
          <ChevronRight size={18} aria-hidden="true" />
        </Button>
      </div>
    </nav>
  )
}
