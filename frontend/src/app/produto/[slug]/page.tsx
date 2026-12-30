import { cache } from "react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ProductPage } from "@/components/storefront/ProductPage";
import { jsonLd, plain } from "@/lib/seo";
import { getBaseUrl, getStore, storeFetch } from "@/lib/storeServer";
import type { ProductVariant } from "@/types";

type Props = { params: Promise<{ slug: string }>; searchParams: Promise<{ video?: string }> };

type ProductDetail = {
  slug: string;
  name: string;
  description: string;
  base_price: string;
  promotional_price: string | null;
  category_name: string | null;
  category_slug: string | null;
  avg_rating?: number | null;
  review_count?: number;
  meta_title?: string;
  meta_description?: string;
  images: { image: string; is_primary: boolean }[];
  variants: ProductVariant[];
};

const getProduct = cache((slug: string) => storeFetch<ProductDetail>(`/catalog/products/${encodeURIComponent(slug)}/`));

const photos = (p: ProductDetail) =>
  [...p.images].sort((a, b) => Number(b.is_primary) - Number(a.is_primary)).map((i) => i.image).filter(Boolean);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const product = await getProduct(decodeURIComponent((await params).slug));
  if (!product) return { title: "Produto não encontrado", robots: { index: false } };
  const description = product.meta_description || plain(product.description || "") || product.name;
  const images = photos(product).slice(0, 4);
  const url = `/produto/${product.slug}`;
  return {
    title: product.meta_title || product.name,
    description,
    alternates: { canonical: url },
    openGraph: { type: "website", locale: "pt_BR", title: product.name, description, url, ...(images.length ? { images } : {}) },
    twitter: { card: "summary_large_image", title: product.name, description, ...(images.length ? { images: images.slice(0, 1) } : {}) },
  };
}

function structuredData(product: ProductDetail, base: string, storeName: string) {
  const url = `${base}/produto/${product.slug}`;
  const prices = product.variants.map((v) => Number(v.effective_price)).filter((n) => n > 0);
  if (!prices.length) prices.push(Number(product.promotional_price ?? product.base_price));
  const low = Math.min(...prices);
  const high = Math.max(...prices);
  const offer = {
    url,
    priceCurrency: "BRL",
    availability: `https://schema.org/${product.variants.some((v) => v.stock > 0) ? "InStock" : "OutOfStock"}`,
    itemCondition: "https://schema.org/NewCondition",
    seller: { "@type": "Organization", name: storeName },
  };
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Product",
        name: product.name,
        description: plain(product.description || product.name, 5000),
        image: photos(product),
        url,
        ...(product.category_name ? { category: product.category_name } : {}),
        offers:
          low === high
            ? { "@type": "Offer", price: low.toFixed(2), ...offer }
            : { "@type": "AggregateOffer", lowPrice: low.toFixed(2), highPrice: high.toFixed(2), offerCount: prices.length, ...offer },
        // Nota só quando existe avaliação de verdade.
        ...(product.review_count && product.avg_rating
          ? { aggregateRating: { "@type": "AggregateRating", ratingValue: product.avg_rating, reviewCount: product.review_count } }
          : {}),
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "Início", item: base },
          ...(product.category_slug
            ? [{ "@type": "ListItem", position: 2, name: product.category_name, item: `${base}/?category=${encodeURIComponent(product.category_slug)}` }]
            : []),
          { "@type": "ListItem", position: product.category_slug ? 3 : 2, name: product.name, item: url },
        ],
      },
    ],
  };
}

export default async function Page({ params, searchParams }: Props) {
  // Só 404 da API vira "não encontrado"; API fora do ar vira erro 500, e o Google volta depois.
  const product = await getProduct(decodeURIComponent((await params).slug));
  if (!product) notFound();
  const [{ brand }, base, { video }] = await Promise.all([getStore(), getBaseUrl(), searchParams]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={jsonLd(structuredData(product, base, brand.fullName))} />
      <ProductPage product={product} video={video === "1"} />
    </>
  );
}
