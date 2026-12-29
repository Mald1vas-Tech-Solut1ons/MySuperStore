import type { Metadata } from "next";
import { PlatformPrivacy } from "@/components/legal/PlatformPrivacy";
import { StorePrivacy } from "@/components/legal/StoreLegal";
import { getStore } from "@/lib/storeServer";

export const metadata: Metadata = { title: "Política de privacidade", alternates: { canonical: "/privacy" } };

// Site de uma loja só tem o texto da loja; o do marketplace fala de lojistas e repasses.
export default async function Page() {
  return (await getStore()).single ? <StorePrivacy /> : <PlatformPrivacy />;
}
