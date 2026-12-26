import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Part } from "./behaviour";
import { Link, type Answer } from "./link";
import { loadNetworks, Recognizer } from "./recognizer";
import { pack, RATE, readEvent, Sampler, strength, VALUES } from "./motion";

export const SPEED = 6; // the example runs six times faster
const SEND_EVERY = 2000; // milliseconds
const WAVE = 10 * RATE; // the last ten seconds

export type Source = "phone" | "example";
export type Recording = {
  seconds: number;
  packets: number;
  repeated: number;
  bytes: number;
  parts: Part[];
};

// Some browsers ask the person first, for example Safari on the iPhone
type AskingEvent = typeof DeviceMotionEvent & {
  requestPermission?: () => Promise<string>;
};

/** Everything that runs while we measure: the sensor, the packets and the screen that stays on. */
export function useMeasurement() {
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Recording | null>(null);
  const [, redraw] = useState(0);
  const [fall, setFall] = useState<Date | null>(null);
  const recognizer = useRef<Recognizer>(null);
  const link = useRef<Link>(null);
  const id = useRef("");
  const wave = useRef<number[]>([]);
  const cleanUp = useRef<() => void>(undefined);

  useEffect(() => () => cleanUp.current?.(), []);

  async function open(isExample: boolean) {
    recognizer.current = new Recognizer(await loadNetworks(), () =>
      setFall((earlier) => earlier ?? new Date()),
    );
    const recording = await api.post<{ id: string }>("/recordings", {
      started_at: new Date().toISOString(),
      zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      is_example: isExample,
    });
    id.current = recording.id;
    link.current = new Link((first, bytes, waited) =>
      api.post<Answer>(
        `/recordings/${recording.id}/packets?first=${first}&waited=${waited}`,
        bytes,
      ),
    );
  }

  function add(bytes: Int8Array) {
    link.current?.add(bytes);
    void recognizer.current?.add(bytes);
    wave.current = [...wave.current, strength(bytes, 0)].slice(-WAVE);
  }

  /** Real motion of this phone. */
  async function listen(): Promise<() => void> {
    const ask = (DeviceMotionEvent as AskingEvent).requestPermission;
    if (ask && (await ask()) !== "granted")
      throw new Error(
        "The browser does not allow the motion sensor. Allow it in the settings of this page, or try the example.",
      );
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(
        () =>
          reject(
            new Error(
              "This device has no motion sensor. Try the example instead.",
            ),
          ),
        1500,
      );
      window.addEventListener(
        "devicemotion",
        (event) => {
          if (!readEvent(event)) return;
          clearTimeout(timer);
          resolve();
        },
        { once: true },
      );
    });
    await open(false);

    let sampler = new Sampler((sample) => add(pack(sample)));
    let isOpening = false;
    async function onMotion(event: DeviceMotionEvent) {
      const values = readEvent(event);
      if (!values || isOpening || sampler.add(event.timeStamp / 1000, values))
        return;
      // The screen was off and samples are missing. Send the rest and start a new recording.
      isOpening = true;
      await link.current?.flush();
      await open(false).catch(() => stop());
      sampler = new Sampler((sample) => add(pack(sample)));
      isOpening = false;
    }
    window.addEventListener("devicemotion", onMotion);
    // The browser stops the sensor when the screen goes off
    const screen = await navigator.wakeLock
      ?.request("screen")
      .catch(() => undefined);
    return () => {
      window.removeEventListener("devicemotion", onMotion);
      void screen?.release();
    };
  }

  /** Three minutes of another person, for a computer without a sensor. */
  async function replay(): Promise<() => void> {
    const samples = new Int8Array(
      await (await api.blob("/recordings/example")).arrayBuffer(),
    );
    await open(true);
    let at = 0;
    const timer = setInterval(() => {
      for (let i = 0; i < SPEED && at < samples.length; i++, at += VALUES) {
        add(samples.slice(at, at + VALUES));
      }
      if (at >= samples.length && !link.current?.isCut) void stop();
    }, 1000 / RATE);
    return () => clearInterval(timer);
  }

  async function start(chosen: Source) {
    setError("");
    setResult(null);
    wave.current = [];
    try {
      const stopSource = await (chosen === "phone" ? listen() : replay());
      const every = chosen === "phone" ? SEND_EVERY : SEND_EVERY / SPEED;
      const sender = setInterval(() => void link.current?.flush(), every);
      const painter = setInterval(() => redraw((n) => n + 1), 150);
      cleanUp.current = () => {
        stopSource();
        clearInterval(sender);
        clearInterval(painter);
        cleanUp.current = undefined;
      };
      setSource(chosen);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start.");
    }
  }

  async function stop() {
    if (!cleanUp.current || !link.current) return;
    cleanUp.current();
    link.current.isCut = false;
    await new Promise((resolve) => setTimeout(resolve, 300)); // a packet may still be on its way
    await link.current.flush();
    setSource(null);
    if (link.current.waitingSeconds > 0) {
      setError(
        `The last ${Math.round(link.current.waitingSeconds)} seconds could not be sent.`,
      );
    }
    setResult(
      await api.get<Recording>(`/recordings/${id.current}`).catch(() => null),
    );
  }

  return {
    source,
    fall,
    closeFall: () => setFall(null),
    chances: recognizer.current?.chances ?? [],
    error,
    result,
    start,
    stop,
    link: link.current,
    wave: wave.current,
  };
}
