// Junta o que a API diz sobre a loja do domínio (backend/apps/stores) com os padrões do site.
import { envBrand, type Brand } from "./brand";
import { paletteCss, themeColor, type Palette } from "./palette";
import { isSingleStore } from "./storeMode";

type Deep<T> = { [K in keyof T]?: T[K] extends unknown[] ? T[K] : T[K] extends object ? Deep<T[K]> : T[K] };

/** Resposta de /storefront/config/. */
export type ApiStore = {
  slug: string;
  name: string;
  exclusive: boolean;
  catalog_only: boolean;
  brand: Deep<Brand>;
  palette: Palette;
  logo: string | null;
  description: string;
  url: string | null;
  free_shipping_min: string | null;
  categories: { name: string; slug: string }[];
};

export type StoreInfo = {
  slug: string | null;
  /** Site de uma loja só: sem cadastro de lojistas, "vendido por" nem outras lojas à vista. */
  single: boolean;
  /** Loja que só divulga: sem sacola, o cliente fala pelo WhatsApp. */
  catalogOnly: boolean;
  brand: Brand;
  css: string;
  themeColor: string;
  /** Endereço oficial, para o Google não ver a mesma loja em dois domínios. */
  url: string | null;
};

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

// Campo vazio no painel volta ao padrão, então só o preenchido sobrescreve.
function merge<T>(base: T, over: unknown): T {
  if (!isObject(over) || !isObject(base)) return base;
  const out: Record<string, unknown> = { ...base };
  for (const [key, value] of Object.entries(over)) {
    if (value === null || value === undefined || value === "" || (Array.isArray(value) && !value.length)) continue;
    out[key] = isObject(value) && isObject(out[key]) ? merge(out[key], value) : value;
  }
  return out as T;
}

/** Marca de uma loja nova, antes de ela escrever qualquer texto: nada de macramê e nada inventado. */
function neutralBrand(store: Pick<ApiStore, "name" | "description" | "logo" | "categories" | "free_shipping_min">): Brand {
  const { name } = store;
  const about = store.description.trim();
  const freeFrom = Number(store.free_shipping_min);
  return {
    handmade: false,
    name,
    fullName: name,
    tagline: about.slice(0, 140),
    segment: "",
    shopNoun: "loja",
    location: "",
    shipping: "",
    announcement: freeFrom > 0 ? `Frete grátis acima de ${freeFrom.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}` : "",
    whatsapp: "",
    instagram: "",
    meta: { title: name, description: about.slice(0, 300) || `Conheça os produtos da ${name} e compre online.`, shortDescription: about.slice(0, 140) || name },
    hero: { eyebrow: "", title: name, titleEmphasis: "", subtitle: about.slice(0, 200) },
    marquee: [],
    collectionSubtitle: "",
    nav: store.categories.map((c) => ({ label: c.name, href: `/?category=${encodeURIComponent(c.slug)}` })),
    search: { placeholder: "O que você procura?", suggestions: store.categories.slice(0, 5).map((c) => c.name) },
    chat: {
      greeting: `Oi! Sou a assistente virtual da ${name}. Posso ajudar com produtos, preços e entrega.`,
      chips: ["Quais produtos estão disponíveis?", "Quanto custa o frete?", "Quais são as formas de pagamento?"],
    },
    video: { eyebrow: "Conheça", title: "Por dentro", titleEmphasis: "da loja", text: about, caption: `Vídeo da ${name}`, steps: [], films: [] },
    customOrder: { enabled: false, text: "Conte o que você precisa e a gente responde com as opções e o prazo." },
    images: { hero: "", heroAlt: name, lookbook: [], detail: "", detailAlt: name, ogAlt: name, logo: store.logo ?? "", favicon: "" },
    legal: { name: "", document: "", address: "", email: "" },
    credit: envBrand.credit,
  };
}

export function buildStore(store: ApiStore | null): StoreInfo {
  if (!store) {
    return {
      slug: null, single: isSingleStore, catalogOnly: false, brand: envBrand, css: paletteCss(), themeColor: themeColor(), url: null,
    };
  }
  const base = store.exclusive ? neutralBrand(store) : envBrand;
  const brand = merge(base, store.brand);
  // Título e descrição do Google acompanham o nome e a frase da loja, se ela não escreveu os próprios.
  if (store.exclusive) {
    if (!store.brand.meta?.title) brand.meta = { ...brand.meta, title: [brand.fullName, brand.tagline].filter(Boolean).join(" — ").slice(0, 70) };
    if (!store.brand.hero?.title && brand.tagline) brand.hero = { ...brand.hero, title: brand.tagline };
  }
  return {
    slug: store.slug,
    single: true,
    catalogOnly: store.catalog_only,
    brand,
    css: paletteCss(store.palette),
    themeColor: themeColor(store.palette),
    url: store.url,
  };
}

/** A API não respondeu e o domínio não é o deste site: página neutra, nunca a marca de outra loja. */
export const unknownStore = (host: string): StoreInfo => ({
  ...buildStore(null),
  single: true,
  brand: neutralBrand({ name: host, description: "", logo: null, categories: [], free_shipping_min: null }),
});

// Ícone de loja nova sem logotipo próprio: a inicial do nome na cor da loja.
export function letterIcon(name: string, color: string) {
  const letter = (Array.from(name.trim())[0] ?? "L").toUpperCase().replace(/[<>&"']/g, "");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="${color}"/><text x="32" y="44" font-family="Arial,sans-serif" font-size="36" font-weight="700" text-anchor="middle" fill="#fff">${letter}</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
