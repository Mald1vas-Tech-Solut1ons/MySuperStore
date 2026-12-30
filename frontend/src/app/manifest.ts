import type { MetadataRoute } from "next";
import { letterIcon } from "@/config/store";
import { getStore } from "@/lib/storeServer";

// Aplicativo instalado no celular com o nome, a cor e o ícone da loja do domínio.
export default async function manifest(): Promise<MetadataRoute.Manifest> {
  const { brand, slug, themeColor } = await getStore();
  const own = brand.images.favicon || brand.images.logo;
  const icons: MetadataRoute.Manifest["icons"] = own
    ? [{ src: own, sizes: "any", purpose: "any" }]
    : slug && !brand.handmade
      ? [{ src: letterIcon(brand.name, "#2A211B"), sizes: "any", type: "image/svg+xml", purpose: "any" }]
      : [
          { src: "/icon-192x192.png", sizes: "192x192", type: "image/png", purpose: "any" },
          { src: "/icon-512x512.png", sizes: "512x512", type: "image/png", purpose: "any" },
          { src: "/icon-512x512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ];
  return {
    id: "/",
    name: brand.fullName,
    short_name: brand.name,
    description: brand.meta.shortDescription,
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    lang: "pt-BR",
    background_color: themeColor,
    theme_color: themeColor,
    icons,
  };
}
