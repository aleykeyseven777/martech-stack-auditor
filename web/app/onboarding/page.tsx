"use client";

import { useRouter } from "next/navigation";
import useSWR from "swr";
import { api, fetcher } from "@/lib/api";
import type { Connection } from "@/lib/types";
import { Badge, Button, Card } from "@/components/ui";

const CATALOG = [
  {
    vendor: "salesforce",
    label: "Salesforce",
    kind: "CRM",
    desc: "Account, Contact, Lead, CampaignMember",
  },
  {
    vendor: "klaviyo",
    label: "Klaviyo",
    kind: "ESP",
    desc: "Profile, Lists, Custom-Fields",
  },
];

export default function Onboarding() {
  const router = useRouter();
  const { data: conns, mutate } = useSWR<Connection[]>("/v1/connections", fetcher);

  async function connect(vendor: string) {
    const res = await api<{ connection_id: string }>("/v1/connections", {
      method: "POST",
      body: JSON.stringify({ vendor }),
    });
    await mutate();
    // Demo: echten Consent überspringen und direkt Callback aufrufen.
    router.push(`/onboarding/callback?conn=${res.connection_id}`);
  }

  function statusOf(vendor: string) {
    const c = conns?.find((x) => x.vendor === vendor);
    return c?.status ?? "disconnected";
  }

  return (
    <div className="space-y-6">
      <Card className="p-6">
        <div className="text-navy font-semibold text-lg">Systeme verbinden</div>
        <p className="text-grey text-sm">
          OAuth read-only. Spine liest nur Schemata, nie Rohdaten.
        </p>
      </Card>

      <div className="grid grid-cols-2 gap-4">
        {CATALOG.map((s) => {
          const status = statusOf(s.vendor);
          return (
            <Card key={s.vendor} className="p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-navy">{s.label}</div>
                  <Badge
                    tone={
                      status === "connected"
                        ? "green"
                        : status === "pending"
                          ? "amber"
                          : "grey"
                    }
                  >
                    {status}
                  </Badge>
                </div>
                <div className="text-xs text-grey mt-1">
                  {s.kind} · {s.desc}
                </div>
              </div>
              <div className="mt-4">
                {status === "connected" ? (
                  <Button variant="ghost" onClick={() => mutate()}>
                    Verbunden ✓
                  </Button>
                ) : (
                  <Button onClick={() => connect(s.vendor)}>Verbinden</Button>
                )}
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
