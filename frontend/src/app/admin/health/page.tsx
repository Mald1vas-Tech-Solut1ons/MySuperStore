"use client";

import { AlertTriangle, CheckCircle2, HelpCircle, XCircle } from "lucide-react";
import { adminApi } from "@/lib/api";
import { AdminPage } from "@/components/panel/AdminPage";
import { Pending } from "@/components/panel/Pending";
import { dateTime, ghostButton } from "@/components/panel/ui";
import { useLoad } from "@/components/panel/useLoad";

type State = "ok" | "warning" | "error" | "unknown";
type Health = { checked_at: string; checks: { name: string; state: State; detail: string }[] };

const LOOK = {
  ok: { icon: CheckCircle2, label: "Certo", color: "text-emerald-400" },
  warning: { icon: AlertTriangle, label: "Atenção", color: "text-amber-400" },
  error: { icon: XCircle, label: "Problema", color: "text-rose-400" },
  unknown: { icon: HelpCircle, label: "Sem sinal", color: "text-muted-foreground" },
};
const ORDER: State[] = ["error", "warning", "unknown", "ok"];

export default function HealthPage() {
  const { data, failed, reload } = useLoad<Health>(() => adminApi.health(), []);
  return (
    <AdminPage title="Saúde do sistema" subtitle="Cada linha é verificada na hora em que você abre esta página.">
      {!data || failed ? <Pending failed={failed} onRetry={reload} /> : (
        <>
          <div className="mb-4 flex items-center justify-between gap-4 text-sm text-muted-foreground">
            <span>Verificado em {dateTime(data.checked_at)}</span>
            <button type="button" onClick={reload} className={ghostButton}>Verificar de novo</button>
          </div>
          <ul className="divide-y divide-border rounded-2xl border border-border bg-card">
            {[...data.checks].sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state)).map((c) => {
              const { icon: Icon, label, color } = LOOK[c.state];
              return (
                <li key={c.name} className="flex items-center gap-4 p-4">
                  <Icon aria-hidden className={`h-6 w-6 shrink-0 ${color}`} />
                  <div className="min-w-0 flex-1"><p className="font-semibold text-foreground">{c.name}</p><p className="text-sm text-muted-foreground">{c.detail}</p></div>
                  <span className={`text-sm font-semibold ${color}`}>{label}</span>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </AdminPage>
  );
}
