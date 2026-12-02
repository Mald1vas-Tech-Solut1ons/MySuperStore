"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/store/authStore";

// Admin da PLATAFORMA (suporte Maldivas). Dona/dono e equipe de loja usam /seller/dashboard.
// A API já barra quem não é admin (role=admin + is_staff); aqui só evitamos mostrar a tela.
export default function Layout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { _hydrated, isAuthenticated, user } = useAuthStore();
  const allowed = Boolean(isAuthenticated && user?.is_platform_admin);

  useEffect(() => {
    if (!_hydrated) return;
    if (!isAuthenticated) router.replace("/login?next=/admin");
    else if (!user?.is_platform_admin) router.replace(user?.store_role ? "/seller/dashboard" : "/");
  }, [_hydrated, isAuthenticated, user, router]);

  // Área interna: mantém o tema escuro de ferramenta, isolado do tema claro da loja.
  return <div className="dark min-h-screen bg-background text-foreground">{allowed ? children : null}</div>;
}
