"use client";

import { useState } from "react";
import Link from "next/link";
import { sellerApi } from "@/lib/api";
import { SellerPageShell } from "@/components/seller/SellerPageShell";
import { BarList, Card, DayChart, Period, Stat, money } from "@/components/panel/ui";
import { Pending } from "@/components/panel/Pending";
import { useLoad } from "@/components/panel/useLoad";

type Finance = {
  orders: number;
  products: string; shipping: string; commission: string; net: string; average_ticket: string;
  cost: string; items_without_cost: number; profit: string | null;
  refunded: { value: string; orders: number };
  received: string; to_receive: string;
  by_day: { date: string; products: string; orders: number }[];
  by_product: { product_name: string; quantity: number; revenue: string; cost: string | null; without_cost: number }[];
  by_channel: { channel: string; orders: number; products: string }[];
};

const CHANNEL: Record<string, string> = { site: "Site da loja" };

export default function FinancePage() {
  return (
    <SellerPageShell title="Financeiro" subtitle="Pedidos pagos, comissão, custo e lucro." allow={["owner", "manager"]}>
      <Finance />
    </SellerPageShell>
  );
}

function Finance() {
  const [days, setDays] = useState(30);
  const { data, failed, reload } = useLoad<Finance>(() => sellerApi.finance(days), [days]);
  return (
    <div className="space-y-6">
      <Period days={days} onChange={setDays} />
      {!data || failed ? <Pending failed={failed} onRetry={reload} /> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Vendas de produtos" value={money(data.products)} note={`${data.orders} ${data.orders === 1 ? "pedido pago" : "pedidos pagos"}`} />
            <Stat label="Valor médio por pedido" value={money(data.average_ticket)} />
            <Stat label="Comissão da plataforma" value={money(data.commission)} />
            <Stat
              label="Lucro"
              value={data.profit === null ? "Sem cálculo" : money(data.profit)}
              note={
                data.profit !== null
                  ? "Vendas menos comissão e custo dos produtos"
                  : data.orders === 0
                    ? "Ainda não há vendas no período"
                    : `Falta o custo em ${data.items_without_cost} ${data.items_without_cost === 1 ? "item vendido" : "itens vendidos"}`
              }
            />
          </div>
          {data.items_without_cost > 0 && (
            <p className="text-sm text-muted-foreground">
              Informe o custo em <Link href="/seller/dashboard/products" className="text-primary underline underline-offset-4">Produtos</Link>, no botão “Tamanhos, cores e custo”. Ele vale para as próximas vendas.
            </p>
          )}
          <Card title="Vendas por período">
            <DayChart label="Vendas por período" format={money} points={data.by_day.map((d) => ({ date: d.date, value: Number(d.products) }))} />
          </Card>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Produtos que mais venderam">
              <BarList
                empty="Nenhuma venda paga no período."
                format={money}
                rows={data.by_product.map((p) => ({ label: p.product_name, value: Number(p.revenue), note: `${p.quantity} un.` }))}
              />
            </Card>
            <Card title="Resumo do dinheiro">
              <dl className="divide-y divide-border text-sm">
                {[
                  ["Produtos", data.products],
                  ["Frete pago pelos clientes", data.shipping],
                  ["Comissão da plataforma", -Number(data.commission)],
                  ["Total da loja", data.net],
                  ["Já repassado", data.received],
                  ["A receber", data.to_receive],
                  ...(data.refunded.orders ? [[`Devolvido (${data.refunded.orders} ${data.refunded.orders === 1 ? "pedido" : "pedidos"})`, data.refunded.value]] : []),
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-4 py-2.5">
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd className="font-semibold tabular-nums text-foreground">{money(value)}</dd>
                  </div>
                ))}
              </dl>
              {data.by_channel.length > 1 && (
                <div className="mt-5">
                  <BarList empty="" format={money} rows={data.by_channel.map((c) => ({ label: CHANNEL[c.channel] ?? c.channel, value: Number(c.products), note: `${c.orders} pedidos` }))} />
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
