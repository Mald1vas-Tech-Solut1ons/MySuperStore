"use client";

import { useState } from "react";
import { adminApi } from "@/lib/api";
import { AdminPage, Pager } from "@/components/panel/AdminPage";
import { Pending } from "@/components/panel/Pending";
import { Field, dateTime, field } from "@/components/panel/ui";
import { useLoad } from "@/components/panel/useLoad";

type Login = {
  id: number; created_at: string; email: string; method: string; success: boolean; reason: string;
  ip: string | null; user_agent: string; store_name: string | null;
};

const REASON: Record<string, string> = { invalid_credentials: "Senha incorreta ou conta inexistente", otp_invalid: "Código de verificação incorreto", inactive: "Conta desativada" };
// Só o que ajuda a reconhecer o aparelho.
const device = (ua: string) => {
  const system = [["iPhone", "iPhone"], ["iPad", "iPad"], ["Android", "Android"], ["Windows", "Windows"], ["Mac OS", "Mac"], ["Linux", "Linux"]].find(([k]) => ua.includes(k))?.[1];
  const browser = [["Edg", "Edge"], ["OPR", "Opera"], ["Chrome", "Chrome"], ["CriOS", "Chrome"], ["Firefox", "Firefox"], ["Safari", "Safari"]].find(([k]) => ua.includes(k))?.[1];
  return [browser, system].filter(Boolean).join(" no ") || "Aparelho não identificado";
};

export default function LoginsPage() {
  const [filter, setFilter] = useState({ search: "", success: "", page: 1 });
  const { data, failed, reload } = useLoad<{ count: number; results: Login[] }>(
    () => adminApi.logins(Object.fromEntries(Object.entries(filter).filter(([, v]) => v))), [filter],
  );
  const change = (patch: Partial<typeof filter>) => setFilter({ ...filter, page: 1, ...patch });
  return (
    <AdminPage title="Acessos" subtitle="Entradas e tentativas recusadas nas contas. O histórico fica guardado por cerca de seis meses.">
      <div className="mb-6 grid gap-4 sm:grid-cols-2">
        <Field label="Buscar por e-mail ou IP"><input type="search" className={field} value={filter.search} onChange={(e) => change({ search: e.target.value })} /></Field>
        <Field label="Resultado"><select className={field} value={filter.success} onChange={(e) => change({ success: e.target.value })}><option value="">Todos</option><option value="true">Entrou</option><option value="false">Recusado</option></select></Field>
      </div>
      {!data || failed ? <Pending failed={failed} onRetry={reload} /> : data.results.length === 0 ? <p className="text-muted-foreground">Nenhum acesso com este filtro.</p> : (
        <>
          <ul className="divide-y divide-border rounded-2xl border border-border bg-card">
            {data.results.map((l) => (
              <li key={l.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 p-4 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-foreground">{l.email || "Sem e-mail"}</p>
                  <p className="text-xs text-muted-foreground">
                    {[dateTime(l.created_at), l.method === "google" ? "Google" : "Senha", device(l.user_agent), l.ip && `IP ${l.ip}`, l.store_name].filter(Boolean).join(" · ")}
                  </p>
                </div>
                <span className={`font-semibold ${l.success ? "text-emerald-400" : "text-rose-400"}`}>{l.success ? "Entrou" : `Recusado: ${(REASON[l.reason] ?? "motivo não registrado").toLowerCase()}`}</span>
              </li>
            ))}
          </ul>
          <Pager page={filter.page} count={data.count} onChange={(page) => setFilter({ ...filter, page })} />
        </>
      )}
    </AdminPage>
  );
}
