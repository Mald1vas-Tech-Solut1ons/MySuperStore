import type { MetadataRoute } from "next";
import { getBaseUrl } from "@/lib/storeServer";

export default async function robots(): Promise<MetadataRoute.Robots> {
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/admin", "/seller", "/dashboard", "/cart", "/checkout", "/login", "/register", "/api/"] },
    sitemap: `${await getBaseUrl()}/sitemap.xml`,
  };
}
