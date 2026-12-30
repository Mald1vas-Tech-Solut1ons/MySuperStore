import { Suspense } from "react";
import type { Metadata } from "next";
import { Storefront, type StorefrontData } from "@/components/storefront/Storefront";
import { jsonLd } from "@/lib/seo";
import { getBaseUrl, getStore, storeFetch } from "@/lib/storeServer";
import type { HomeBanner, PublicStore, StoreCategory, StoreProduct } from "@/lib/storefront";

type Params = Record<string, string | string[] | undefined>;
type Props = { searchParams: Promise<Params> };

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) || null;

async function rows<T>(path: string): Promise<T[]> {
  const data = await storeFetch<T[] | { results?: T[] }>(path);
  return Array.isArray(data) ? data : data?.results ?? [];
}

// API fora do ar: a página abre mesmo assim e o navegador tenta de novo sozinho.
async function load(category: string | null, search: string | null, loja: string | null): Promise<StorefrontData | null> {
  const filter = new URLSearchParams({ page_size: "24" });
  if (category) filter.set("category", category);
  if (search) filter.set("search", search);
  if (loja) filter.set("seller", loja);
  try {
    const [stores, banners, categories, products, allProducts] = await Promise.all([
      rows<PublicStore>("/sellers/?featured=1"),
      rows<HomeBanner>("/catalog/banners/"),
      rows<StoreCategory>("/catalog/categories/"),
      rows<StoreProduct>(`/catalog/products/?${filter}`),
      rows<StoreProduct>("/catalog/products/?page_size=100"),
    ]);
    return { stores, banners: banners.filter((b) => b.image), categories, products, allProducts };
  } catch (error) {
    console.error("Vitrine sem dados no servidor", error);
    return null;
  }
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const params = await searchParams;
  const product = one(params.product);
  const category = one(params.category);
  // O mesmo produto abre por cima da vitrine e na página própria: para o Google vale a página.
  if (product) return { alternates: { canonical: `/produto/${encodeURIComponent(product)}` } };
  if (one(params.search) || one(params.loja)) return { robots: { index: false, follow: true }, alternates: { canonical: "/" } };
  if (!category) return { alternates: { canonical: "/" } };
  const { brand } = await getStore();
  const name = await rows<StoreCategory>("/catalog/categories/")
    .then((list) => list.find((c) => c.slug === category)?.name)
    .catch(() => undefined);
  // Categoria inventada na URL não vira página no Google.
  if (!name) return { robots: { index: false, follow: true } };
  return {
    title: name,
    description: `${name} na ${brand.fullName}. ${brand.meta.shortDescription}`.slice(0, 160),
    alternates: { canonical: `/?category=${encodeURIComponent(category)}` },
  };
}

export default async function HomePage({ searchParams }: Props) {
  const params = await searchParams;
  const category = one(params.category);
  const search = one(params.search);
  const loja = one(params.loja);
  const [initial, { brand }, base] = await Promise.all([load(category, search, loja), getStore(), getBaseUrl()]);
  const logo = brand.images.logo || (brand.handmade ? `${base}/icon-512x512.png` : "");

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={jsonLd({
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "OnlineStore",
              "@id": `${base}/#loja`,
              name: brand.fullName,
              url: base,
              description: brand.meta.description,
              ...(logo ? { logo } : {}),
              ...(brand.instagram ? { sameAs: [`https://www.instagram.com/${brand.instagram}`] } : {}),
              ...(brand.whatsapp ? { contactPoint: { "@type": "ContactPoint", telephone: `+${brand.whatsapp}`, contactType: "customer service", availableLanguage: "pt-BR" } } : {}),
            },
            { "@type": "WebSite", name: brand.fullName, url: base, inLanguage: "pt-BR", publisher: { "@id": `${base}/#loja` } },
          ],
        })}
      />
      <Suspense fallback={<div className="min-h-screen bg-atelie-wall" />}>
        <Storefront initial={initial} />
      </Suspense>
    </>
  );
}
