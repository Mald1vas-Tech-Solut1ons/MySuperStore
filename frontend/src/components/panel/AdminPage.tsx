"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  ["/admin", "Visão geral"], ["/admin/stores", "Lojas"], ["/admin/health", "Saúde do sistema"],
  ["/admin/audit", "Auditoria"], ["/admin/logins", "Acessos"],
] as const;

export function AdminPage({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  const pathname = usePathname();
  const isActive = (href: string) => pathname === href || (href !== "/admin" && pathname.startsWith(`${href}/`));
  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <nav aria-label="Super admin" className="mb-8 flex gap-1 overflow-x-auto border-b border-border">
        {TABS.map(([href, label]) => (
          <Link key={href} href={href} aria-current={isActive(href) ? "page" : undefined}
            className={`min-h-11 shrink-0 border-b-2 px-4 py-3 text-sm font-semibold ${isActive(href) ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground"}`}>
            {label}
          </Link>
        ))}
      </nav>
      <h1 className="font-display text-3xl font-bold text-foreground">{title}</h1>
      <p className="mb-8 mt-1 text-muted-foreground">{subtitle}</p>
      {children}
    </main>
  );
}

/** Página de uma lista que chega em partes. */
export function Pager({ page, count, size = 24, onChange }: { page: number; count: number; size?: number; onChange: (p: number) => void }) {
  const last = Math.max(1, Math.ceil(count / size));
  const button = "min-h-11 rounded-xl border border-border px-4 text-sm font-semibold disabled:opacity-40";
  return (
    <div className="mt-6 flex items-center justify-between gap-4 text-sm text-muted-foreground">
      <span>{count.toLocaleString("pt-BR")} {count === 1 ? "registro" : "registros"} · página {page} de {last}</span>
      <div className="flex gap-2">
        <button type="button" className={button} disabled={page <= 1} onClick={() => onChange(page - 1)}>Anterior</button>
        <button type="button" className={button} disabled={page >= last} onClick={() => onChange(page + 1)}>Próxima</button>
      </div>
    </div>
  );
}
