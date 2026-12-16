import type { ReactNode } from 'react'

import { classNames } from '../../class-names'
import { Skeleton } from '../Skeleton/Skeleton'
import { VisuallyHidden } from '../VisuallyHidden/VisuallyHidden'
import { Pagination, type PaginationProps } from './Pagination'
import styles from './Table.module.css'

export interface TableColumn<TRow> {
  id: string
  header: string
  cell: (row: TRow) => ReactNode
  /** Numbers and amounts go at the end. */
  align?: 'start' | 'end'
}

export interface TablePaginationProps extends Omit<PaginationProps, 'totalRows'> {
  totalRows: number
}

export interface TableProps<TRow> {
  /** Accessible name of the table (visually hidden caption). */
  caption: string
  columns: readonly TableColumn<TRow>[]
  rows: readonly TRow[]
  getRowId: (row: TRow) => string | number
  isLoading?: boolean
  /** Shown instead of the rows when there are none: usually an EmptyState. */
  emptyState?: ReactNode
  /** Without it, the table is not paginated. `page` starts at 1. */
  pagination?: TablePaginationProps
  /** Extra class of a row (for example, to dim the rows of inactive records). */
  rowClassName?: (row: TRow) => string | undefined
  /** Number of skeleton rows while loading. */
  loadingRows?: number
}

/**
 * Data table. It only scrolls sideways inside its own box, never the whole page.
 * Pagination is controlled by the parent (page/pageSize), so it can live in the URL or the query.
 */
export function Table<TRow>({
  caption,
  columns,
  rows,
  getRowId,
  isLoading = false,
  emptyState,
  pagination,
  rowClassName,
  loadingRows = 5,
}: TableProps<TRow>) {
  const isEmpty = !isLoading && rows.length === 0
  const alignment = (column: TableColumn<TRow>) => column.align === 'end' && styles.alignEnd

  return (
    <div className={styles.container}>
      <div className={styles.scroller} role="region" aria-label={caption} tabIndex={0}>
        <table className={styles.table} aria-busy={isLoading || undefined}>
          <caption>
            <VisuallyHidden>{caption}</VisuallyHidden>
          </caption>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.id} scope="col" className={classNames(styles.cell, alignment(column))}>
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {isLoading &&
              Array.from({ length: loadingRows }, (_, rowIndex) => (
                <tr key={rowIndex} data-testid="loading-row">
                  {columns.map((column) => (
                    <td key={column.id} className={styles.cell}>
                      <Skeleton height="1rem" width={column.align === 'end' ? '50%' : '80%'} />
                    </td>
                  ))}
                </tr>
              ))}
            {!isLoading &&
              rows.map((row) => (
                <tr key={getRowId(row)} className={rowClassName?.(row)}>
                  {columns.map((column) => (
                    <td key={column.id} className={classNames(styles.cell, alignment(column))}>
                      {column.cell(row)}
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
        {isLoading && <VisuallyHidden role="status">Cargando…</VisuallyHidden>}
        {isEmpty && <div className={styles.empty}>{emptyState}</div>}
      </div>
      {pagination && !isEmpty && <Pagination {...pagination} />}
    </div>
  )
}
