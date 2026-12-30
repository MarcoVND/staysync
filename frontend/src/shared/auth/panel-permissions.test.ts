import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { expect, it } from 'vitest'

import { panelCan, PANEL_ROLE_MODULES } from './panel-permissions'

// The API test `test_platform_matrix_matches_the_shared_fixture` checks this same file.
const fixture = JSON.parse(
  readFileSync(resolve(__dirname, '../../../../backend/tests/fixtures/role-access.json'), 'utf-8'),
) as { platform: Record<string, string[]> }

it('has exactly the same matrix as the API (shared fixture)', () => {
  expect(PANEL_ROLE_MODULES).toEqual(fixture.platform)
})

it('keeps the lifecycle of the hotels, the team and the audit log for the super admin', () => {
  for (const module of ['hotel_lifecycle', 'platform_team', 'platform_audit'] as const) {
    expect(panelCan('super_admin', module)).toBe(true)
    expect(panelCan('support', module)).toBe(false)
  }
})
