"use client";

import { useState } from "react";
import { sellerApi } from "@/lib/api";
import { SellerPageShell } from "@/components/seller/SellerPageShell";
import { BarList, Card, DayChart, Period } from "@/components/panel/ui";
import { Pending } from "@/components/panel/Pending";
import { useLoad } from "@/components/panel/useLoad";

type Traffic = {
  visits: number;
  funnel: { step: string; value: number }[];
  sources: { source: string; visits: number }[];
  campaigns: { campaign: string; visits: number }[];
  devices: { device: string; visits: number }[];
  products: { name: string; slug: string; visits: number }[];
  by_day: { date: string; visits: number }[];
};

const DEVICE: Record<string, string> = { mobile: "Celular", desktop: "Computador", tablet: "Tablet", "": "Não identificado" };
const visits = (v: number) => `${v.toLocaleString("pt-BR")} ${v === 1 ? "visita" : "visitas"}`;

export default function TrafficPage() {
  return (
    <SellerPageShell title="Acessos à vitrine" subtitle="De onde as pessoas vêm e até onde elas chegam na compra." allow={["owner", "manager"]}>
      <Traffic />
    </SellerPageShell>
  );
}

function Traffic() {
  const [days, setDays] = useState(30);
  const { data, failed, reload } = useLoad<Traffic>(() => sellerApi.traffic(days), [days]);
  return (
    <div className="space-y-6">
      <Period days={days} onChange={setDays} />
      {!data || failed ? <Pending failed={failed} onRetry={reload} /> : (
        <>
          <Card title={visits(data.visits)} hint="Cada aba aberta conta como uma visita. Nenhum dado pessoal de quem visita é guardado.">
            <DayChart label="Visitas por período" format={visits} points={data.by_day.map((d) => ({ date: d.date, value: d.visits }))} />
          </Card>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Da visita ao pedido" hint="Percentual em relação às visitas.">
              <BarList
                empty="Sem visitas no período."
                rows={data.funnel.map((f) => ({ label: f.step, value: f.value, note: data.visits ? `${Math.round((f.value / data.visits) * 100)}%` : undefined }))}
              />
            </Card>
            <Card title="Origem das visitas">
              <BarList empty="Sem visitas no período." rows={data.sources.map((s) => ({ label: s.source, value: s.visits }))} />
            </Card>
            <Card title="Produtos mais vistos">
              <BarList empty="Nenhum produto visto no período." rows={data.products.map((p) => ({ label: p.name, value: p.visits }))} />
            </Card>
            <Card title="Aparelho">
              <BarList empty="Sem visitas no período." rows={data.devices.map((d) => ({ label: DEVICE[d.device] ?? d.device, value: d.visits }))} />
            </Card>
          </div>
          <Card title="Campanhas" hint="Para saber qual anúncio ou postagem funciona, divulgue o link com ?utm_source=instagram&utm_campaign=nome-da-campanha no fim.">
            <BarList empty="Nenhuma visita com campanha no período." rows={data.campaigns.map((c) => ({ label: c.campaign, value: c.visits }))} />
          </Card>
        </>
      )}
    </div>
  );
}
