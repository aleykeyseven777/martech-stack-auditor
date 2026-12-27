"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import useSWR from "swr";
import { clearToken, fetcher, getToken } from "@/lib/api";
import type { Me } from "@/lib/types";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "▤" },
  { href: "/onboarding", label: "Systeme verbinden", icon: "⊕" },
  { href: "/findings", label: "Findings", icon: "⚑" },
  { href: "/kill-list", label: "Abschaltliste", icon: "✂" },
  { href: "/report", label: "Report", icon: "▥" },
  { href: "/audit", label: "Audit", icon: "⏱" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const isLogin = pathname === "/login";

  useEffect(() => {
    setReady(true);
    if (!isLogin && !getToken()) router.replace("/login");
  }, [isLogin, router]);

  const { data: me } = useSWR<Me>(!isLogin && ready ? "/v1/me" : null, fetcher, {
    shouldRetryOnError: false,
  });

  if (isLogin || !ready) return <>{children}</>;

  function logout() {
    clearToken();
    router.replace("/login");
  }

  return (
    <div className="flex min-h-screen">
      <aside className="w-60 bg-navy text-white flex flex-col">
        <div className="px-5 py-5 border-b border-white/10">
          <div className="font-bold text-lg tracking-wide">Spine</div>
          <div className="text-teal text-xs">Kontrollpult · MarTech-Stack</div>
        </div>
        <nav className="flex-1 py-3">
          {NAV.map((n) => {
            const active = pathname.startsWith(n.href);
            return (
              <Link
                key={n.href}
                href={n.href}
                className={`flex items-center gap-3 px-5 py-2.5 text-sm transition ${
                  active
                    ? "bg-teal/20 border-l-2 border-teal text-white"
                    : "text-white/70 hover:bg-white/5 hover:text-white"
                }`}
              >
                <span className="opacity-80">{n.icon}</span>
                {n.label}
              </Link>
            );
          })}
        </nav>
        <div className="px-5 py-4 border-t border-white/10 text-xs">
          <div className="text-white/80">{me?.tenant_name ?? "—"}</div>
          <div className="text-white/40">
            {me?.user ?? ""} · {me?.plan ?? ""}
          </div>
          <button onClick={logout} className="mt-2 text-coral hover:underline">
            Abmelden
          </button>
        </div>
      </aside>
      <main className="flex-1 min-w-0">
        <header className="h-16 bg-white border-b border-lgrey flex items-center px-8">
          <h1 className="text-navy font-semibold text-lg">
            {NAV.find((n) => pathname.startsWith(n.href))?.label ?? "Spine"}
          </h1>
        </header>
        <div className="p-8">{children}</div>
      </main>
    </div>
  );
}
