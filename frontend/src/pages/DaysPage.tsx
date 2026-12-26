import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { HourAxis, Legend, Strip } from "../components/Strip";
import {
  buttonClass,
  Card,
  cx,
  EmptyState,
  PageHeader,
  QueryState,
  Select,
} from "../components/ui";
import { api, query } from "../lib/api";
import { useUser } from "../lib/auth";
import {
  activities,
  clock,
  dayName,
  duration,
  moveDay,
  names,
  type Day,
  type Days,
  type Shares,
} from "../lib/behaviour";
import { useFilters } from "../lib/hooks";

export function DaysPage() {
  const user = useUser();
  const filters = useFilters();
  const [person, day] = [filters.get("person"), filters.get("day")];
  const shares = useQuery({
    queryKey: ["shares"],
    queryFn: () => api.get<Shares>("/shares"),
  });
  const chosen = useQuery({
    queryKey: ["day", person, day],
    queryFn: () => api.get<Day>(`/day${query({ person, day })}`),
    refetchInterval: 30_000,
    placeholderData: (last) => last,
  });
  const days = useQuery({
    queryKey: ["days", person],
    queryFn: () => api.get<Days>(`/days${query({ person })}`),
    refetchInterval: 60_000,
  });
  const others = shares.data?.received ?? [];

  return (
    <>
      <PageHeader
        title={person ? `Days of ${chosen.data?.name ?? "…"}` : "Your days"}
      >
        {others.length > 0 && (
          <Select
            label="Person"
            hideLabel
            value={person}
            onChange={(event) =>
              filters.setFilter("person", event.target.value)
            }
            options={[
              { value: "", label: `${user.full_name} (you)` },
              ...others.map(({ owner }) => ({
                value: owner.id,
                label: owner.full_name,
              })),
            ]}
          />
        )}
        {!person && (
          <Link to="/app/measure" className={buttonClass()}>
            Start measuring
          </Link>
        )}
      </PageHeader>
      <div className="space-y-6">
        <QueryState query={chosen}>
          {(data) => (
            <DayCard
              day={data}
              onDay={(value) => filters.setFilter("day", value)}
            />
          )}
        </QueryState>
        <QueryState query={days}>
          {(data) => (
            <Rhythm
              data={data}
              chosen={chosen.data?.day}
              onDay={(value) => filters.setFilter("day", value)}
            />
          )}
        </QueryState>
      </div>
    </>
  );
}

function DayCard({ day, onDay }: { day: Day; onDay: (day: string) => void }) {
  const active = day.minutes.walking + day.minutes.stairs + day.minutes.running;
  return (
    <section aria-labelledby="day-title">
      <div className="mb-3 flex items-center gap-2">
        <button
          type="button"
          className={buttonClass("secondary", true)}
          aria-label="Day before"
          onClick={() => onDay(moveDay(day.day, -1))}
        >
          <ChevronLeft className="size-4" />
        </button>
        <button
          type="button"
          className={buttonClass("secondary", true)}
          aria-label="Next day"
          disabled={day.is_today}
          onClick={() => onDay(moveDay(day.day, 1))}
        >
          <ChevronRight className="size-4" />
        </button>
        <h2 id="day-title" className="ml-1 text-lg font-bold">
          {dayName(day.day, "long")}
          {day.is_today && ", today"}
        </h2>
      </div>
      {day.unusual.map(({ kind, text }) => (
        <p
          key={kind}
          className="mb-3 flex items-start gap-3 rounded-card bg-warning-soft px-4 py-3 font-medium text-warning-ink"
        >
          <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
          {text}
        </p>
      ))}
      {day.parts.length === 0 ? (
        <Card>
          <EmptyState title="Nothing was measured on this day">
            Start a measurement and put the phone in your pocket. The day fills
            from left to right.
          </EmptyState>
        </Card>
      ) : (
        <Card>
          <Strip
            parts={day.parts}
            length={1440}
            height={110}
            daylight
            label={`${duration(active)} in motion on this day`}
          />
          <HourAxis />
          <div className="mt-5 grid gap-x-10 gap-y-6 lg:grid-cols-[1fr_1.4fr]">
            <div>
              <p className="text-4xl font-bold tabular-nums">
                {duration(active)}
              </p>
              <p className="text-muted">in motion</p>
              <dl className="mt-4 divide-y divide-line border-y border-line">
                {names.map((name) => (
                  <div key={name} className="flex items-center gap-3 py-2">
                    <span
                      className="size-3 rounded-[3px]"
                      style={{ background: activities[name].color }}
                    />
                    <dt className="flex-1">{activities[name].name}</dt>
                    <dd className="font-semibold tabular-nums">
                      {duration(day.minutes[name])}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
            <HourChart hours={day.hours} usual={day.usual} />
          </div>
        </Card>
      )}
    </section>
  );
}

/** Bars for this day, and a line for what is usual at this hour. */
function HourChart({
  hours,
  usual,
}: {
  hours: number[];
  usual: number[] | null;
}) {
  const max = Math.max(...hours, ...(usual ?? []), 10);
  return (
    <figure>
      <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">Minutes in motion for each hour</span>
        {usual && (
          <span className="flex items-center gap-2 text-sm">
            <span className="h-0.5 w-4 bg-ink" />
            Usual, from the last 28 days
          </span>
        )}
      </figcaption>
      <div className="flex h-44 items-stretch gap-0.5 border-b border-line-strong">
        {hours.map((minutes, hour) => (
          <div
            key={hour}
            className="group relative flex-1 hover:bg-hover"
            title={`${clock(hour * 60)}: ${Math.round(minutes)} min${usual ? `, usual ${Math.round(usual[hour])} min` : ""}`}
          >
            <div
              className="absolute inset-x-0 bottom-0 rounded-t-[3px] bg-[var(--series-1)]"
              style={{ height: `${(minutes / max) * 100}%` }}
            />
            {usual && (
              <div
                className="absolute inset-x-0 h-0.5 bg-ink"
                style={{ bottom: `calc(${(usual[hour] / max) * 100}% - 1px)` }}
              />
            )}
          </div>
        ))}
      </div>
      <HourAxis />
      {!usual && (
        <p className="mt-2 text-sm text-muted">
          After five measured days you see here what is usual for this hour.
        </p>
      )}
    </figure>
  );
}

function Rhythm({
  data,
  chosen,
  onDay,
}: {
  data: Days;
  chosen?: string;
  onDay: (day: string) => void;
}) {
  const unusual = new Map(
    data.findings.map((finding) => [finding.day, finding.text]),
  );
  return (
    <Card title="The rhythm of four weeks">
      <Legend />
      <ul className="mt-4">
        {data.days.map(({ day, active, parts }) => (
          <li key={day}>
            <button
              type="button"
              onClick={() => {
                onDay(day);
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              aria-current={day === chosen ? "date" : undefined}
              className={cx(
                "grid w-full cursor-pointer grid-cols-[4.75rem_1fr_3.5rem] sm:grid-cols-[5.5rem_1fr_4rem] items-center gap-3 rounded-control px-2 py-0.5 text-left text-sm hover:bg-hover",
                day === chosen && "bg-accent-soft",
              )}
            >
              <span className="flex items-center gap-1 truncate">
                {dayName(day)}
                {unusual.has(day) && (
                  <TriangleAlert
                    className="size-3.5 shrink-0 text-warning-ink"
                    aria-label={unusual.get(day)}
                  />
                )}
              </span>
              <Strip
                parts={parts}
                length={1440}
                height={22}
                daylight
                label={
                  parts.length ? `${active} minutes in motion` : "Not measured"
                }
              />
              <span className="text-right tabular-nums">
                {parts.length ? `${active} min` : "no data"}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="grid grid-cols-[4.75rem_1fr_3.5rem] sm:grid-cols-[5.5rem_1fr_4rem] gap-3 px-2">
        <span />
        <HourAxis />
      </div>
    </Card>
  );
}
