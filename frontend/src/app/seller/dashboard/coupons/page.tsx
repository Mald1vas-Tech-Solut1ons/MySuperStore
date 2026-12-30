"use client";

import { useEffect, useState } from "react";
import { Loader2, Trash2, Ticket } from "lucide-react";
import { sellerApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { SellerPageShell, apiError, rows } from "@/components/seller/SellerPageShell";

type Coupon = {
  id: string;
  code: string;
  discount_percentage: string | null;
  discount_amount: string | null;
  valid_from: string;
  valid_to: string;
  active: boolean;
  is_first_purchase_only: boolean;
  min_cart_value: string | null;
  max_uses: number | null;
  current_uses: number;
};

const today = () => new Date().toISOString().slice(0, 10);
const plusDays = (n: number) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
const fmtDate = (iso: string) => new Date(iso).toLocaleDateString("pt-BR");

export default function SellerCouponsPage() {
  return (
    <SellerPageShell
      title="Cupons de desconto"
      subtitle="Valem só para os produtos da sua loja. O cliente digita o código no carrinho."
      allow={["owner", "manager"]}
    >
      <CouponsManager />
    </SellerPageShell>
  );
}

function CouponsManager() {
  const { toast } = useToast();
  const [items, setItems] = useState<Coupon[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [kind, setKind] = useState<"pct" | "brl">("pct");
  const [form, setForm] = useState({
    code: "", value: "", from: today(), to: plusDays(30), first: false, min: "", max_uses: "",
  });

  const load = () =>
    sellerApi.coupons
      .list()
      .then(({ data }) => setItems(rows<Coupon>(data)))
      .catch(() => toast("Não foi possível carregar os cupons.", "error"))
      .finally(() => setLoading(false));

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await sellerApi.coupons.create({
        code: form.code,
        ...(kind === "pct" ? { discount_percentage: form.value } : { discount_amount: form.value }),
        valid_from: new Date(`${form.from}T00:00:00`).toISOString(),
        valid_to: new Date(`${form.to}T23:59:59`).toISOString(),
        active: true,
        is_first_purchase_only: form.first,
        min_cart_value: form.min || null,
        max_uses: form.max_uses ? Number(form.max_uses) : null,
      });
      setForm({ code: "", value: "", from: today(), to: plusDays(30), first: false, min: "", max_uses: "" });
      toast("Cupom criado.", "success");
      load();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const toggle = async (c: Coupon) => {
    try {
      await sellerApi.coupons.update(c.id, { active: !c.active });
      load();
    } catch (err) {
      toast(apiError(err), "error");
    }
  };

  const remove = async (c: Coupon) => {
    if (!confirm(`Apagar o cupom ${c.code}?`)) return;
    try {
      await sellerApi.coupons.remove(c.id);
      toast("Cupom apagado.", "success");
      load();
    } catch (err) {
      toast(apiError(err), "error");
    }
  };

  const field = "w-full rounded-xl bg-background border border-border/60 px-3 py-2 text-sm focus:outline-none focus:border-primary";
  const label = "text-xs font-semibold text-muted-foreground";

  return (
    <div className="space-y-8">
      <form onSubmit={create} className="p-5 rounded-2xl border border-border/40 bg-card/40 space-y-4">
        <h2 className="font-bold">Novo cupom</h2>
        <div className="grid sm:grid-cols-3 gap-3">
          <div className="space-y-1">
            <span className={label}>Código</span>
            <input required maxLength={50} placeholder="BEMVINDA20" className={`${field} uppercase`}
              value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase().replace(/\s/g, "") })} />
          </div>
          <div className="space-y-1">
            <span className={label}>Tipo de desconto</span>
            <div className="flex rounded-xl border border-border/60 overflow-hidden text-sm">
              {(["pct", "brl"] as const).map((k) => (
                <button key={k} type="button" onClick={() => setKind(k)}
                  className={`flex-1 py-2 ${kind === k ? "bg-primary text-primary-foreground font-bold" : ""}`}>
                  {k === "pct" ? "% do valor" : "R$ fixo"}
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-1">
            <span className={label}>{kind === "pct" ? "Percentual (%)" : "Valor (R$)"}</span>
            <input required type="number" min="0.01" step="0.01" max={kind === "pct" ? 100 : undefined} className={field}
              value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
          </div>
          <div className="space-y-1">
            <span className={label}>Começa em</span>
            <input required type="date" className={field} value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} />
          </div>
          <div className="space-y-1">
            <span className={label}>Termina em</span>
            <input required type="date" className={field} value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} />
          </div>
          <div className="space-y-1">
            <span className={label}>Limite de usos (opcional)</span>
            <input type="number" min="1" className={field} value={form.max_uses} onChange={(e) => setForm({ ...form, max_uses: e.target.value })} />
          </div>
          <div className="space-y-1">
            <span className={label}>Compra mínima R$ (opcional)</span>
            <input type="number" min="0" step="0.01" className={field} value={form.min} onChange={(e) => setForm({ ...form, min: e.target.value })} />
          </div>
          <label className="flex items-center gap-2 text-sm sm:col-span-2 mt-5">
            <input type="checkbox" checked={form.first} onChange={(e) => setForm({ ...form, first: e.target.checked })} />
            Só na primeira compra do cliente
          </label>
        </div>
        <button disabled={saving} className="px-5 py-2.5 rounded-xl bg-primary text-primary-foreground font-bold text-sm disabled:opacity-50 flex items-center gap-2">
          {saving && <Loader2 className="h-4 w-4 animate-spin" />} Criar cupom
        </button>
      </form>

      <section className="space-y-3">
        <h2 className="font-bold">Cupons da loja</h2>
        {loading ? (
          <Loader2 className="h-6 w-6 animate-spin text-primary" />
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum cupom ainda.</p>
        ) : (
          items.map((c) => {
            const expired = new Date(c.valid_to) < new Date();
            return (
              <div key={c.id} className={`flex flex-wrap gap-3 items-center p-4 rounded-2xl border border-border/40 bg-card/40 ${c.active && !expired ? "" : "opacity-60"}`}>
                <Ticket className="h-5 w-5 text-primary shrink-0" />
                <div className="flex-1 min-w-[12rem]">
                  <p className="font-mono font-bold">{c.code}</p>
                  <p className="text-xs text-muted-foreground">
                    {c.discount_percentage ? `${Number(c.discount_percentage)}% off` : `R$ ${Number(c.discount_amount).toFixed(2)} off`}
                    {" · "}{fmtDate(c.valid_from)} a {fmtDate(c.valid_to)}
                    {" · "}{c.current_uses}{c.max_uses ? `/${c.max_uses}` : ""} usos
                    {c.is_first_purchase_only ? " · 1ª compra" : ""}
                  </p>
                </div>
                <span className="text-xs font-semibold">{expired ? "Expirado" : c.active ? "Ativo" : "Pausado"}</span>
                <button type="button" onClick={() => toggle(c)} className="text-xs px-3 py-1.5 rounded-lg border border-border/60 hover:bg-white/5">
                  {c.active ? "Pausar" : "Ativar"}
                </button>
                <button type="button" onClick={() => remove(c)} aria-label={`Apagar ${c.code}`} className="p-2 rounded-lg hover:bg-white/5">
                  <Trash2 className="h-4 w-4 text-rose-500" />
                </button>
              </div>
            );
          })
        )}
      </section>
    </div>
  );
}
