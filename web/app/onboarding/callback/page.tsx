"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Card } from "@/components/ui";

function Inner() {
  const router = useRouter();
  const params = useSearchParams();
  const connId = params.get("conn");
  const [state, setState] = useState("Verbinde …");

  useEffect(() => {
    if (!connId) {
      setState("Fehler: keine Connection-ID");
      return;
    }
    api(`/v1/connections/${connId}/callback?code=demo-code&state=st`)
      .then(() => {
        setState("Erfolgreich verbunden ✓");
        setTimeout(() => router.replace("/onboarding"), 1200);
      })
      .catch(() => setState("Verbindung fehlgeschlagen"));
  }, [connId, router]);

  return (
    <Card className="p-8 text-navy text-center max-w-md mx-auto">
      <div className="text-lg font-semibold">{state}</div>
      <p className="text-grey text-sm mt-2">OAuth-Consent (Demo-Modus).</p>
    </Card>
  );
}

export default function CallbackPage() {
  return (
    <Suspense fallback={null}>
      <Inner />
    </Suspense>
  );
}
