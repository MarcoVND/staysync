import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

import styles from './Tabs.module.css'

export interface TabDefinition {
  id: string
  label: string
  content: ReactNode
}

/**
 * Accessible tabs (WAI-ARIA tabs pattern): arrows, Home and End move between them, and only the
 * panel of the selected tab is rendered, so a tab that loads data does it when it is opened.
 */
export function Tabs({ label, tabs }: { label: string; tabs: readonly TabDefinition[] }) {
  const baseId = useId()
  const [selectedId, setSelectedId] = useState(tabs[0]?.id)
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({})

  function select(tabId: string) {
    setSelectedId(tabId)
    tabRefs.current[tabId]?.focus()
  }

  function onKeyDown(event: KeyboardEvent, index: number) {
    const last = tabs.length - 1
    const target =
      event.key === 'ArrowRight'
        ? index === last ? 0 : index + 1
        : event.key === 'ArrowLeft'
          ? index === 0 ? last : index - 1
          : event.key === 'Home'
            ? 0
            : event.key === 'End'
              ? last
              : null
    if (target === null) return
    event.preventDefault()
    const tab = tabs[target]
    if (tab) select(tab.id)
  }

  const selected = tabs.find((tab) => tab.id === selectedId) ?? tabs[0]

  return (
    <div>
      <div role="tablist" aria-label={label} className={styles.tablist}>
        {tabs.map((tab, index) => {
          const isSelected = tab.id === selected?.id
          return (
            <button
              key={tab.id}
              ref={(element) => {
                tabRefs.current[tab.id] = element
              }}
              type="button"
              role="tab"
              id={`${baseId}-tab-${tab.id}`}
              aria-selected={isSelected}
              aria-controls={`${baseId}-panel-${tab.id}`}
              tabIndex={isSelected ? 0 : -1}
              className={styles.tab}
              onClick={() => {
                setSelectedId(tab.id)
              }}
              onKeyDown={(event) => {
                onKeyDown(event, index)
              }}
            >
              {tab.label}
            </button>
          )
        })}
      </div>
      {selected && (
        <div
          role="tabpanel"
          id={`${baseId}-panel-${selected.id}`}
          aria-labelledby={`${baseId}-tab-${selected.id}`}
          tabIndex={0}
          className={styles.panel}
        >
          {selected.content}
        </div>
      )}
    </div>
  )
}
