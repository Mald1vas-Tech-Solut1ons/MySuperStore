"use client";

import { useState } from "react";
import { adminApi } from "@/lib/api";
import { AdminPage, Pager } from "@/components/panel/AdminPage";
import { Pending } from "@/components/panel/Pending";
import { Field, dateTime, field } from "@/components/panel/ui";
import { useLoad } from "@/components/panel/useLoad";

type Entry = {
  id: string; created_at: string; actor_email: string; store_name: string | null; action: string;
  target_type: string; target_label: string; changes: Record<string, [unknown, unknown]>; ip: string | null;
};

const ACTION: Record<string, string> = { create: "Criou", update: "Alterou", delete: "Apagou" };
const TARGET: Record<string, string> = {
  "sellers.Seller": "Loja", "sellers.SellerMember": "Pessoa da equipe", "stores.StoreDomain": "Domínio", "stores.StoreSettings": "Aparência e frete",
  "catalog.Product": "Produto", "catalog.ProductVariant": "Tamanho, cor ou estoque", "catalog.Category": "Categoria", "catalog.Banner": "Banner",
  "orders.Coupon": "Cupom", "orders.SubOrder": "Pedido", "orders.ReturnRequest": "Devolução", "payments.Payment": "Pagamento", "users.User": "Conta",
};
const FIELD: Record<string, string> = {
  store_name: "nome", status: "situação", commission_rate: "comissão", role: "papel", host: "domínio", is_primary: "principal", exclusive: "exclusiva",
  catalog_only: "só divulgar", brand: "marca", palette: "cores", shipping_mode: "tipo de frete", flat_shipping_price: "preço do frete", free_shipping_min: "frete grátis",
  melhor_envio_token_encrypted: "token do Melhor Envio", name: "nome", base_price: "preço", promotional_price: "preço promocional", is_available: "publicado",
  category_id: "categoria", sku: "código", price: "preço", cost: "custo", stock: "estoque", is_active: "ativo", active: "ativo", title: "título", order: "ordem",
  link_url: "link", code: "código", discount_percentage: "desconto (%)", discount_amount: "desconto (R$)", valid_from: "início", valid_to: "fim", max_uses: "limite de usos",
  min_cart_value: "compra mínima", tracking_code: "rastreio", carrier_name: "transportadora", invoice_link: "nota fiscal", refunded_amount: "valor devolvido",
  pix_key: "chave Pix", efi_payee_code: "conta Efí", cpf_cnpj: "CPF ou CNPJ", password: "senha", totp_secret_encrypted: "segundo fator", description: "descrição", slug: "endereço",
};
const show = (v: unknown) => {
  if (v === null || v === "") return "vazio";
  if (typeof v === "boolean") return v ? "sim" : "não";
  const text = typeof v === "object" ? JSON.stringify(v) : String(v);
  return text.length > 90 ? `${text.slice(0, 90)}…` : text;
};

export default function AuditPage() {
  const [filter, setFilter] = useState({ search: "", action: "", target_type: "", page: 1 });
  const { data, failed, reload } = useLoad<{ count: number; results: Entry[] }>(
    () => adminApi.audit(Object.fromEntries(Object.entries(filter).filter(([, v]) => v))), [filter],
  );
  const change = (patch: Partial<typeof filter>) => setFilter({ ...filter, page: 1, ...patch });
  return (
    <AdminPage title="Auditoria" subtitle="Quem mudou o quê nos painéis, e quando. Ninguém consegue editar nem apagar daqui.">
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <Field label="Buscar por pessoa ou item"><input type="search" className={field} value={filter.search} onChange={(e) => change({ search: e.target.value })} /></Field>
        <Field label="Ação"><select className={field} value={filter.action} onChange={(e) => change({ action: e.target.value })}><option value="">Todas</option>{Object.entries(ACTION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label="Onde"><select className={field} value={filter.target_type} onChange={(e) => change({ target_type: e.target.value })}><option value="">Tudo</option>{Object.entries(TARGET).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      </div>
      {!data || failed ? <Pending failed={failed} onRetry={reload} /> : data.results.length === 0 ? <p className="text-muted-foreground">Nenhum registro com este filtro.</p> : (
        <>
          <ul className="divide-y divide-border rounded-2xl border border-border bg-card">
            {data.results.map((e) => (
              <li key={e.id} className="p-4 text-sm">
                <p className="text-foreground"><span className="font-semibold">{e.actor_email}</span> {(ACTION[e.action] ?? e.action).toLowerCase()} {(TARGET[e.target_type] ?? e.target_type).toLowerCase()} <span className="font-semibold">{e.target_label}</span></p>
                <p className="mt-0.5 text-xs text-muted-foreground">{[dateTime(e.created_at), e.store_name, e.ip && `IP ${e.ip}`].filter(Boolean).join(" · ")}</p>
                {Object.keys(e.changes).length > 0 && (
                  <details className="mt-2">
                    <summary className="cursor-pointer text-muted-foreground">{Object.keys(e.changes).map((f) => FIELD[f] ?? f).join(", ")}</summary>
                    <dl className="mt-2 space-y-1">
                      {Object.entries(e.changes).map(([f, [before, after]]) => (
                        <div key={f} className="break-words"><dt className="inline text-muted-foreground">{FIELD[f] ?? f}: </dt><dd className="inline text-foreground">{e.action === "create" ? show(after) : e.action === "delete" ? show(before) : `de ${show(before)} para ${show(after)}`}</dd></div>
                      ))}
                    </dl>
                  </details>
                )}
              </li>
            ))}
          </ul>
          <Pager page={filter.page} count={data.count} onChange={(page) => setFilter({ ...filter, page })} />
        </>
      )}
    </AdminPage>
  );
}
