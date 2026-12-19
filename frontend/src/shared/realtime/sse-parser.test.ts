import { describe, expect, it } from 'vitest'

import { readServerSentEvents, ServerSentEventParser } from './sse-parser'

describe('ServerSentEventParser', () => {
  it('reads id, event and data, and ignores the comments of the heartbeat', () => {
    const parser = new ServerSentEventParser()

    const messages = parser.push(
      ': connected\n\n: ping\n\nid: 7\nevent: room.status_changed\ndata: {"a":1}\n\n',
    )

    expect(messages).toEqual([{ id: '7', event: 'room.status_changed', data: '{"a":1}' }])
  })

  it('waits for the blank line and joins a message cut in any place', () => {
    const parser = new ServerSentEventParser()

    expect(parser.push('id: 1\neve')).toEqual([])
    expect(parser.push('nt: reservation.changed\nda')).toEqual([])
    expect(parser.push('ta: {"b":2}\n')).toEqual([])
    expect(parser.push('\n')).toEqual([{ id: '1', event: 'reservation.changed', data: '{"b":2}' }])
  })

  it('accepts CRLF and joins several data lines', () => {
    const parser = new ServerSentEventParser()

    const messages = parser.push('data: uno\r\ndata: dos\r\n\r\n')

    expect(messages).toEqual([{ id: null, event: 'message', data: 'uno\ndos' }])
  })

  it('handles a CRLF split between two chunks', () => {
    const parser = new ServerSentEventParser()

    expect(parser.push('data: x\r')).toEqual([])
    expect(parser.push('\n\r\n')).toEqual([{ id: null, event: 'message', data: 'x' }])
  })

  it('does not emit a message without data', () => {
    const parser = new ServerSentEventParser()

    expect(parser.push('event: algo\n\n')).toEqual([])
  })
})

describe('readServerSentEvents', () => {
  it('reads every message of a body and returns when the server closes it', async () => {
    const encoder = new TextEncoder()
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode(': ping\n\ndata: a\n\ndata: '))
        controller.enqueue(encoder.encode('b\n\n'))
        controller.close()
      },
    })
    const received: string[] = []

    await readServerSentEvents(body, (message) => received.push(message.data))

    expect(received).toEqual(['a', 'b'])
  })
})
