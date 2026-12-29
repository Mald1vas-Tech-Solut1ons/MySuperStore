"use client";

import { useState } from "react";
import Link from "next/link";
import { Loader2, Plus } from "lucide-react";
import { adminApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { apiError, rows } from "@/components/seller/SellerPageShell";
import { AdminPage } from "@/components/panel/AdminPage";
import { Pending } from "@/components/panel/Pending";
import { Card, Field, field, ghostButton, money, primaryButton } from "@/components/panel/ui";
import { useLoad } from "@/components/panel/useLoad";

export type AdminStore = {
  id: string; store_name: string; slug: string; status: string; main_category: string; owner_email: string; commission_rate: string;
  receives_in_master: boolean; exclusive: boolean; domains: { id: string; host: string; is_primary: boolean }[]; products_count: number; sales_30d: string | number;
};
const STATUS: Record<string, string> = { approved: "Ativa", pending: "Aguardando aprovação", suspended: "Suspensa", rejected: "Recusada" };
const SEGMENTS: [string, string][] = [
  ["roupas", "Roupas"], ["moda", "Moda (geral)"], ["calcados", "Calçados"], ["bolsas", "Bolsas e acessórios"], ["moda_fit", "Moda fit"], ["moda_esportiva", "Moda esportiva"],
  ["casa", "Artigos para casa"], ["ferramentas", "Ferramentas"], ["eletronicos", "Eletrônicos"], ["alimentos", "Alimentos"], ["outros", "Outros"],
];
const blank = { store_name: "", owner_email: "", owner_first_name: "", owner_last_name: "", main_category: "outros", domain: "", whatsapp: "", commission: "", catalog_only: false };

export default function StoresPage() {
  const { toast } = useToast();
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(blank);
  const [saving, setSaving] = useState(false);
  const { data, failed, reload } = useLoad<unknown>(() => adminApi.stores.list(search), [search]);
  const text = (key: "store_name" | "owner_email" | "owner_first_name" | "owner_last_name" | "domain" | "whatsapp" | "commission") =>
    ({ className: field, value: form[key], onChange: (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value }) });

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const { commission, ...rest } = form;
      const res = await adminApi.stores.create({ ...rest, ...(commission ? { commission_rate: (Number(commission) / 100).toFixed(4) } : {}) });
      toast(
        res.data.invite_sent === false ? "Loja criada, mas o e-mail de convite não saiu. Peça para a pessoa usar “Esqueci a senha”."
          : res.data.invite_sent ? `Loja criada. ${form.owner_email} recebeu o link para criar a senha.` : "Loja criada. A pessoa entra com a conta que já tem.",
        res.data.invite_sent === false ? "warning" : "success",
      );
      setForm(blank);
      setOpen(false);
      reload();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const stores = rows<AdminStore>(data);
  return (
    <AdminPage title="Lojas" subtitle="Abra uma loja para cada cliente e cuide de domínio, marca, frete e comissão.">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div className="w-full max-w-sm"><Field label="Buscar por nome, e-mail ou domínio"><input type="search" className={field} value={search} onChange={(e) => setSearch(e.target.value)} /></Field></div>
        <button type="button" aria-expanded={open} className={open ? ghostButton : primaryButton} onClick={() => setOpen(!open)}>{open ? "Cancelar" : <><Plus className="h-4 w-4" /> Nova loja</>}</button>
      </div>

      {open && (
        <div className="mb-8">
          <Card title="Nova loja exclusiva" hint="A loja nasce ativa, fora da vitrine da MySuperStore. O dono recebe por e-mail o link para criar a senha.">
            <form onSubmit={create} className="grid gap-4 sm:grid-cols-2">
              <Field label="Nome da loja"><input required maxLength={150} {...text("store_name")} /></Field>
              <Field label="Segmento"><select className={field} value={form.main_category} onChange={(e) => setForm({ ...form, main_category: e.target.value })}>{SEGMENTS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
              <Field label="Nome de quem vai cuidar"><input required maxLength={100} {...text("owner_first_name")} /></Field>
              <Field label="Sobrenome"><input maxLength={100} {...text("owner_last_name")} /></Field>
              <Field label="E-mail de acesso"><input required type="email" {...text("owner_email")} /></Field>
              <Field label="WhatsApp da loja" hint="Com código do país e DDD, como 5511999998888."><input inputMode="tel" {...text("whatsapp")} /></Field>
              <Field label="Domínio" hint="Pode deixar vazio e ligar depois."><input placeholder="lojadocliente.com.br" {...text("domain")} /></Field>
              <Field label="Comissão da plataforma (%)" hint="Vazio usa a comissão padrão."><input type="number" min="0" max="99" step="0.01" {...text("commission")} /></Field>
              <label className="flex items-center gap-3 text-sm text-foreground sm:col-span-2"><input type="checkbox" className="h-5 w-5" checked={form.catalog_only} onChange={(e) => setForm({ ...form, catalog_only: e.target.checked })} /> Só divulgar os produtos, com pedido pelo WhatsApp</label>
              <div className="sm:col-span-2"><button disabled={saving} className={primaryButton}>{saving && <Loader2 className="h-4 w-4 animate-spin" />} Criar loja</button></div>
            </form>
          </Card>
        </div>
      )}

      {!data || failed ? <Pending failed={failed} onRetry={reload} /> : stores.length === 0 ? <p className="text-muted-foreground">Nenhuma loja encontrada.</p> : (
        <ul className="grid gap-4 md:grid-cols-2">
          {stores.map((s) => (
            <li key={s.id} className="rounded-2xl border border-border bg-card p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-bold text-foreground">{s.store_name}</h2>
                  <p className="truncate text-sm text-muted-foreground">{s.owner_email}</p>
                </div>
                <span className={`shrink-0 text-sm font-semibold ${s.status === "approved" ? "text-emerald-400" : "text-amber-400"}`}>{STATUS[s.status] ?? s.status}</span>
              </div>
              <p className="mt-3 text-sm text-foreground">{s.domains.find((d) => d.is_primary)?.host ?? s.domains[0]?.host ?? "Sem domínio próprio"}</p>
              <p className="mt-1 text-sm text-muted-foreground">
                {s.products_count} {s.products_count === 1 ? "produto" : "produtos"} · {money(s.sales_30d)} em 30 dias · comissão de {(Number(s.commission_rate) * 100).toLocaleString("pt-BR")}%
              </p>
              <Link href={`/admin/stores/${s.id}`} className={`${ghostButton} mt-4`}>Configurar</Link>
            </li>
          ))}
        </ul>
      )}
    </AdminPage>
  );
}
