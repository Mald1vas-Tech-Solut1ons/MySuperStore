"use client";

import { useState, type ReactNode } from "react";

// Peças comuns das telas de gestão (painel da loja e super admin).
export const field =
  "w-full rounded-xl bg-background border border-border/60 px-3 py-2.5 text-sm text-foreground focus:outline-none focus:border-primary disabled:opacity-60";
export const primaryButton =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-primary px-5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50";
export const ghostButton =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-border px-4 text-sm font-semibold text-foreground transition-colors hover:bg-white/5 disabled:opacity-50";

export const money = (v: number | string | null | undefined) =>
  Number(v ?? 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
const shortDay = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });

export function Card({ title, hint, action, children }: { title?: string; hint?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-5 sm:p-6">
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="font-bold text-foreground">{title}</h2>}
            {hint && <p className="mt-1 text-sm text-muted-foreground">{hint}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-sm font-medium text-foreground">{label}</span>
      {children}
      {hint && <span className="block text-xs text-muted-foreground">{hint}</span>}
    </label>
  );
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-border bg-card p-5">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-bold text-foreground">{value}</p>
      {note && <p className="mt-1 text-xs text-muted-foreground">{note}</p>}
    </div>
  );
}

export const PERIODS = [7, 30, 90, 365];
export function Period({ days, onChange }: { days: number; onChange: (d: number) => void }) {
  return (
    <div role="group" aria-label="Período" className="inline-flex rounded-xl border border-border p-1">
      {PERIODS.map((d) => (
        <button
          key={d}
          type="button"
          aria-pressed={d === days}
          onClick={() => onChange(d)}
          className={`min-h-9 rounded-lg px-3 text-sm font-semibold ${d === days ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"}`}
        >
          {d === 365 ? "1 ano" : `${d} dias`}
        </button>
      ))}
    </div>
  );
}

/** Lista com barra proporcional ao maior valor. O número fica sempre escrito ao lado. */
export function BarList({ rows, format = String, empty }: { rows: { label: string; value: number; note?: string }[]; format?: (v: number) => string; empty: string }) {
  if (!rows.length) return <p className="text-sm text-muted-foreground">{empty}</p>;
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="min-w-0 truncate text-foreground">{r.label}</span>
            <span className="shrink-0 font-semibold tabular-nums text-foreground">
              {format(r.value)}
              {r.note && <span className="ml-2 font-normal text-muted-foreground">{r.note}</span>}
            </span>
          </div>
          <div aria-hidden className="mt-1.5 h-2 rounded-r bg-muted">
            <div className="h-2 rounded-r bg-primary" style={{ width: `${(r.value / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Colunas por dia (por semana ou mês em períodos longos), com o valor ao passar o mouse, tocar ou usar o teclado. */
export function DayChart({ points, format, label }: { points: { date: string; value: number }[]; format: (v: number) => string; label: string }) {
  const [active, setActive] = useState<number | null>(null);
  const size = points.length > 120 ? 30 : points.length > 31 ? 7 : 1;
  const bars = Array.from({ length: Math.ceil(points.length / size) }, (_, i) => {
    const slice = points.slice(i * size, i * size + size);
    const first = shortDay(slice[0].date);
    const last = shortDay(slice[slice.length - 1].date);
    return { label: first === last ? first : `${first} a ${last}`, value: slice.reduce((t, p) => t + p.value, 0) };
  });
  const max = Math.max(...bars.map((b) => b.value));
  if (!max) return <p className="text-sm text-muted-foreground">Ainda não há movimento neste período.</p>;
  const shown = active === null ? null : bars[active];
  return (
    <div>
      <p aria-live="polite" className="mb-2 h-5 text-sm text-muted-foreground">
        {shown ? <><span className="font-semibold text-foreground">{format(shown.value)}</span> em {shown.label}</> : `Maior valor: ${format(max)}`}
      </p>
      <div role="group" aria-label={label} className="flex h-44 items-end gap-[2px] border-b border-border" onMouseLeave={() => setActive(null)}>
        {bars.map((b, i) => (
          <button
            key={b.label}
            type="button"
            aria-label={`${b.label}: ${format(b.value)}`}
            onMouseEnter={() => setActive(i)}
            onFocus={() => setActive(i)}
            onClick={() => setActive(i)}
            className="flex h-full flex-1 items-end justify-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span
              className={`block w-full max-w-6 rounded-t bg-primary transition-opacity ${active === null || active === i ? "" : "opacity-50"}`}
              style={{ height: b.value ? `max(3px, ${(b.value / max) * 100}%)` : 0 }}
            />
          </button>
        ))}
      </div>
      <div aria-hidden className="mt-1.5 flex justify-between text-xs text-muted-foreground">
        <span>{shortDay(points[0].date)}</span>
        <span>{shortDay(points[points.length - 1].date)}</span>
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted-foreground">Ver em tabela</summary>
        <table className="mt-2 w-full max-w-sm text-left">
          <tbody>
            {bars.map((b) => (
              <tr key={b.label} className="border-t border-border">
                <td className="py-1.5 text-muted-foreground">{b.label}</td>
                <td className="py-1.5 text-right tabular-nums text-foreground">{format(b.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
