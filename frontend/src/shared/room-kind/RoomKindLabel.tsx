import { classNames } from '../design-system'
import { roomKindMark, type RoomCategory } from './room-kind'
import styles from './RoomKindLabel.module.css'

export interface RoomKindLabelProps {
  category: RoomCategory
  /** The name of the room type, shown before the mark. */
  name?: string
  className?: string
}

/**
 * The name of a room type followed by the «Departamento» tag when it is an apartment. Without a
 * name it renders only the tag (or nothing for a regular room).
 */
export function RoomKindLabel({ category, name, className }: RoomKindLabelProps) {
  const mark = roomKindMark(category)
  if (name === undefined && mark === undefined) return null
  return (
    <span className={classNames(styles.kind, className)}>
      {name}
      {mark && <span className={styles.tag}>{mark}</span>}
    </span>
  )
}
