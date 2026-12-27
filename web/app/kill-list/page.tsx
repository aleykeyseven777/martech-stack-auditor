"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { KillCandidate, Run } from "@/lib/types";
import { Badge, Card, Kpi } from "@/components/ui";

function Inner() {
  const params = useSearchParams();
  const { data: runs } = useSWR<Run[]>("/v1/runs", fetcher, { refreshInterval: 2000 });
  const runId = params.get("run") || runs?.[0]?.id;
  const { data } = useSWR<KillCandidate[]>(
    runId ? `/v1/runs/${runId}/kill-list` : null,
    fetcher,
  );

  const total = data?.reduce((s, k) => s + k.est_savings, 0) ?? 0;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-3 gap-4">
        <Kpi value={data?.length ?? 0} label="Abschalt-/Review-Kandidaten" />
        <Kpi value={`${total.toLocaleString("de-DE")} €`} label="Geschätzte Ersparnis/Jahr" />
        <Kpi
          value={data?.filter((k) => k.risk === "niedrig").length ?? 0}
          label="mit Risiko: niedrig"
        />
      </div>

      {!data?.length && (
        <Card className="p-6 text-grey text-sm">Keine Kandidaten. Starte einen Scan.</Card>
      )}

      <div className="space-y-3">
        {data?.map((k, i) => (
          <Card key={i} className="p-5 flex items-start justify-between">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold text-navy text-lg">{k.connection}</span>
                <Badge tone={k.risk === "niedrig" ? "green" : "amber"}>Risiko {k.risk}</Badge>
                <Badge tone="grey">Owner {k.owner}</Badge>
              </div>
              <div className="text-xs text-grey mt-2 bg-bg rounded-lg px-3 py-2">
                <span className="font-medium">Evidence:</span> [{k.evidence.source}]{" "}
                {k.evidence.detail}
              </div>
            </div>
            <div className="text-right shrink-0 pl-6">
              <div className="text-xl font-bold text-success">
                {k.est_savings.toLocaleString("de-DE")} €
              </div>
              <div className="text-xs text-grey">pro Jahr</div>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

export default function KillListPage() {
  return (
    <Suspense fallback={null}>
      <Inner />
    </Suspense>
  );
}
