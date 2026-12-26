import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { COUNTDOWN, FallAlarm } from "../components/FallAlarm";
import { api } from "../lib/api";
import { TRY_AGAIN } from "../lib/alarms";
import { pack } from "../lib/motion";
import { AFTER, BEFORE, isHit, Recognizer } from "../lib/recognizer";

vi.mock("onnxruntime-web/wasm", () => ({ env: { wasm: {} } }));

/** 100 samples of standing with one hit. */
const motion = (at: number, hit: number) =>
  Array.from({ length: BEFORE + AFTER }, (_, i) => (i === at ? hit : 1));

test("only the strongest hit of one second counts", () => {
  expect(isHit(motion(BEFORE, 2.5))).toBe(true);
  expect(isHit(motion(BEFORE, 1.4))).toBe(false);
  expect(isHit(motion(BEFORE + 1, 2.5))).toBe(false);
  const twoHits = motion(BEFORE, 2.5);
  twoHits[BEFORE + 10] = 3;
  expect(isHit(twoHits)).toBe(false);
});

test("the phone asks the fall network once and knows the activity", async () => {
  const activity = vi.fn(async () => [0.8, 0.2, 0, 0]);
  const fall = vi.fn(async () => [0.99]);
  const onFall = vi.fn();
  const recognizer = new Recognizer({ activity, fall }, onFall);
  for (let i = 0; i < 200; i++) {
    const g = i === 80 ? 2.5 : 1;
    await recognizer.add(pack([0, 0, g, 0, 0, 0]));
  }
  expect(fall).toHaveBeenCalledOnce();
  expect(fall).toHaveBeenCalledWith(expect.any(Float32Array), 100);
  expect(onFall).toHaveBeenCalledWith(0.99);
  expect(activity).toHaveBeenCalledTimes(5); // after 64, 96, 128, 160 and 192 samples
  expect(recognizer.chances[0]).toBeCloseTo(0.8);
});

class SilentAudio {
  currentTime = 0;
  destination = {};
  createOscillator = () => ({
    frequency: {},
    connect: () => {},
    start: () => {},
    stop: () => {},
  });
  close = async () => {};
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("AudioContext", SilentAudio);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function wait(milliseconds: number) {
  for (let i = 0; i < milliseconds; i += 1000)
    await act(() => vi.advanceTimersByTimeAsync(1000));
}

test("without an answer the alarm is sent until it arrives", async () => {
  const put = vi
    .spyOn(api, "put")
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue({ told: ["Meera"] });
  const time = new Date("2026-03-10T10:00:00Z");
  render(<FallAlarm time={time} isTest={false} onClose={() => {}} />);
  await wait((COUNTDOWN - 1) * 1000);
  expect(put).not.toHaveBeenCalled();
  await wait(2000);
  expect(put).toHaveBeenCalledOnce();
  expect(put.mock.calls[0][1]).toMatchObject({ reason: "no_answer" });
  await wait(TRY_AGAIN);
  expect(put).toHaveBeenCalledTimes(2);
  expect(put.mock.calls[1][0]).toBe(put.mock.calls[0][0]); // the same alarm again
  expect(screen.getByText(/Meera can see it now/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Call 112/ })).toBeInTheDocument();
});

test("who is fine does not send anything", async () => {
  const put = vi.spyOn(api, "put");
  const onClose = vi.fn();
  render(<FallAlarm time={new Date()} isTest={false} onClose={onClose} />);
  fireEvent.click(screen.getByRole("button", { name: "I am fine" }));
  expect(onClose).toHaveBeenCalled();
  expect(put).not.toHaveBeenCalled();
});
