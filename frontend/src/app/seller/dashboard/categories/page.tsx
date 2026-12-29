"use client";

import { useState } from "react";
import { Loader2, Pencil, Trash2 } from "lucide-react";
import { sellerApi } from "@/lib/api";
import { useAuthStore } from "@/store/authStore";
import { useToast } from "@/components/ui/Toast";
import { SellerPageShell, apiError } from "@/components/seller/SellerPageShell";
import { Card, Field, field, ghostButton, primaryButton } from "@/components/panel/ui";
import { Pending } from "@/components/panel/Pending";
import { useLoad } from "@/components/panel/useLoad";

type Category = { id: string; name: string; parent: string | null; order: number; is_active: boolean; own: boolean; products_count: number };
const blank = { id: "", name: "", parent: "", order: "0" };

export default function CategoriesPage() {
  return (
    <SellerPageShell title="Categorias" subtitle="Como os produtos aparecem divididos no menu e no Google." allow={["owner", "manager", "editor"]}>
      <Categories />
    </SellerPageShell>
  );
}

function Categories() {
  const { toast } = useToast();
  const canEdit = useAuthStore((s) => s.user?.store_role) !== "editor";
  const { data, failed, reload } = useLoad<Category[]>(() => sellerApi.categories.list(), []);
  const [form, setForm] = useState(blank);
  const [saving, setSaving] = useState(false);

  const act = async (work: () => Promise<unknown>, done: string) => {
    setSaving(true);
    try {
      await work();
      toast(done, "success");
      setForm(blank);
      reload();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    const body = { name: form.name, parent: form.parent || null, order: Number(form.order) || 0 };
    act(() => (form.id ? sellerApi.categories.update(form.id, body) : sellerApi.categories.create(body)), form.id ? "Categoria salva." : "Categoria criada.");
  };

  if (!data || failed) return <Pending failed={failed} onRetry={reload} />;
  const roots = data.filter((c) => c.own && !c.parent && c.id !== form.id);
  const nameOf = (id: string | null) => data.find((c) => c.id === id)?.name;

  return (
    <div className="space-y-6">
      {canEdit && (
        <Card title={form.id ? "Editar categoria" : "Nova categoria"}>
          <form onSubmit={save} className="grid gap-4 sm:grid-cols-[2fr_2fr_1fr_auto] sm:items-end">
            <Field label="Nome"><input required maxLength={100} placeholder="Camisetas" className={field} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="Dentro de">
              <select className={field} value={form.parent} onChange={(e) => setForm({ ...form, parent: e.target.value })}>
                <option value="">Nenhuma (principal)</option>
                {roots.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
            <Field label="Ordem"><input type="number" min="0" className={field} value={form.order} onChange={(e) => setForm({ ...form, order: e.target.value })} /></Field>
            <div className="flex gap-2">
              <button disabled={saving} className={primaryButton}>{saving && <Loader2 className="h-4 w-4 animate-spin" />}{form.id ? "Salvar" : "Criar"}</button>
              {form.id && <button type="button" onClick={() => setForm(blank)} className={ghostButton}>Cancelar</button>}
            </div>
          </form>
        </Card>
      )}
      <Card title="Categorias da loja">
        {data.length === 0 ? <p className="text-sm text-muted-foreground">Nenhuma categoria ainda. Crie a primeira para começar a cadastrar produtos.</p> : (
          <ul className="divide-y divide-border">
            {data.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className={`font-semibold ${c.is_active ? "text-foreground" : "text-muted-foreground"}`}>{c.parent ? `${nameOf(c.parent) ?? ""} › ` : ""}{c.name}</p>
                  <p className="text-xs text-muted-foreground">
                    {c.products_count} {c.products_count === 1 ? "produto" : "produtos"}{!c.is_active && " · oculta"}{!c.own && " · categoria padrão da plataforma"}
                  </p>
                </div>
                {canEdit && c.own && (
                  <div className="flex gap-2">
                    <button type="button" className={ghostButton} onClick={() => act(() => sellerApi.categories.update(c.id, { is_active: !c.is_active }), c.is_active ? "Categoria oculta." : "Categoria visível.")}>
                      {c.is_active ? "Ocultar" : "Mostrar"}
                    </button>
                    <button type="button" aria-label={`Editar ${c.name}`} className={ghostButton} onClick={() => setForm({ id: c.id, name: c.name, parent: c.parent ?? "", order: String(c.order) })}><Pencil className="h-4 w-4" /></button>
                    <button
                      type="button" aria-label={`Apagar ${c.name}`} className={ghostButton}
                      onClick={() => {
                        const note = c.products_count ? ` ${c.products_count} produto(s) ficam sem categoria.` : "";
                        if (confirm(`Apagar a categoria ${c.name}?${note}`)) act(() => sellerApi.categories.remove(c.id), "Categoria apagada.");
                      }}
                    ><Trash2 className="h-4 w-4 text-rose-400" /></button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
