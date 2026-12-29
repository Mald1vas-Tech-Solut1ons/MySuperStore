// Movimento da vitrine para o painel da loja: sem cookie, sem IP guardado e sem dado pessoal.
// A visita é um código sorteado que vive só enquanto a aba está aberta.
import { api } from "@/lib/api";

export type StoreEvent = "visit" | "product_view" | "add_to_cart" | "checkout";
const KEY = "store_visit";

type Visit = { id: string; referrer: string; utm_source: string; utm_campaign: string };

function currentVisit(): Visit {
  const saved = sessionStorage.getItem(KEY);
  if (saved) return JSON.parse(saved) as Visit;
  const params = new URLSearchParams(window.location.search);
  const id = crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  const visit: Visit = {
    id,
    referrer: document.referrer,
    utm_source: params.get("utm_source") ?? (params.has("gclid") ? "google" : params.has("fbclid") ? "facebook" : ""),
    utm_campaign: params.get("utm_campaign") ?? "",
  };
  sessionStorage.setItem(KEY, JSON.stringify(visit));
  return visit;
}

/** Nunca atrapalha a compra: qualquer falha aqui é ignorada. */
export function trackEvent(kind: StoreEvent, product?: string) {
  try {
    const { id, ...origin } = currentVisit();
    api.post("/storefront/event/", { kind, visit: id, ...(product ? { product } : {}), ...origin }).catch(() => {});
  } catch {
    /* navegador sem armazenamento: a visita só não é contada */
  }
}
