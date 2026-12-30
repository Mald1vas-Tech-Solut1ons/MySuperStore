import type { MetadataRoute } from "next";
import { getBaseUrl, storeFetch } from "@/lib/storeServer";

type Data = {
  categories: { slug: string }[];
  products: { slug: string; updated_at: string; image: string | null }[];
};

// Um mapa por domínio. API fora do ar vira erro 500 e o Google tenta de novo, em vez de ler um mapa vazio.
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [base, data] = await Promise.all([getBaseUrl(), storeFetch<Data>("/storefront/sitemap/")]);
  const xml = (url: string) => url.replace(/&/g, "&amp;");
  return [
    { url: base, changeFrequency: "daily", priority: 1 },
    ...(data?.categories ?? []).map((c) => ({ url: `${base}/?category=${encodeURIComponent(c.slug)}`, changeFrequency: "weekly" as const })),
    ...(data?.products ?? []).map((p) => ({
      url: `${base}/produto/${p.slug}`,
      lastModified: p.updated_at,
      ...(p.image ? { images: [xml(p.image)] } : {}),
    })),
  ];
}
