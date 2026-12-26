export type Activity = "still" | "walking" | "stairs" | "running";

export const activities: Record<
  Activity,
  { name: string; color: string; height: number }
> = {
  still: { name: "Sitting or standing", color: "var(--still)", height: 0.22 },
  walking: { name: "Walking", color: "var(--series-1)", height: 0.6 },
  stairs: { name: "Stairs", color: "var(--series-3)", height: 0.78 },
  running: { name: "Running", color: "var(--series-2)", height: 1 },
};
export const names = Object.keys(activities) as Activity[];

/** Activity, start and end. In a day they are minutes, in a recording seconds. */
export type Part = [Activity, number, number];

export type Day = {
  day: string;
  is_today: boolean;
  zone: string;
  name: string;
  parts: Part[];
  minutes: Record<Activity, number>;
  hours: number[];
  usual: number[] | null;
  unusual: { kind: string; text: string }[];
};
export type Days = {
  days: { day: string; active: number; parts: Part[] }[];
  findings: { id: number; day: string; kind: string; text: string }[];
};
export type Person = { id: string; full_name: string };
export type Share = {
  id: number;
  owner: Person;
  viewer: Person;
  created_at: string;
};
export type Shares = { given: Share[]; received: Share[] };

export function duration(minutes: number) {
  const whole = Math.round(minutes);
  if (whole < 60) return `${whole} min`;
  return `${Math.floor(whole / 60)} h ${whole % 60} min`;
}

/** 545 minutes after midnight are "09:05". */
export function clock(minutes: number) {
  const whole = Math.floor(minutes);
  return `${String(Math.floor(whole / 60)).padStart(2, "0")}:${String(whole % 60).padStart(2, "0")}`;
}

/** "2026-03-10" is a day and not a moment, so it must not move with the time zone. */
export function dayName(day: string, style: "short" | "long" = "short") {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-IN", {
    timeZone: "UTC",
    weekday: style,
    day: "numeric",
    month: style,
  });
}

export function moveDay(day: string, by: number) {
  return new Date(Date.parse(`${day}T00:00:00Z`) + by * 86_400_000)
    .toISOString()
    .slice(0, 10);
}
