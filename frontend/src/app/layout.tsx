import type { Metadata, Viewport } from "next";
import { DM_Sans, Fraunces, Inter, Sora, Space_Mono } from "next/font/google";
import { ThemeProvider } from "next-themes";
import "./globals.css";
import { StoreProvider } from "@/components/StoreProvider";
import { VisitTracker } from "@/components/VisitTracker";
import { letterIcon } from "@/config/store";
import { getBaseUrl, getStore } from "@/lib/storeServer";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

// Fraunces + DM Sans — tipografia da vitrine artesanal (home do Ateliê)
const fraunces = Fraunces({ subsets: ["latin"], variable: "--font-fraunces", display: "swap", axes: ["SOFT", "opsz"] });
const dmSans = DM_Sans({ subsets: ["latin"], variable: "--font-dmsans", display: "swap" });

// Sora — fonte display da marca Saturno (títulos, wordmark)
const sora = Sora({
  subsets: ["latin"],
  variable: "--font-sora",
  weight: ["400", "500", "600", "700", "800"],
  display: "swap",
});

// Space Mono — fonte técnica/labels da marca
const spaceMono = Space_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  weight: ["400", "700"],
  display: "swap",
});

export async function generateMetadata(): Promise<Metadata> {
  const { brand, slug } = await getStore();
  const image = brand.images.hero || brand.images.logo;
  const icon = brand.images.favicon || brand.images.logo;
  return {
    metadataBase: new URL(await getBaseUrl()),
    title: { default: brand.meta.title, template: `%s | ${brand.name}` },
    description: brand.meta.description,
    // Ícones — o apple-touch-icon é obrigatório para o iOS instalar o PWA na tela de início.
    icons: icon
      ? { icon, apple: icon }
      : slug && !brand.handmade
        ? { icon: letterIcon(brand.name, "#2A211B") }
        : {
            icon: [
              { url: "/icon.svg", type: "image/svg+xml" },
              { url: "/icon-192x192.png", sizes: "192x192", type: "image/png" },
              { url: "/icon-512x512.png", sizes: "512x512", type: "image/png" },
            ],
            apple: [{ url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
          },
    // Faz o Safari/iOS tratar o site como um app standalone (pré-requisito do Web Push no iOS).
    appleWebApp: { capable: true, statusBarStyle: "black-translucent", title: brand.name },
    openGraph: {
      type: "website",
      locale: "pt_BR",
      siteName: brand.fullName,
      ...(image ? { images: [{ url: image, alt: brand.images.ogAlt }] } : {}),
    },
    twitter: {
      card: image ? "summary_large_image" : "summary",
      title: brand.fullName,
      description: brand.meta.shortDescription,
      ...(image ? { images: [image] } : {}),
    },
  };
}

export async function generateViewport(): Promise<Viewport> {
  return { themeColor: (await getStore()).themeColor, width: "device-width", initialScale: 1, viewportFit: "cover" };
}

import { ToastProvider } from "@/components/ui/Toast";
import { GoogleOAuthProvider } from "@react-oauth/google";
import { AuthProvider } from "@/components/AuthProvider";
import { PWARegistry } from "@/components/PWARegistry";
import { NotificationOptIn } from "@/components/NotificationOptIn";

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const store = await getStore();
  return (
    <html lang="pt-BR" suppressHydrationWarning>
      {/* Cores da loja (vazio = paleta padrão do globals.css). Só passam cores #rrggbb conferidas. */}
      {store.css ? (
        <head>
          <style id="brand-palette" dangerouslySetInnerHTML={{ __html: store.css }} />
        </head>
      ) : null}
      <body className={`${inter.variable} ${sora.variable} ${spaceMono.variable} ${fraunces.variable} ${dmSans.variable} font-sans antialiased`}>
        <ThemeProvider
          attribute="class"
          defaultTheme="light"
          forcedTheme="light"
          disableTransitionOnChange
        >
          <GoogleOAuthProvider clientId={process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "1019190620170-a86680qpdbrjgu1vk31st0lts4ju3cm5.apps.googleusercontent.com"}>
            <ToastProvider>
              <AuthProvider>
                <StoreProvider store={store}>
                  <div>{children}</div>
                  <VisitTracker />
                </StoreProvider>
                <PWARegistry />
                <NotificationOptIn />
              </AuthProvider>
            </ToastProvider>
          </GoogleOAuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
