import { RATE, VALUES } from "./motion";

export const LARGEST = 20 * RATE; // samples in one packet

export type Answer = { received: number; chances: number[] };
type Send = (
  first: number,
  bytes: Uint8Array,
  waited: number,
) => Promise<Answer>;

/**
 * Keeps every sample until the server has confirmed it. Without network the samples wait here,
 * and later they are sent in larger packets.
 */
export class Link {
  confirmed = 0;
  chances: number[] = [];
  isDown = false;
  /** For a demonstration: nothing goes in or out. */
  isCut = false;
  private waiting: number[] = [];
  private busy = false;
  private readonly send: Send;

  constructor(send: Send) {
    this.send = send;
  }

  add(sample: Int8Array) {
    this.waiting.push(...sample);
  }

  get waitingSeconds() {
    return this.waiting.length / VALUES / RATE;
  }

  /** Sends everything that waits. The first error ends it, the next call tries again. */
  async flush(): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    try {
      while (this.waiting.length > 0) {
        if (this.isCut) throw new Error("The connection is cut");
        const bytes = Int8Array.from(this.waiting.slice(0, LARGEST * VALUES));
        const waited = this.waitingSeconds;
        const answer = await this.send(
          this.confirmed,
          new Uint8Array(bytes.buffer),
          waited,
        );
        this.waiting.splice(0, (answer.received - this.confirmed) * VALUES);
        this.confirmed = answer.received;
        this.chances = answer.chances;
        this.isDown = false;
      }
    } catch {
      this.isDown = true;
    } finally {
      this.busy = false;
    }
  }
}
