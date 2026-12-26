import { expect, test, vi } from "vitest";
import { clock, dayName, duration, moveDay } from "../lib/behaviour";
import { LARGEST, Link } from "../lib/link";
import { pack, RATE, Sampler, strength, VALUES } from "../lib/motion";

test("uneven sensor events become 25 samples per second", () => {
  const samples: number[][] = [];
  const sampler = new Sampler((sample) => samples.push(sample));
  for (let i = 0; i <= 600; i++) {
    const seconds = i / 60 + (i % 3) * 0.002; // 60 events per second, not regular
    expect(sampler.add(seconds, [Math.sin(seconds), 0, 1, 0, 0, 0])).toBe(true);
  }
  expect(samples).toHaveLength(10 * RATE);
  samples.forEach(([x], i) =>
    expect(x).toBeCloseTo(Math.sin((i + 0.5) / RATE), 1),
  );
});

test("a short silence is filled, a long one ends the recording", () => {
  const samples: number[][] = [];
  const sampler = new Sampler((sample) => samples.push(sample));
  sampler.add(0, [1, 0, 0, 0, 0, 0]);
  expect(sampler.add(0.41, [2, 0, 0, 0, 0, 0])).toBe(true);
  expect(samples).toHaveLength(10);
  expect(sampler.add(5, [2, 0, 0, 0, 0, 0])).toBe(false);
});

test("numbers are rounded to one byte", () => {
  const bytes = pack([1, -0.5, 99, 0.1, -3.14, 0]);
  expect([...bytes]).toEqual([20, -10, 127, 1, -31, 0]);
  expect(strength(pack([0, 0, -1, 0, 0, 0]), 0)).toBeCloseTo(1);
});

/** A server that keeps all bytes. Requests or answers can get lost. */
function makeServer() {
  const got: number[] = [];
  const state = {
    got,
    requestLost: false,
    answerLost: false,
    packets: [] as number[],
  };
  const send = async (first: number, bytes: Uint8Array) => {
    if (state.requestLost) throw new Error("lost");
    const have = got.length / VALUES;
    expect(first).toBeLessThanOrEqual(have);
    got.push(...new Int8Array(bytes.buffer).slice((have - first) * VALUES));
    state.packets.push(bytes.length / VALUES);
    if (state.answerLost) throw new Error("lost");
    return { received: got.length / VALUES, chances: [1, 0, 0, 0] };
  };
  return { state, send };
}

test("nothing is lost and nothing comes twice", async () => {
  const { state, send } = makeServer();
  const link = new Link(send);
  const sent: number[] = [];
  const add = (count: number) => {
    for (let i = 0; i < count; i++) {
      const sample = pack([(sent.length % 100) / 20, 0, 1, 0, 0, 0]);
      sent.push(...sample);
      link.add(sample);
    }
  };
  add(50);
  await link.flush();
  state.answerLost = true;
  add(50);
  await link.flush();
  expect(link.isDown).toBe(true);
  expect(link.waitingSeconds).toBe(2);
  state.answerLost = false;
  state.requestLost = true;
  add(1200); // a long time without network
  await link.flush();
  state.requestLost = false;
  await link.flush();
  expect(state.got).toEqual(sent);
  expect(link.isDown).toBe(false);
  expect(link.confirmed).toBe(1300);
  expect(Math.max(...state.packets)).toBe(LARGEST);
});

test("two calls at the same time send only once", async () => {
  const send = vi.fn(async () => ({ received: 1, chances: [] }));
  const link = new Link(send);
  link.add(pack([0, 0, 1, 0, 0, 0]));
  await Promise.all([link.flush(), link.flush()]);
  expect(send).toHaveBeenCalledTimes(1);
});

test("times and days are readable", () => {
  expect(duration(42.4)).toBe("42 min");
  expect(duration(125)).toBe("2 h 5 min");
  expect(clock(545)).toBe("09:05");
  expect(moveDay("2026-03-01", -1)).toBe("2026-02-28");
  expect(dayName("2026-03-10")).toContain("10");
});
