"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import useSWR from "swr";
import { api, fetcher } from "@/lib/api";
import type { Finding, Run } from "@/lib/types";
import { Badge, Button, Card } from "@/components/ui";

function Inner() {
  const params = useSearchParams();
  const { data: runs } = useSWR<Run[]>("/v1/runs", fetcher, { refreshInterval: 2000 });
  const runId = params.get("run") || runs?.[0]?.id;
  const [filter, setFilter] = useState<string>("");

  const { data: findings, mutate } = useSWR<Finding[]>(
    runId ? `/v1/runs/${runId}/findings` : null,
    fetcher,
    { refreshInterval: 2000 },
  );

  const shown = findings?.filter((f) => !filter || f.type === filter) ?? [];

  async function review(f: Finding, decision: "approved" | "rejected") {
    await api(`/v1/runs/${runId}/findings/${f.id}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, note: "" }),
    });
    mutate();
  }

  return (
    <div className="space-y-5">
      <div className="flex gap-2">
        {["", "redundancy", "kill_candidate"].map((t) => (
          <button
            key={t}
            onClick={() => setFilter(t)}
            className={`px-3 py-1.5 rounded-lg text-sm border ${
              filter === t ? "bg-navy text-white border-navy" : "bg-white border-lgrey text-grey"
            }`}
          >
            {t === "" ? "Alle" : t === "redundancy" ? "Redundanzen" : "Kill-Kandidaten"}
          </button>
        ))}
      </div>

      {!runId && (
        <Card className="p-6 text-grey text-sm">Keine Runs. Starte zuerst einen Scan.</Card>
      )}

      <div className="space-y-3">
        {shown.map((f) => (
          <Card key={f.id} className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <Badge tone={f.severity === "high" ? "coral" : "amber"}>{f.severity}</Badge>
                  <span className="font-semibold text-navy">{f.title}</span>
                  <Badge tone="teal">{f.type}</Badge>
                </div>
                <div className="text-sm text-grey mt-1">{f.narrative}</div>
                <div className="text-xs text-grey mt-2 bg-bg rounded-lg px-3 py-2">
                  <span className="font-medium">Evidence:</span> [{f.evidence.source}]{" "}
                  {f.evidence.detail}
                </div>
              </div>
              <div className="text-right shrink-0 pl-4">
                <div className="text-xs text-grey mb-2">
                  Konfidenz {f.confidence.toFixed(2)}
                </div>
                {f.status === "new" ? (
                  <div className="flex gap-2">
                    <Button onClick={() => review(f, "approved")}>Bestätigen</Button>
                    <Button variant="danger" onClick={() => review(f, "rejected")}>
                      Verwerfen
                    </Button>
                  </div>
                ) : (
                  <Badge tone={f.status === "approved" ? "green" : "coral"}>{f.status}</Badge>
                )}
              </div>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

export default function FindingsPage() {
  return (
    <Suspense fallback={null}>
      <Inner />
    </Suspense>
  );
}
