import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/toast";
import {
  Button,
  buttonClass,
  Card,
  FormError,
  Input,
  PageHeader,
  QueryState,
} from "../components/ui";
import { api } from "../lib/api";
import type { Share, Shares } from "../lib/behaviour";
import { formatDate } from "../lib/format";

export function SharingPage() {
  const shares = useQuery({
    queryKey: ["shares"],
    queryFn: () => api.get<Shares>("/shares"),
  });
  return (
    <>
      <PageHeader
        title="Sharing"
        subtitle="People you choose see your days and hear when something is different. Nobody can ask for it, only you can give it."
      />
      <QueryState query={shares}>
        {(data) => (
          <div className="grid items-start gap-6 lg:grid-cols-2">
            <Card title="Who sees your days">
              <AddPerson />
              <PersonList shares={data.given} kind="given" />
            </Card>
            <Card title="Whose days you see">
              <PersonList shares={data.received} kind="received" />
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}

function AddPerson() {
  const [email, setEmail] = useState("");
  const client = useQueryClient();
  const toast = useToast();
  const add = useMutation({
    mutationFn: () => api.post<Share>("/shares", { email }),
    onSuccess: (share) => {
      toast.success(`${share.viewer.full_name} can see your days now.`);
      setEmail("");
      void client.invalidateQueries({ queryKey: ["shares"] });
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    add.mutate();
  }
  return (
    <form onSubmit={submit} className="mb-5">
      <FormError>{add.error?.message}</FormError>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-56 flex-1">
          <Input
            label="Email of this person"
            type="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <Button type="submit" loading={add.isPending}>
          Share my days
        </Button>
      </div>
    </form>
  );
}

function PersonList({
  shares,
  kind,
}: {
  shares: Share[];
  kind: "given" | "received";
}) {
  const client = useQueryClient();
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/shares/${id}`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["shares"] }),
  });
  if (shares.length === 0) {
    return (
      <p className="text-muted">
        {kind === "given"
          ? "Only you see your days."
          : "Nobody shares their days with you."}
      </p>
    );
  }
  return (
    <ul className="divide-y divide-line border-y border-line">
      {shares.map((share) => {
        const person = kind === "given" ? share.viewer : share.owner;
        return (
          <li key={share.id} className="flex flex-wrap items-center gap-3 py-3">
            <div className="min-w-40 flex-1">
              <p className="font-semibold">{person.full_name}</p>
              <p className="text-sm text-muted">
                since {formatDate(share.created_at)}
              </p>
            </div>
            {kind === "received" && (
              <Link
                to={`/app?person=${person.id}`}
                className={buttonClass("secondary", true)}
              >
                Open days
              </Link>
            )}
            <Button
              variant="secondary"
              small
              loading={remove.isPending && remove.variables === share.id}
              onClick={() => remove.mutate(share.id)}
            >
              Stop sharing
            </Button>
          </li>
        );
      })}
    </ul>
  );
}
