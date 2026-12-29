"use client";

import Link from "next/link";
import { ProductModal } from "@/components/ui/ProductModal";
import { ChatWidget } from "./ChatWidget";
import { SiteFooter } from "./SiteFooter";
import { SiteHeader } from "./SiteHeader";
import { WallBackdrop } from "./WallBackdrop";

type Product = { slug: string; name: string; category_name: string | null; category_slug: string | null };

/** Página própria do produto: mesmo conteúdo da janela da vitrine, com endereço e caminho de volta. */
export function ProductPage({ product, video }: { product: Product; video: boolean }) {
  const link = "underline-offset-4 hover:text-atelie-ink hover:underline";
  return (
    <WallBackdrop className="min-h-screen font-atelie text-atelie-ink">
      <SiteHeader />
      <main className="pt-4">
        <nav aria-label="Você está em" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <ol className="flex flex-wrap items-center gap-2 text-sm text-atelie-ink/60">
            <li><Link href="/" className={link}>Início</Link></li>
            {product.category_slug && (
              <>
                <li aria-hidden>/</li>
                <li><Link href={`/?category=${encodeURIComponent(product.category_slug)}`} className={link}>{product.category_name}</Link></li>
              </>
            )}
            <li aria-hidden>/</li>
            <li aria-current="page" className="max-w-[60vw] truncate text-atelie-ink">{product.name}</li>
          </ol>
        </nav>
        <ProductModal key={product.slug} slug={product.slug} initialProduct={product} initialVideo={video} isOpen page onClose={() => {}} />
      </main>
      <SiteFooter />
      <ChatWidget />
    </WallBackdrop>
  );
}
