// Só no servidor: descobre a loja pelo domínio da visita e busca os dados públicos dela.
import "server-only";
import { cache } from "react";
import { headers } from "next/headers";
import { buildStore, unknownStore, type ApiStore, type StoreInfo } from "@/config/store";

const API_URL = process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
const REVALIDATE = 60;

export const getHost = cache(async (): Promise<string> => {
  const h = await headers();
  return (h.get("x-forwarded-host") ?? h.get("host") ?? "localhost").split(",")[0].trim().toLowerCase();
});

/** GET na API em nome do domínio atual. null = 404; qualquer outra falha é erro. */
export async function storeFetch<T>(path: string): Promise<T | null> {
  const host = await getHost();
  // O domínio vai na URL só para cada loja ter o próprio cache.
  const url = `${API_URL}${path}${path.includes("?") ? "&" : "?"}_host=${encodeURIComponent(host)}`;
  const res = await fetch(url, {
    headers: { "X-Store-Host": host },
    next: { revalidate: REVALIDATE },
    signal: AbortSignal.timeout(8000),
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API respondeu ${res.status} em ${path}`);
  return (await res.json()) as T;
}

const isOwnHost = (host: string) =>
  /^(localhost|127\.0\.0\.1)(:|$)/.test(host) || host.endsWith(".vercel.app") || host === process.env.NEXT_PUBLIC_SITE_HOST;

export const getStore = cache(async (): Promise<StoreInfo> => {
  try {
    const data = await storeFetch<{ store: ApiStore | null }>("/storefront/config/");
    return buildStore(data?.store ?? null);
  } catch (error) {
    console.error("Configuração da loja indisponível", error);
    const host = await getHost();
    return isOwnHost(host) ? buildStore(null) : unknownStore(host);
  }
});

/** "https://loja.com.br", sem barra no fim: o domínio principal da loja ou o da visita. */
export const getBaseUrl = cache(async (): Promise<string> => {
  const store = await getStore();
  if (store.url) return store.url;
  const host = await getHost();
  return `${host.startsWith("localhost") || host.startsWith("127.") ? "http" : "https"}://${host}`;
});
