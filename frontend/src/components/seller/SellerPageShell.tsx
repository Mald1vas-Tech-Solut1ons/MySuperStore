"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Lock } from "lucide-react";
import { Header } from "@/components/Header";
import { useAuthStore } from "@/store/authStore";

export type StoreRole = "owner" | "manager" | "editor";

export const ROLE_LABEL: Record<StoreRole, string> = {
  owner: "Dona(o)",
  manager: "Gerente",
  editor: "Editor(a)",
};

/** Moldura das telas internas do painel: volta, título e trava por papel. */
export function SellerPageShell({
  title,
  subtitle,
  allow,
  children,
}: {
  title: string;
  subtitle?: string;
  allow: StoreRole[];
  children: ReactNode;
}) {
  const router = useRouter();
  const { isAuthenticated, user, _hydrated } = useAuthStore();

  useEffect(() => {
    if (_hydrated && !isAuthenticated) router.push("/login");
  }, [_hydrated, isAuthenticated, router]);

  const role = (user?.store_role ?? null) as StoreRole | null;
  const allowed = role !== null && allow.includes(role);

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <Header />
      <main className="flex-grow max-w-5xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <button
          onClick={() => router.push("/seller/dashboard")}
          className="flex items-center gap-2 text-sm font-semibold text-muted-foreground hover:text-primary mb-6 transition-colors"
        >
          <ArrowLeft className="h-4 w-4" /> Voltar ao painel
        </button>
        <div className="mb-6">
          <h1 className="text-2xl font-display font-bold">{title}</h1>
          {subtitle && <p className="text-sm text-muted-foreground mt-1">{subtitle}</p>}
          {user?.store_name && role && (
            <p className="text-xs text-muted-foreground mt-2">
              {user.store_name} · você é <strong>{ROLE_LABEL[role]}</strong>
            </p>
          )}
        </div>
        {!_hydrated ? null : allowed ? (
          children
        ) : (
          <div className="p-8 rounded-2xl border border-border/40 bg-card/40 text-center space-y-2">
            <Lock className="h-6 w-6 mx-auto text-muted-foreground" />
            <p className="font-semibold">Seu papel na loja não dá acesso a esta área.</p>
            <p className="text-sm text-muted-foreground">Peça para a dona/dono da loja ajustar seu acesso em Equipe.</p>
          </div>
        )}
      </main>
    </div>
  );
}

/** Extrai a primeira mensagem de erro legível de uma resposta do DRF. */
export function apiError(err: unknown, fallback = "Não foi possível salvar. Tente de novo."): string {
  const data = (err as { response?: { data?: unknown } })?.response?.data;
  if (!data) return fallback;
  if (typeof data === "string") return fallback;
  if (Array.isArray(data)) return String(data[0] ?? fallback);
  const obj = data as Record<string, unknown>;
  if (typeof obj.detail === "string") return obj.detail;
  for (const v of Object.values(obj)) {
    if (Array.isArray(v) && v.length) return String(v[0]);
    if (typeof v === "string") return v;
  }
  return fallback;
}

export function rows<T>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[];
  const r = (data as { results?: T[] })?.results;
  return Array.isArray(r) ? r : [];
}
