import type { Metadata } from "next";
import { PlatformTerms } from "@/components/legal/PlatformTerms";
import { StoreTerms } from "@/components/legal/StoreLegal";
import { getStore } from "@/lib/storeServer";

export const metadata: Metadata = { title: "Termos de uso, trocas e devoluções", alternates: { canonical: "/terms" } };

// Site de uma loja só tem o texto da loja; o do marketplace fala de lojistas e repasses.
export default async function Page() {
  return (await getStore()).single ? <StoreTerms /> : <PlatformTerms />;
}
