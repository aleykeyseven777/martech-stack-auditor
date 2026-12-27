"use client";

import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { AuditEntry } from "@/lib/types";
import { Badge, Card } from "@/components/ui";

export default function AuditPage() {
  const { data } = useSWR<AuditEntry[]>("/v1/audit", fetcher, { refreshInterval: 5000 });
  return (
    <Card className="p-6">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-grey border-b border-lgrey">
            <th className="py-2">Zeit</th>
            <th>Actor</th>
            <th>Aktion</th>
            <th>Target</th>
          </tr>
        </thead>
        <tbody>
          {data?.map((a) => (
            <tr key={a.id} className="border-b border-lgrey/60">
              <td className="py-2 text-grey">
                {new Date(a.at * 1000).toLocaleString("de-DE")}
              </td>
              <td>{a.actor}</td>
              <td>
                <Badge tone="teal">{a.action}</Badge>
              </td>
              <td className="font-mono text-xs">{a.target}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!data?.length && <div className="text-grey text-sm py-4">Noch keine Einträge.</div>}
    </Card>
  );
}
