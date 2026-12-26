import { activities, names, type Part } from "../lib/behaviour";

/** A line of time. The height of a bar shows how strong the motion is, not only the color. */
export function Strip({
  parts,
  length,
  height = 40,
  label,
  daylight = false,
}: {
  parts: Part[];
  length: number;
  height?: number;
  label: string;
  daylight?: boolean;
}) {
  return (
    <svg
      viewBox={`0 0 ${length} 100`}
      preserveAspectRatio="none"
      className="block w-full rounded-[4px]"
      style={{ height, background: daylight ? "var(--night)" : "var(--hover)" }}
      role="img"
      aria-label={label}
    >
      {daylight && (
        <rect
          x={length / 4}
          width={length / 2}
          height="100"
          fill="var(--daylight)"
        />
      )}
      {parts.map(([activity, start, end], i) => {
        const { color, height: part } = activities[activity];
        // A short walk would be thinner than a pixel, so every motion is at least two minutes wide
        const width = Math.max(
          end - start,
          activity === "still" ? 0 : length / 720,
        );
        return (
          <rect
            key={i}
            x={start}
            width={width}
            y={100 - part * 92}
            height={part * 92}
            fill={color}
          />
        );
      })}
    </svg>
  );
}

export function Legend() {
  return (
    <ul className="flex flex-wrap items-end gap-x-5 gap-y-1 text-sm">
      {names.map((name) => (
        <li key={name} className="flex items-end gap-2">
          <span
            className="mb-0.5 w-2.5"
            style={{
              height: activities[name].height * 18,
              background: activities[name].color,
            }}
          />
          {activities[name].name}
        </li>
      ))}
    </ul>
  );
}

export function HourAxis() {
  return (
    <div
      className="mt-1 flex justify-between text-xs text-muted tabular-nums"
      aria-hidden
    >
      {[0, 6, 12, 18, 24].map((hour) => (
        <span key={hour}>{String(hour).padStart(2, "0")}:00</span>
      ))}
    </div>
  );
}
