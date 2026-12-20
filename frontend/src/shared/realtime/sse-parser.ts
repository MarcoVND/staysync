/** One server-sent event as the wire says it (https://html.spec.whatwg.org/multipage/server-sent-events.html). */
export interface ServerSentMessage {
  id: string | null
  event: string
  data: string
}

/**
 * Turns the text of a `text/event-stream` into messages. It is fed with chunks that may cut a line
 * anywhere. Comments (`: ping`) are ignored, `data` lines are joined with `\n`, and a message is
 * only complete at the blank line that ends it.
 */
export class ServerSentEventParser {
  private buffer = ''
  private skipLineFeed = false
  private id: string | null = null
  private event = ''
  private dataLines: string[] = []

  push(chunk: string): ServerSentMessage[] {
    const messages: ServerSentMessage[] = []
    this.buffer += chunk
    for (;;) {
      const lineEnd = this.nextLineEnd()
      if (lineEnd === null) return messages
      const line = this.buffer.slice(0, lineEnd.index)
      this.buffer = this.buffer.slice(lineEnd.index + lineEnd.length)
      const message = this.readLine(line)
      if (message) messages.push(message)
    }
  }

  /** A line ends in `\n`, `\r\n` or a lone `\r`; a `\r` at the end of a chunk may be followed by `\n`. */
  private nextLineEnd(): { index: number; length: number } | null {
    if (this.skipLineFeed && this.buffer.startsWith('\n')) this.buffer = this.buffer.slice(1)
    this.skipLineFeed = false
    const match = /\r\n|\n|\r/.exec(this.buffer)
    if (match === null) return null
    if (match[0] === '\r' && match.index === this.buffer.length - 1) {
      // Wait for the next chunk to know whether a `\n` follows.
      this.skipLineFeed = true
    }
    return { index: match.index, length: match[0].length }
  }

  private readLine(line: string): ServerSentMessage | null {
    if (line === '') return this.dispatch()
    if (line.startsWith(':')) return null
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'data') this.dataLines.push(value)
    else if (field === 'event') this.event = value
    else if (field === 'id' && !value.includes('\0')) this.id = value
    return null
  }

  private dispatch(): ServerSentMessage | null {
    if (this.dataLines.length === 0) {
      this.event = ''
      return null
    }
    const message = {
      id: this.id,
      event: this.event === '' ? 'message' : this.event,
      data: this.dataLines.join('\n'),
    }
    this.event = ''
    this.dataLines = []
    return message
  }
}

/** Reads the body until the server closes it, calling `onMessage` for each complete message. */
export async function readServerSentEvents(
  body: ReadableStream<Uint8Array>,
  onMessage: (message: ServerSentMessage) => void,
): Promise<void> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  const parser = new ServerSentEventParser()
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      for (const message of parser.push(decoder.decode(value, { stream: true }))) onMessage(message)
    }
  } finally {
    reader.releaseLock()
  }
}
