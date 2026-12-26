// The motion of the phone as numbers. The same rules are in backend/app/ml/signal.py.

export const RATE = 25; // samples per second
export const VALUES = 6; // acceleration x y z in g, rotation x y z in rad/s
export const LONGEST_GAP = 1; // seconds

const STEPS = [0.05, 0.05, 0.05, 0.1, 0.1, 0.1];

/** One byte for each number. */
export function pack(sample: number[]): Int8Array {
  return Int8Array.from(sample, (value, i) =>
    Math.max(-128, Math.min(127, Math.round(value / STEPS[i]))),
  );
}

/** Back to g and rad/s, for the networks on the phone. */
export function unpack(bytes: number[]): Float32Array {
  return Float32Array.from(bytes, (value, i) => value * STEPS[i % VALUES]);
}

/** How strong the acceleration is, in g. 1 means that only gravity is there. */
export function strength(bytes: Int8Array, sample: number): number {
  const at = sample * VALUES;
  return Math.hypot(...[0, 1, 2].map((i) => bytes[at + i] * STEPS[i]));
}

/** Sensors send 60 or 100 events per second, and not regularly. This makes 25 regular samples per second. */
export class Sampler {
  private start: number | null = null;
  private slot = 0;
  private sum = new Array<number>(VALUES).fill(0);
  private count = 0;
  private readonly onSample: (sample: number[]) => void;

  constructor(onSample: (sample: number[]) => void) {
    this.onSample = onSample;
  }

  /** Returns false when the sensor was silent for too long. Then a new recording has to start. */
  add(seconds: number, values: number[]): boolean {
    this.start ??= seconds;
    const slot = Math.floor((seconds - this.start) * RATE);
    if (slot - this.slot > LONGEST_GAP * RATE) return false;
    if (slot > this.slot) {
      const mean = this.sum.map((value) => value / this.count);
      // A slot without an event gets the values of the slot before it
      while (this.slot < slot) {
        this.onSample(mean);
        this.slot++;
      }
      this.sum.fill(0);
      this.count = 0;
    }
    values.forEach((value, i) => (this.sum[i] += value));
    this.count++;
    return true;
  }
}

/** Reads the browser event. Returns null on a computer without sensors. */
export function readEvent(event: DeviceMotionEvent): number[] | null {
  const a = event.accelerationIncludingGravity;
  const r = event.rotationRate;
  if (a?.x == null || a.y == null || a.z == null) return null;
  const radians = Math.PI / 180;
  return [
    a.x / 9.81,
    a.y / 9.81,
    a.z / 9.81,
    (r?.alpha ?? 0) * radians,
    (r?.beta ?? 0) * radians,
    (r?.gamma ?? 0) * radians,
  ];
}
