import { useQuery } from "@tanstack/react-query";
import { activities, clock, type Activity } from "../lib/behaviour";
import { Legend } from "./Strip";

type Example = {
  wave: [number, number][];
  answers: Activity[];
  answer_seconds: number;
};

/** Three real minutes: the ink is the acceleration, the color is the answer of the network. */
export function ExampleWave() {
  const { data } = useQuery({
    queryKey: ["example-wave"],
    queryFn: async (): Promise<Example> =>
      (await fetch("/example.json")).json(),
    staleTime: Infinity,
  });
  const count = data?.wave.length ?? 450;
  const seconds = count * 0.4;
  const y = (g: number) => 100 - Math.min(g, 5) * 19;
  return (
    <figure>
      <svg
        viewBox={`0 0 ${count} 100`}
        preserveAspectRatio="none"
        className="block h-64 w-full rounded-card bg-surface sm:h-80"
        role="img"
        aria-label="Acceleration of a phone in three minutes, colored by the recognized activity"
      >
        {data?.wave.map(([low, high], i) => {
          const at = Math.min(
            Math.floor((i * 0.4) / data.answer_seconds),
            data.answers.length - 1,
          );
          return (
            <line
              key={i}
              x1={i + 0.5}
              x2={i + 0.5}
              y1={y(high) - 1}
              y2={y(low) + 1}
              stroke={activities[data.answers[at]].color}
              strokeWidth="0.75"
            />
          );
        })}
      </svg>
      <figcaption className="mt-3 flex flex-wrap items-end justify-between gap-3">
        <Legend />
        <span className="text-sm text-muted tabular-nums">
          {clock(seconds).replace(/^0/, "")} minutes
        </span>
      </figcaption>
    </figure>
  );
}
