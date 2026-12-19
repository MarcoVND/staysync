import { vi } from 'vitest'

/** A response whose body the test writes to by hand, like the server does. */
export function controllableStream() {
  const encoder = new TextEncoder()
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c
    },
  })
  return {
    response: new Response(body, {
      headers: { 'Content-Type': 'text/event-stream' },
    }),
    write(text: string) {
      controller.enqueue(encoder.encode(text))
    },
    end() {
      controller.close()
    },
  }
}

export function serverEvent(
  type: string,
  entityId: number,
  extra: Record<string, unknown> = {},
): string {
  const payload = {
    id: `evt-${String(entityId)}`,
    type,
    hotel_id: 1,
    location_ids: [],
    entity_id: entityId,
    data: {},
    truncated: false,
    ...extra,
  }
  return `id: ${payload.id}\nevent: ${type}\ndata: ${JSON.stringify(payload)}\n\n`
}

/** Lets pending promises and zero-delay timers run (with fake timers too). */
export async function flush() {
  await vi.advanceTimersByTimeAsync(0)
}
