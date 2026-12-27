"use client";

import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { Run } from "@/lib/types";
import { Badge, Button, Card } from "@/components/ui";

export default function ReportPage() {
  const { data: runs } = useSWR<Run[]>("/v1/runs", fetcher, { refreshInterval: 3000 });
  const latest = runs?.find((r) => r.status === "done");

  return (
    <div className="space-y-5">
      <Card className="p-8">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-navy font-semibold text-xl">Stack-Scan Report</div>
            {latest ? (
              <div className="text-grey text-sm mt-1">
                Run {latest.id.slice(0, 8)} · {latest.counts?.redundancies ?? 0} Redundanzen ·{" "}
                {latest.counts?.kill_candidates ?? 0} Kandidaten
              </div>
            ) : (
              <div className="text-grey text-sm mt-1">Noch kein abgeschlossener Report.</div>
            )}
          </div>
          {latest && (
            <a
              href={`/api/v1/runs/${latest.id}/report.pdf`}
              target="_blank"
              rel="noreferrer"
            >
              <Button>PDF herunterladen</Button>
            </a>
          )}
        </div>
      </Card>

      {latest && (
        <Card className="p-6">
          <div className="text-sm text-grey mb-3">Vorschau</div>
          <Badge tone="green">{latest.status}</Badge>
          <iframe
            className="w-full h-[600px] mt-4 rounded-lg border border-lgrey"
            src={`/api/v1/runs/${latest.id}/report.pdf`}
          />
        </Card>
      )}
    </div>
  );
}
