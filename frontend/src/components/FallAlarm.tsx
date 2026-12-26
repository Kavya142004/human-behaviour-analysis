import { PhoneCall } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { sendAlarm, type AlarmReason } from "../lib/alarms";
import { Button, buttonClass, cx } from "./ui";

export const COUNTDOWN = 30; // seconds

/** Something loud and a vibration, so that the person notices the question. */
function useAttention(isOn: boolean) {
  useEffect(() => {
    if (!isOn) return;
    const audio = new AudioContext();
    const timer = setInterval(() => {
      navigator.vibrate?.(400);
      const tone = audio.createOscillator();
      tone.frequency.value = 880;
      tone.connect(audio.destination);
      tone.start();
      tone.stop(audio.currentTime + 0.25);
    }, 1000);
    return () => {
      clearInterval(timer);
      void audio.close();
    };
  }, [isOn]);
}

/** Asks "Are you fine?". Without an answer the family gets an alarm. */
export function FallAlarm({
  time,
  isTest,
  onClose,
}: {
  time: Date;
  isTest: boolean;
  onClose: () => void;
}) {
  const [left, setLeft] = useState(COUNTDOWN);
  const [state, setState] = useState<"asking" | "sending" | "sent">("asking");
  const [told, setTold] = useState<string[]>([]);
  const stopSending = useRef<() => void>(undefined);
  useAttention(state === "asking");

  function send(reason: AlarmReason) {
    setState("sending");
    stopSending.current = sendAlarm(
      { reason: isTest ? "test" : reason, time },
      (names) => {
        setTold(names);
        setState("sent");
      },
    );
  }

  useEffect(() => () => stopSending.current?.(), []);
  useEffect(() => {
    if (state !== "asking") return;
    if (left === 0) return send("no_answer");
    const timer = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(timer);
  });

  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="fall-title"
      className="fixed inset-0 z-[2100] flex flex-col items-center justify-center gap-8 overflow-y-auto bg-surface p-6 text-center"
    >
      {state === "asking" && (
        <>
          <h2 id="fall-title" className="text-4xl font-bold sm:text-5xl">
            Did you fall?
          </h2>
          <p
            className="text-8xl font-bold tabular-nums text-danger-ink"
            role="timer"
          >
            {left}
          </p>
          <p className="max-w-md text-lg">
            {isTest
              ? "This is a test. The people who see your days will hear that it was only a test."
              : "If you do not answer, the people who see your days get an alarm."}
          </p>
          <div className="flex w-full max-w-md flex-col gap-3">
            <Button className="h-20 text-2xl" onClick={onClose}>
              I am fine
            </Button>
            <Button
              variant="danger"
              className="h-20 text-2xl"
              onClick={() => send("help")}
            >
              I need help
            </Button>
          </div>
        </>
      )}
      {state !== "asking" && (
        <>
          <h2 id="fall-title" className="text-4xl font-bold">
            {state === "sending"
              ? "Sending the alarm…"
              : told.length > 0
                ? "The alarm arrived"
                : "Nobody was told"}
          </h2>
          <p className="max-w-md text-lg" role="status">
            {state === "sending"
              ? "Without a connection this page tries again every three seconds."
              : told.length > 0
                ? `${told.join(" and ")} can see it now.`
                : "You do not share your days with anybody yet. Add a person on the page Sharing."}
          </p>
          <div className="flex w-full max-w-md flex-col gap-3">
            {!isTest && (
              <a
                href="tel:112"
                className={cx(buttonClass("danger"), "h-20 gap-3 text-2xl")}
              >
                <PhoneCall className="size-6" /> Call 112
              </a>
            )}
            <Button variant="secondary" className="h-14" onClick={onClose}>
              Close
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
