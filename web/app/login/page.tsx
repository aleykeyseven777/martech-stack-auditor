"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("demo@spine.io");
  const [password, setPassword] = useState("demo");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const res = await api<{ access_token: string }>("/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(res.access_token);
      router.replace("/dashboard");
    } catch {
      setErr("Anmeldung fehlgeschlagen — bitte Zugangsdaten prüfen.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-navy">
      <form onSubmit={submit} className="bg-white rounded-2xl p-8 w-[380px] shadow-xl">
        <div className="text-navy font-bold text-2xl">Spine</div>
        <div className="text-grey text-sm mb-6">Kontrollpult über den MarTech-Stack</div>
        <label className="block text-xs text-grey mb-1">E-Mail</label>
        <input
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full mb-3 px-3 py-2 border border-lgrey rounded-lg"
        />
        <label className="block text-xs text-grey mb-1">Passwort</label>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full mb-4 px-3 py-2 border border-lgrey rounded-lg"
        />
        {err && <div className="text-coral text-xs mb-3">{err}</div>}
        <button
          disabled={busy}
          className="w-full bg-teal hover:bg-teal-dark text-white py-2.5 rounded-lg font-medium disabled:opacity-50"
        >
          {busy ? "…" : "Anmelden"}
        </button>
        <div className="text-[11px] text-grey mt-4">Demo: demo@spine.io / demo</div>
      </form>
    </div>
  );
}
