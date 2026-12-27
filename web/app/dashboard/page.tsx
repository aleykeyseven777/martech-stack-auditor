"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import useSWR from "swr";
import { api, fetcher } from "@/lib/api";
import type { Run } from "@/lib/types";
import { Badge, Button, Card, Kpi } from "@/components/ui";

export default function Dashboard() {
  const router = useRouter();
  const { data: runs, mutate } = useSWR<Run[]>("/v1/runs", fetcher, {
    refreshInterval: 2000,
  });
  const latest = runs?.[0];
  const c = latest?.counts ?? {};

  async function startScan() {
    const run = await api<Run>("/v1/runs", { method: "POST" });
    await mutate();
    router.push(`/findings?run=${run.id}`);
  }

  return (
    <div className="space-y-6">
      <Card className="p-6 flex items-center justify-between">
        <div>
          <div className="text-navy font-semibold text-lg">Stack-Scan</div>
          <p className="text-grey text-sm">
            Read-only-Inventar über Salesforce + ESP. Metadaten only, jede Aussage mit Evidence.
          </p>
          {latest && (
            <div className="mt-2 flex items-center gap-2">
              <Badge
                tone={
                  latest.status === "done"
                    ? "green"
                    : latest.status === "failed"
                      ? "coral"
                      : "amber"
                }
              >
                {latest.status}
              </Badge>
              <span className="text-xs text-grey">Run {latest.id.slice(0, 8)}</span>
            </div>
          )}
        </div>
        <Button onClick={startScan}>Scan starten</Button>
      </Card>

      <div className="grid grid-cols-4 gap-4">
        <Kpi value={c.fields ?? 0} label="Felder im Katalog" />
        <Kpi value={c.redundancies ?? 0} label="Redundanzen" />
        <Kpi value={c.kill_candidates ?? 0} label="Abschalt-Kandidaten" />
        <Kpi value={c.identifiers ?? 0} label="Identifier" />
      </div>

      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="text-navy font-semibold">Letzte Scans</div>
          <Link href="/report" className="text-teal text-sm hover:underline">
            Report ansehen
          </Link>
        </div>
        {!runs?.length && (
          <div className="text-grey text-sm">Noch keine Scans. Starte oben einen.</div>
        )}
        <table className="w-full text-sm">
          <tbody>
            {runs?.map((r) => (
              <tr key={r.id} className="border-t border-lgrey">
                <td className="py-2 font-mono text-xs">{r.id.slice(0, 8)}</td>
                <td className="py-2">
                  <Badge
                    tone={
                      r.status === "done"
                        ? "green"
                        : r.status === "failed"
                          ? "coral"
                          : "amber"
                    }
                  >
                    {r.status}
                  </Badge>
                </td>
                <td className="py-2 text-grey">{r.counts?.redundancies ?? 0} Redundanzen</td>
                <td className="py-2 text-right">
                  <Link href={`/findings?run=${r.id}`} className="text-teal hover:underline">
                    Findings →
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
