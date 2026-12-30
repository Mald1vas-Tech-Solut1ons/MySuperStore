"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { adminApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { apiError } from "@/components/seller/SellerPageShell";
import { AdminPage } from "@/components/panel/AdminPage";
import { Pending } from "@/components/panel/Pending";
import { StoreSettingsForm, type StoreSettings } from "@/components/panel/StoreSettingsForm";
import { Card, Field, field, ghostButton, primaryButton } from "@/components/panel/ui";
import { useLoad } from "@/components/panel/useLoad";
import type { AdminStore } from "../page";

export default function StorePage() {
  const { id } = useParams<{ id: string }>();
  const store = useLoad<AdminStore>(() => adminApi.stores.get(id), [id]);
  const settings = useLoad<StoreSettings>(() => adminApi.stores.settings(id), [id]);
  const reload = () => { store.reload(); settings.reload(); };
  const ready = store.data && settings.data && !store.failed && !settings.failed;
  return (
    <AdminPage title={store.data?.store_name ?? "Loja"} subtitle={store.data?.owner_email ?? ""}>
      <Link href="/admin/stores" className="mb-6 inline-block text-sm text-primary underline underline-offset-4">Todas as lojas</Link>
      {ready ? (
        <div className="space-y-6">
          <Domains store={store.data!} onChange={reload} />
          <Commission store={store.data!} onChange={store.reload} />
          <StoreSettingsForm key={settings.data!.domains.map((d) => `${d.host}${d.is_primary}`).join()} platform initial={settings.data!} save={(data) => adminApi.stores.saveSettings(id, data)} />
        </div>
      ) : <Pending failed={store.failed || settings.failed} onRetry={reload} />}
    </AdminPage>
  );
}

function useAction(onDone: () => void) {
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);
  const run = async (work: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try {
      await work();
      toast(done, "success");
      onDone();
      return true;
    } catch (err) {
      toast(apiError(err), "error");
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, run };
}

function Domains({ store, onChange }: { store: AdminStore; onChange: () => void }) {
  const [host, setHost] = useState("");
  const { busy, run } = useAction(onChange);
  return (
    <Card title="Domínios" hint="Além de cadastrar aqui, adicione o domínio ao projeto na Vercel, aponte o DNS e autorize o endereço no login do Google.">
      <ul className="divide-y divide-border">
        {store.domains.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center gap-3 py-3">
            <a href={`https://${d.host}`} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 truncate font-medium text-foreground underline-offset-4 hover:underline">{d.host}</a>
            {d.is_primary ? <span className="text-sm text-muted-foreground">Principal</span> : (
              <button type="button" disabled={busy} className={ghostButton} onClick={() => run(() => adminApi.domains.update(d.id, { is_primary: true }), "Domínio principal trocado.")}>Tornar principal</button>
            )}
            <button type="button" disabled={busy} className={ghostButton} onClick={() => { if (confirm(`Tirar ${d.host}? Esse endereço deixa de abrir a loja.`)) run(() => adminApi.domains.remove(d.id), "Domínio retirado."); }}>Tirar</button>
          </li>
        ))}
      </ul>
      <form className="mt-3 flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); if (await run(() => adminApi.domains.create({ seller: store.id, host }), "Domínio cadastrado.")) setHost(""); }}>
        <input required aria-label="Novo domínio" placeholder="lojadocliente.com.br" className={`${field} max-w-sm`} value={host} onChange={(e) => setHost(e.target.value)} />
        <button disabled={busy} className={primaryButton}>Adicionar</button>
      </form>
    </Card>
  );
}

function Commission({ store, onChange }: { store: AdminStore; onChange: () => void }) {
  const [rate, setRate] = useState(String(Number((Number(store.commission_rate) * 100).toFixed(2))));
  const { busy, run } = useAction(onChange);
  const status = store.status === "approved" ? "suspended" : "approved";
  return (
    <Card title="Comissão e situação" hint="A comissão nova vale para os próximos pedidos.">
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); run(() => adminApi.stores.update(store.id, { commission_rate: (Number(rate) / 100).toFixed(4) }), "Comissão salva."); }}>
        <div className="w-40"><Field label="Comissão (%)"><input required type="number" min="0" max="99" step="0.01" className={field} value={rate} onChange={(e) => setRate(e.target.value)} /></Field></div>
        <button disabled={busy} className={primaryButton}>Salvar comissão</button>
        <button
          type="button" disabled={busy} className={`${ghostButton} sm:ml-auto`}
          onClick={() => { if (status === "approved" || confirm(`Suspender ${store.store_name}? A loja sai do ar até você ativar de novo.`)) run(() => adminApi.stores.update(store.id, { status }), status === "approved" ? "Loja ativada." : "Loja suspensa."); }}
        >{status === "approved" ? "Ativar loja" : "Suspender loja"}</button>
      </form>
    </Card>
  );
}
