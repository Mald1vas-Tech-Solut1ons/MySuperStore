"use client";

import { sellerApi } from "@/lib/api";
import { SellerPageShell } from "@/components/seller/SellerPageShell";
import { StoreSettingsForm, type StoreSettings } from "@/components/panel/StoreSettingsForm";
import { Pending } from "@/components/panel/Pending";
import { useLoad } from "@/components/panel/useLoad";

export default function StorefrontSettingsPage() {
  return (
    <SellerPageShell title="Aparência e frete" subtitle="Marca, cores, textos, Google, frete e dados da empresa." allow={["owner"]}>
      <Settings />
    </SellerPageShell>
  );
}

function Settings() {
  const { data, failed, reload } = useLoad<StoreSettings>(() => sellerApi.storefront.get(), []);
  if (!data || failed) return <Pending failed={failed} onRetry={reload} />;
  return <StoreSettingsForm initial={data} save={sellerApi.storefront.update} />;
}
