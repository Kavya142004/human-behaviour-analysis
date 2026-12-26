import { useQuery } from "@tanstack/react-query";
import { Card, PageHeader, QueryState } from "../components/ui";
import { api } from "../lib/api";
import { activities, names } from "../lib/behaviour";
import { formatNumber } from "../lib/format";

type Test = {
  windows: number;
  accuracy: number;
  macro_f1: number;
  table: number[][];
};
type FallTest = {
  falls: number;
  found: number;
  found_by_kind: Record<string, number>;
  actions: { action: string; times: number; alarms: number }[];
  normal_hours: number;
  alarms_in_normal_hours: number;
};
type Results = {
  activity: {
    weights: number;
    training: number;
    people: { training: number; test: number };
    test: Test;
    test_turned: Test;
    simple: Test;
  };
  falls: {
    limit: number;
    weights: number;
    people: number;
    network: FallTest;
    simple_rule: FallTest;
  };
  rates: {
    rate: number;
    bytes: number;
    mb_per_hour: number;
    accuracy: number;
  }[];
  links: {
    loss: number;
    tunnel: number;
    arrived: number;
    sent_once: number;
    extra_data: number;
  }[];
};

const percent = (value: number, digits = 0) =>
  `${(value * 100).toFixed(digits)}%`;

export function ModelPage() {
  const results = useQuery({
    queryKey: ["model-card"],
    queryFn: () => api.get<Results>("/model-card"),
  });
  return (
    <>
      <PageHeader
        title="How good is it?"
        subtitle="All numbers are measured with people the network has never seen."
      />
      <QueryState query={results}>
        {(data) => (
          <div className="space-y-6">
            <Recognition results={data.activity} />
            <Falls falls={data.falls} />
            <div className="grid items-start gap-6 xl:grid-cols-2">
              <DataUse rates={data.rates} />
              <BadLinks links={data.links} />
            </div>
          </div>
        )}
      </QueryState>
    </>
  );
}

function Recognition({ results }: { results: Results["activity"] }) {
  const { test, test_turned, simple, people } = results;
  const numbers = [
    [test.accuracy, `of the windows of ${people.test} new people are right`],
    [test_turned.accuracy, "when the phone is turned in the pocket in any way"],
    [
      simple.accuracy,
      "with the classic method (random forest with 46 calculated values)",
    ],
  ] as const;
  return (
    <Card title="Does it recognize the activity?">
      <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[1fr_1.3fr]">
        <div>
          {numbers.map(([value, text]) => (
            <div
              key={text}
              className="flex items-baseline gap-4 border-t border-line py-3"
            >
              <b className="w-24 shrink-0 text-3xl tabular-nums">
                {percent(value, 1)}
              </b>
              <span>{text}</span>
            </div>
          ))}
          <p className="mt-3 text-sm text-muted">
            A small network with {formatNumber(results.weights)} weights. It
            learned from {formatNumber(results.training)} windows of 2.6 seconds
            from {people.training} people. Sitting and standing are one group,
            because in a pocket they differ only in the angle of the phone.
          </p>
        </div>
        <div className="min-w-0">
          <p id="table-title" className="mb-2 font-semibold">
            What was it really, and what did the network say?
          </p>
          <div className="overflow-x-auto">
            <table
              aria-labelledby="table-title"
              className="w-full min-w-110 text-sm tabular-nums"
            >
              <thead>
                <tr>
                  <td />
                  {names.map((name) => (
                    <th key={name} className="p-2 font-medium">
                      {activities[name].name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {test.table.map((row, i) => {
                  const total = row.reduce((sum, value) => sum + value, 0);
                  return (
                    <tr key={names[i]}>
                      <th scope="row" className="p-2 text-left font-medium">
                        {activities[names[i]].name}
                      </th>
                      {row.map((value, j) => (
                        <td
                          key={j}
                          className="border-2 border-surface p-2 text-center"
                          style={{
                            background: `color-mix(in oklab, var(--series-1) ${(value / total) * 45}%, var(--hover))`,
                          }}
                          title={`${formatNumber(value)} windows`}
                        >
                          {percent(value / total)}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-muted">
            Most mistakes are between walking and stairs. The phone moves almost
            the same way there.
          </p>
        </div>
      </div>
    </Card>
  );
}

function Falls({ falls }: Pick<Results, "falls">) {
  const { network, simple_rule } = falls;
  const rows = [
    ...network.actions.map(({ action, times, alarms }, i) => [
      `False alarms: ${action}, ${times} times`,
      alarms,
      simple_rule.actions[i].alarms,
    ]),
    [
      `False alarms in ${network.normal_hours} hours of normal motion`,
      network.alarms_in_normal_hours,
      simple_rule.alarms_in_normal_hours,
    ],
  ];
  return (
    <Card title="Does it notice a fall?">
      <div className="grid gap-x-12 gap-y-6 lg:grid-cols-[1fr_1.3fr]">
        <div>
          <p className="flex items-baseline gap-4 border-y border-line py-3">
            <b className="w-24 shrink-0 text-3xl tabular-nums">
              {percent(network.found, 1)}
            </b>
            <span>
              of {network.falls} falls of {falls.people} people were found, each
              by a network that did not know this person
            </span>
          </p>
          <ul className="mt-3 space-y-1">
            {Object.entries(network.found_by_kind).map(([kind, found]) => (
              <li key={kind} className="flex justify-between gap-4">
                <span>Falls {kind}</span>
                <b className="tabular-nums">{percent(found, 1)}</b>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-sm text-muted">
            These people were healthy, most of them under 40, and fell on a
            mattress on purpose. A real fall of an old person looks different,
            so the real result will be lower.
          </p>
        </div>
        <div className="min-w-0 overflow-x-auto">
          <table className="w-full min-w-90 text-left tabular-nums">
            <thead>
              <tr className="border-b border-line-strong text-sm">
                <th className="py-2 font-semibold">With the same people</th>
                <th className="py-2 pl-3 text-right font-semibold">Network</th>
                <th className="py-2 pl-3 text-right font-semibold">
                  Simple rule
                </th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-line">
                <td className="py-2">Falls that were found</td>
                <td className="py-2 pl-3 text-right font-semibold">
                  {percent(network.found, 1)}
                </td>
                <td className="py-2 pl-3 text-right">
                  {percent(simple_rule.found, 1)}
                </td>
              </tr>
              {rows.map(([text, ours, rule]) => (
                <tr key={text} className="border-b border-line">
                  <td className="py-2">{text}</td>
                  <td className="py-2 pl-3 text-right font-semibold">{ours}</td>
                  <td className="py-2 pl-3 text-right">{rule}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-sm text-muted">
            The simple rule: a hit of 1.6 g, no motion after it, and another
            angle of the phone. Sitting down hard is the most difficult case for
            both.
          </p>
        </div>
      </div>
    </Card>
  );
}

function DataUse({ rates }: Pick<Results, "rates">) {
  return (
    <Card title="How much mobile data does it need?">
      <p>
        The phone could send more samples, but that does not make the answers
        better. Below 12 samples per second the steps disappear. We use 25
        samples with one byte for each number.
      </p>
      <table className="mt-4 w-full text-left tabular-nums">
        <thead>
          <tr className="border-b border-line-strong text-sm">
            <th className="py-2 font-semibold">Samples per second</th>
            <th className="py-2 pl-3 text-right font-semibold">Bytes</th>
            <th className="py-2 pl-3 text-right font-semibold">
              Data in one hour
            </th>
            <th className="py-2 pl-3 text-right font-semibold">Right</th>
          </tr>
        </thead>
        <tbody>
          {rates.map((row) => {
            const isUsed = row.rate === 25 && row.bytes === 1;
            return (
              <tr
                key={`${row.rate}-${row.bytes}`}
                className={
                  isUsed
                    ? "bg-accent-soft font-semibold"
                    : "border-b border-line"
                }
              >
                <td className="py-2 pl-2">
                  {row.rate}
                  {isUsed && " (used)"}
                </td>
                <td className="py-2 pl-3 text-right">{row.bytes}</td>
                <td className="py-2 pl-3 text-right">{row.mb_per_hour} MB</td>
                <td className="py-2 pr-2 pl-3 text-right">
                  {percent(row.accuracy, 1)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
}

function BadLinks({ links }: Pick<Results, "links">) {
  return (
    <Card title="What if the connection is bad?">
      <p>
        Half an hour over a calculated bad network. The app keeps every sample
        until the server has confirmed it. “Sent once” is a phone that never
        asks what arrived.
      </p>
      <table className="mt-4 w-full text-left tabular-nums">
        <thead>
          <tr className="border-b border-line-strong text-sm">
            <th className="py-2 font-semibold">Lost on the way</th>
            <th className="py-2 pl-3 text-right font-semibold">This app</th>
            <th className="py-2 pl-3 text-right font-semibold">Sent once</th>
            <th className="py-2 pl-3 text-right font-semibold">Extra data</th>
          </tr>
        </thead>
        <tbody>
          {links.map((row) => (
            <tr
              key={`${row.loss}-${row.tunnel}`}
              className="border-b border-line"
            >
              <td className="py-2">
                {percent(row.loss)}
                {row.tunnel > 0 &&
                  ` and ${row.tunnel / 60} minutes in a tunnel`}
              </td>
              <td className="py-2 pl-3 text-right font-semibold">
                {percent(row.arrived, 1)}
              </td>
              <td className="py-2 pl-3 text-right">
                {percent(row.sent_once, 1)}
              </td>
              <td className="py-2 pl-3 text-right">
                {percent(row.extra_data)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
