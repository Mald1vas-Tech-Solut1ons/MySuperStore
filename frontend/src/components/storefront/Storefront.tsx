"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ProductModal } from "@/components/ui/ProductModal";
import { SiteHeader } from "@/components/storefront/SiteHeader";
import { SiteFooter } from "@/components/storefront/SiteFooter";
import { WallBackdrop } from "@/components/storefront/WallBackdrop";
import { HomeHero } from "@/components/storefront/HomeHero";
import { Marquee, TrustBar } from "@/components/storefront/HomeBits";
import { CategoryRail } from "@/components/storefront/CategoryRail";
import { ProductGrid } from "@/components/storefront/ProductGrid";
import { AtelierVideo } from "@/components/storefront/AtelierVideo";
import { CustomOrder } from "@/components/storefront/CustomOrder";
import { StoresStrip } from "@/components/storefront/StoresStrip";
import { ChatWidget } from "@/components/storefront/ChatWidget";
import { useStore } from "@/components/StoreProvider";
import {
  type HomeBanner,
  type PublicStore,
  type StoreCategory,
  type StoreProduct,
  fetchCategories,
  fetchFeaturedStores,
  fetchHomeBanners,
  fetchProducts,
} from "@/lib/storefront";

/** O que o servidor já buscou: a página chega pronta para o visitante e para o Google. */
export type StorefrontData = {
  stores: PublicStore[];
  banners: HomeBanner[];
  categories: StoreCategory[];
  products: StoreProduct[];
  allProducts: StoreProduct[];
};

export function Storefront({ initial }: { initial: StorefrontData | null }) {
  const { brand, single: isSingleStore, catalogOnly } = useStore();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const category = params.get("category");
  const search = params.get("search");
  const loja = params.get("loja");
  const productSlug = params.get("product");
  const browsing = Boolean(category || search || loja);

  const [stores, setStores] = useState<PublicStore[]>(initial?.stores ?? []);
  const [banners, setBanners] = useState<HomeBanner[]>(initial?.banners ?? []);
  const [categories, setCategories] = useState<StoreCategory[]>(initial?.categories ?? []);
  const [products, setProducts] = useState<StoreProduct[]>(initial?.products ?? []);
  const [loading, setLoading] = useState(!initial);
  // A primeira tela já veio do servidor: atualiza por trás, sem trocar por esqueleto.
  const quiet = useRef(Boolean(initial));
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [allProducts, setAllProducts] = useState<StoreProduct[]>(initial?.allProducts ?? []);

  // Lojas em destaque e categorias: uma vez por visita.
  useEffect(() => {
    fetchFeaturedStores().then(setStores).catch(() => {});
    fetchHomeBanners().then(setBanners).catch(() => {});
    fetchCategories().then(setCategories).catch(() => {});
    fetchProducts({ page_size: 100 }).then(setAllProducts).catch(() => {});
  }, [retry]);

  // Produtos: refaz a busca quando filtro/busca mudam.
  useEffect(() => {
    let alive = true;
    const silent = quiet.current;
    if (!silent) setLoading(true);
    setFailed(false);
    fetchProducts({ ...(category ? { category } : {}), ...(search ? { search } : {}), ...(loja ? { seller: loja } : {}) })
      .then((rows) => {
        if (!alive) return;
        quiet.current = false;
        setProducts(rows);
      })
      .catch(() => {
        if (!alive || silent) return;
        setFailed(true);
        // Instabilidade passageira (ex.: deploy): tenta de novo sozinho.
        setTimeout(() => alive && setRetry((n) => n + 1), 4000);
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [category, search, loja, retry]);

  const featured = stores[0] ?? null;

  // Só mostra categorias que têm peças — com uma loja artesanal, menos é mais.
  const usedCategories = useMemo(() => {
    const used = new Set(allProducts.map((p) => p.category_slug).filter(Boolean));
    const list = categories.filter((c) => used.has(c.slug));
    return browsing && category && !list.some((c) => c.slug === category)
      ? [...list, categories.find((c) => c.slug === category) ?? { id: category, slug: category, name: category, image: null }]
      : list;
  }, [categories, allProducts, browsing, category]);

  const setParam = useCallback(
    (key: string, value: string | null) => {
      const next = new URLSearchParams(params.toString());
      if (value) next.set(key, value);
      else next.delete(key);
      const qs = next.toString();
      router.push(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  // Fecha o modal e limpa o ?video=1 junto, para a próxima peça não abrir no vídeo.
  const closeProduct = useCallback(() => {
    const next = new URLSearchParams(params.toString());
    next.delete("product");
    next.delete("video");
    const qs = next.toString();
    router.push(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [params, pathname, router]);

  const lojaName = loja ? stores.find((s) => s.slug === loja)?.store_name ?? allProducts.find((p) => p.seller_slug === loja)?.seller_name : null;
  const collection = brand.handmade ? "A coleção" : "Produtos";
  const gridTitle = lojaName ? `${brand.handmade ? "Peças" : "Produtos"} de ${lojaName}` : search ? `Resultados para “${search}”` : category ? usedCategories.find((c) => c.slug === category)?.name ?? collection : collection;

  return (
    <WallBackdrop className="min-h-screen font-atelie text-atelie-ink">
      <SiteHeader transparentOnTop={!browsing} />

      <main>
        {!browsing && <HomeHero products={products} banners={banners} onOpen={(slug) => setParam("product", slug)} />}
        {!browsing && brand.marquee.length > 0 && <Marquee items={brand.marquee} />}

        <div className={browsing ? "pt-6" : ""}>
          <CategoryRail
            categories={usedCategories}
            active={category}
            onSelect={(slug) => {
              setParam("category", slug);
              document.getElementById("colecao")?.scrollIntoView({ behavior: "smooth" });
            }}
          />
          <ProductGrid
            products={products}
            loading={loading}
            onOpen={(slug) => setParam("product", slug)}
            title={gridTitle}
            empty={
              failed ? (
                <div className="rounded-3xl bg-white/50 p-10 text-center ring-1 ring-black/5">
                  <h3 className="font-serif text-3xl text-atelie-ink">Estamos recarregando a página</h3>
                  <p className="mx-auto mt-3 max-w-md text-[15px] text-atelie-ink/60">Houve uma instabilidade rápida. Tentando de novo…</p>
                  <button type="button" onClick={() => setRetry((n) => n + 1)} className="mt-6 h-11 rounded-full bg-atelie-ink px-6 text-sm text-atelie-cream">Tentar agora</button>
                </div>
              ) : category && !search && !loja ? (
                // Categoria sem peças (ainda): em vez de um beco sem saída, leva à coleção inteira.
                <div className="rounded-3xl bg-white/50 p-10 text-center ring-1 ring-black/5">
                  <h3 className="font-serif text-3xl text-atelie-ink">{brand.handmade ? "Novas peças chegando" : "Novos produtos chegando"}</h3>
                  <p className="mx-auto mt-3 max-w-md text-[15px] leading-relaxed text-atelie-ink/60">
                    {brand.handmade
                      ? `Ainda não temos peças em ${gridTitle}. Estamos preparando as próximas criações.`
                      : `Ainda não temos produtos em ${gridTitle}.`}
                  </p>
                  <button type="button" onClick={() => setParam("category", null)} className="mt-6 h-11 rounded-full bg-atelie-ink px-6 text-sm text-atelie-cream transition-colors hover:bg-atelie-clay">
                    {brand.handmade ? "Ver toda a coleção" : "Ver todos os produtos"}
                  </button>
                </div>
              ) : undefined
            }
            subtitle={browsing ? undefined : brand.collectionSubtitle}
          />
        </div>

        {!browsing && (
          <>
            <AtelierVideo videoUrl={featured?.video_url} fileUrl={featured?.presentation_video_url} />
            {brand.customOrder.enabled && <CustomOrder />}
            {!catalogOnly && <TrustBar />}
            {/* Loja própria: sem vitrine de outras lojas. */}
            {!isSingleStore && <StoresStrip stores={stores} />}
          </>
        )}
      </main>

      <SiteFooter />

      <ChatWidget />

      {productSlug && (
        <ProductModal slug={productSlug} isOpen initialVideo={params.get("video") === "1"} onClose={closeProduct} />
      )}
    </WallBackdrop>
  );
}
