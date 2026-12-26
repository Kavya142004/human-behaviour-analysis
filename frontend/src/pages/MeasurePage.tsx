import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { COUNTDOWN, FallAlarm } from "../components/FallAlarm";
import { Legend, Strip } from "../components/Strip";
import {
  Button,
  buttonClass,
  Card,
  cx,
  FormError,
  PageHeader,
} from "../components/ui";
import { api } from "../lib/api";
import { activities, clock, names } from "../lib/behaviour";
import { formatDateTime, formatNumber } from "../lib/format";
import type { Link as RadioLink } from "../lib/link";
import { RATE } from "../lib/motion";
import { SPEED, useMeasurement, type Recording } from "../lib/useMeasurement";

type Measured = {
  id: string;
  started_at: string;
  seconds: number;
  packets: number;
  repeated: number;
  bytes: number;
};

export function MeasurePage() {
  const { source, error, result, start, stop, link, wave, ...now } =
    useMeasurement();
  const [test, setTest] = useState<Date | null>(null);
  const alarm = now.fall ?? test;
  const [isLocked, setIsLocked] = useState(false);
  const client = useQueryClient();
  useEffect(() => {
    if (result) void client.invalidateQueries();
  }, [result, client]);

  return (
    <>
      <PageHeader
        title="Measure"
        subtitle="The phone recognizes what you are doing and if you fall. Your days are kept on the server."
      />
      {alarm && (
        <FallAlarm
          key={alarm.getTime()}
          time={alarm}
          isTest={alarm === test}
          onClose={() => {
            now.closeFall();
            setTest(null);
          }}
        />
      )}
      {isLocked && source && <PocketScreen onOpen={() => setIsLocked(false)} />}
      <FormError>{error}</FormError>
      {source && link ? (
        <div className="mt-4 grid items-start gap-6 lg:grid-cols-[1.6fr_1fr]">
          <Card
            title={
              source === "phone"
                ? "This phone"
                : `Example, ${SPEED} times faster`
            }
          >
            <Now chances={now.chances} />
            <Wave values={wave} />
            <div className="mt-5 flex flex-wrap gap-3">
              <Button onClick={() => void stop()}>Stop</Button>
              {source === "phone" && (
                <Button variant="secondary" onClick={() => setIsLocked(true)}>
                  Put it in my pocket
                </Button>
              )}
            </div>
          </Card>
          <Connection link={link} />
        </div>
      ) : (
        <div className="mt-4 space-y-6">
          {result && <Result recording={result} />}
          <div className="grid gap-6 md:grid-cols-2">
            <Card title="With this phone">
              <ol className="list-decimal space-y-1.5 pl-5">
                <li>Press the button and allow the motion sensor.</li>
                <li>
                  Press “Put it in my pocket”, so nothing is touched by
                  accident.
                </li>
                <li>
                  Put the phone into the front pocket and do what you always do.
                </li>
              </ol>
              <p className="mt-3 text-sm text-muted">
                The screen has to stay on, because browsers stop the sensor when
                it is off. It needs about half a megabyte of mobile data for one
                hour.
              </p>
              <Button className="mt-5" onClick={() => void start("phone")}>
                Start with this phone
              </Button>
            </Card>
            <Card title="Without a phone">
              <p>
                Replay three minutes of a real person who was not in the
                training: sitting, walking, stairs and running. They go the same
                way as the motion of a phone, but they are not saved in your
                days.
              </p>
              <Button
                variant="secondary"
                className="mt-5"
                onClick={() => void start("example")}
              >
                Replay the example
              </Button>
            </Card>
          </div>
          <Card title="When you fall">
            <p className="max-w-prose">
              While you measure, a network on this phone also looks for falls,
              even without a connection. It asks if you are fine. When you do
              not answer for {COUNTDOWN} seconds, everybody who sees your days
              gets an alarm. It learned from people who fell on a mattress, so
              it can miss a real fall. It does not replace an emergency button.
            </p>
            <Button
              variant="secondary"
              className="mt-5"
              onClick={() => setTest(new Date())}
            >
              Try the alarm
            </Button>
          </Card>
          <History />
        </div>
      )}
    </>
  );
}

function Now({ chances }: { chances: number[] }) {
  if (chances.length === 0)
    return <p className="text-xl font-bold">Waiting for the first seconds…</p>;
  const best = names[chances.indexOf(Math.max(...chances))];
  return (
    <div>
      <p className="text-4xl font-bold" aria-live="polite">
        {activities[best].name}
      </p>
      <ul className="mt-4 grid gap-x-8 gap-y-2 sm:grid-cols-2">
        {names.map((name, i) => (
          <li key={name} className="flex items-center gap-3 text-sm">
            <span className="w-32">{activities[name].name}</span>
            <span className="h-2 flex-1 rounded-r bg-hover">
              <span
                className="block h-2 rounded-r"
                style={{
                  width: `${chances[i] * 100}%`,
                  background: activities[name].color,
                }}
              />
            </span>
            <span className="w-10 text-right tabular-nums">
              {Math.round(chances[i] * 100)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The acceleration of the last ten seconds, 0 to 4 g. */
function Wave({ values }: { values: number[] }) {
  const points = values
    .map((g, i) => `${i},${100 - Math.min(g, 4) * 24}`)
    .join(" ");
  return (
    <figure className="mt-5">
      <svg
        viewBox={`0 0 ${10 * RATE} 100`}
        preserveAspectRatio="none"
        className="block h-28 w-full rounded-[4px] bg-daylight"
        role="img"
        aria-label="Acceleration of the last ten seconds"
      >
        <polyline
          points={points}
          fill="none"
          stroke="var(--ink)"
          strokeWidth="1.5"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <figcaption className="mt-1 text-sm text-muted">
        Acceleration of the last ten seconds
      </figcaption>
    </figure>
  );
}

function Connection({ link }: { link: RadioLink }) {
  const isDown = link.isDown || link.isCut;
  return (
    <Card title="Wireless connection">
      <p
        className={cx(
          "text-xl font-bold",
          isDown ? "text-danger-ink" : "text-success-ink",
        )}
      >
        {isDown ? "No connection" : "Connected"}
      </p>
      <dl className="mt-3 divide-y divide-line border-y border-line">
        <div className="flex justify-between gap-4 py-2">
          <dt>Confirmed by the server</dt>
          <dd className="font-semibold tabular-nums">
            {clock(link.confirmed / RATE)}
          </dd>
        </div>
        <div className="flex justify-between gap-4 py-2">
          <dt>Waiting on this device</dt>
          <dd className="font-semibold tabular-nums">
            {Math.round(link.waitingSeconds)} s
          </dd>
        </div>
      </dl>
      <Button
        variant="secondary"
        className="mt-4"
        onClick={() => {
          link.isCut = !link.isCut;
          if (!link.isCut) void link.flush();
        }}
      >
        {link.isCut ? "Connect again" : "Cut the connection"}
      </Button>
      <p className="mt-3 text-sm text-muted">
        Try it: without a connection the motion waits here, and later nothing is
        missing.
      </p>
    </Card>
  );
}

/** A dark screen that ignores the touches in a pocket. It opens after holding it for a second. */
function PocketScreen({ onOpen }: { onOpen: () => void }) {
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  return (
    <button
      type="button"
      autoFocus
      className="fixed inset-0 z-[2000] flex touch-none items-end justify-center bg-black pb-16 text-lg text-neutral-400 select-none"
      onContextMenu={(event) => event.preventDefault()}
      onPointerDown={() => (timer.current = setTimeout(onOpen, 1000))}
      onPointerUp={() => clearTimeout(timer.current)}
      onPointerLeave={() => clearTimeout(timer.current)}
      onKeyDown={(event) => event.key === "Escape" && onOpen()}
    >
      Measuring. Hold for one second to open.
    </button>
  );
}

function Result({ recording }: { recording: Recording }) {
  const { seconds, packets, repeated, bytes, parts } = recording;
  return (
    <Card title="Your measurement">
      {parts.length === 0 ? (
        <p>This was too short. The network needs at least three seconds.</p>
      ) : (
        <>
          <Strip
            parts={parts}
            length={seconds}
            height={90}
            label="What the server recognized"
          />
          <div className="mt-1 mb-4 flex justify-between text-xs text-muted tabular-nums">
            <span>0:00</span>
            <span>{clock(seconds).replace(/^0/, "")}</span>
          </div>
          <Legend />
        </>
      )}
      <p className="mt-4">
        {clock(seconds).replace(/^0/, "")} minutes arrived in {packets} packets
        with {formatNumber(Math.round(bytes / 1000))} kB. {repeated} of them
        brought samples again, because an answer was lost.
      </p>
      <Link to="/app" className={cx(buttonClass("secondary"), "mt-4")}>
        Open your days
      </Link>
    </Card>
  );
}

function History() {
  const { data } = useQuery({
    queryKey: ["link"],
    queryFn: () => api.get<Measured[]>("/link"),
  });
  if (!data?.length) return null;
  return (
    <Card title="Your last measurements">
      <div className="overflow-x-auto">
        <table className="w-full min-w-120 text-left tabular-nums">
          <thead>
            <tr className="border-b border-line-strong text-sm">
              <th className="py-2 font-semibold">Start</th>
              <th className="py-2 text-right font-semibold">Minutes</th>
              <th className="py-2 text-right font-semibold">Packets</th>
              <th className="py-2 text-right font-semibold">Sent again</th>
              <th className="py-2 text-right font-semibold">Data</th>
            </tr>
          </thead>
          <tbody>
            {data.map((row) => (
              <tr key={row.id} className="border-b border-line">
                <td className="py-2">{formatDateTime(row.started_at)}</td>
                <td className="py-2 text-right">
                  {clock(row.seconds).replace(/^0/, "")}
                </td>
                <td className="py-2 text-right">{formatNumber(row.packets)}</td>
                <td className="py-2 text-right">
                  {formatNumber(row.repeated)}
                </td>
                <td className="py-2 text-right">
                  {formatNumber(Math.round(row.bytes / 1000))} kB
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
