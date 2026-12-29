"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { trackEvent } from "@/lib/track";

// Quem está trabalhando no painel não é visita.
const INTERNAL = ["/seller", "/admin", "/login", "/register", "/redefinir-senha", "/verificar-email"];

export function VisitTracker() {
  const pathname = usePathname();
  const internal = INTERNAL.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  useEffect(() => {
    if (internal) return;
    trackEvent("visit");
    if (pathname === "/checkout") trackEvent("checkout");
  }, [internal, pathname]);
  return null;
}
