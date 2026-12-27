"use client";

import React from "react";

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`bg-white rounded-xl border border-lgrey shadow-sm ${className}`}>
      {children}
    </div>
  );
}

export function Kpi({ value, label }: { value: string | number; label: string }) {
  return (
    <Card className="p-4">
      <div className="text-2xl font-bold text-navy">{value}</div>
      <div className="text-xs text-grey mt-1">{label}</div>
      <div className="h-1 bg-teal rounded mt-3" />
    </Card>
  );
}

export function Badge({
  tone = "grey",
  children,
}: {
  tone?: "grey" | "green" | "amber" | "coral" | "teal";
  children: React.ReactNode;
}) {
  const map: Record<string, string> = {
    grey: "bg-lgrey text-grey",
    green: "bg-success/10 text-success",
    amber: "bg-amber/15 text-amber",
    coral: "bg-coral/10 text-coral",
    teal: "bg-teal/10 text-teal-dark",
  };
  return (
    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${map[tone]}`}>
      {children}
    </span>
  );
}

export function Button({
  children,
  variant = "primary",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "danger";
}) {
  const map: Record<string, string> = {
    primary: "bg-teal hover:bg-teal-dark text-white",
    ghost: "bg-white border border-lgrey hover:bg-bg text-navy",
    danger: "bg-coral/10 text-coral hover:bg-coral/20",
  };
  return (
    <button
      {...props}
      className={`px-4 py-2 rounded-lg text-sm font-medium transition disabled:opacity-50 ${map[variant]} ${props.className ?? ""}`}
    >
      {children}
    </button>
  );
}
