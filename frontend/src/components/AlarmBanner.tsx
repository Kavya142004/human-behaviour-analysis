import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Siren } from "lucide-react";
import { Link } from "react-router-dom";
import type { OpenAlarm } from "../lib/alarms";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { useToast } from "./toast";
import { Button } from "./ui";

/** Open alarms of people who share their days with me. It is on every page and looks every ten seconds. */
export function AlarmBanner() {
  const client = useQueryClient();
  const toast = useToast();
  const alarms = useQuery({
    queryKey: ["alarms"],
    queryFn: () => api.get<OpenAlarm[]>("/alarms"),
    refetchInterval: 10_000,
  });
  const take = useMutation({
    mutationFn: (id: string) => api.post(`/alarms/${id}/take`),
    onSuccess: () => toast.success("The others see that you take care of it."),
    onError: toast.error,
    onSettled: () => client.invalidateQueries({ queryKey: ["alarms"] }),
  });
  return alarms.data?.map((alarm) => (
    <div
      key={alarm.id}
      role="alert"
      className="flex flex-wrap items-center gap-x-4 gap-y-3 border-b border-line bg-danger-soft px-4 py-4 text-danger-ink sm:px-6"
    >
      <Siren className="size-7 shrink-0" aria-hidden />
      <p className="min-w-0 flex-1 basis-60">
        <b className="block text-lg">
          {alarm.reason === "help"
            ? `${alarm.name} fell and asks for help`
            : `${alarm.name} may have fallen and does not answer`}
        </b>
        {formatDateTime(alarm.happened_at)}.{" "}
        <Link to={`/app?person=${alarm.person}`} className="underline">
          See the day
        </Link>
      </p>
      <Button
        variant="danger"
        loading={take.isPending}
        onClick={() => take.mutate(alarm.id)}
      >
        I take care of it
      </Button>
    </div>
  ));
}
