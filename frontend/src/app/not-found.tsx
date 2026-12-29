import Link from "next/link";
import { SiteHeader } from "@/components/storefront/SiteHeader";
import { SiteFooter } from "@/components/storefront/SiteFooter";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col bg-atelie-wall font-atelie text-atelie-ink">
      <SiteHeader />
      <main className="mx-auto flex max-w-xl flex-grow flex-col items-center justify-center px-6 py-24 text-center">
        <h1 className="font-serif text-4xl sm:text-5xl">Não encontramos esta página</h1>
        <p className="mt-4 text-atelie-ink/70">O produto pode ter saído do ar ou o endereço mudou.</p>
        <Link href="/" className="mt-8 inline-flex h-12 items-center rounded-full bg-atelie-ink px-6 text-sm font-medium text-atelie-cream transition-colors hover:bg-atelie-clay">
          Ver todos os produtos
        </Link>
      </main>
      <SiteFooter />
    </div>
  );
}
