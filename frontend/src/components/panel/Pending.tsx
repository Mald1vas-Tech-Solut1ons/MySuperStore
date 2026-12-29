"use client";

import { Loader2 } from "lucide-react";
import { ghostButton } from "./ui";

export function Pending({ failed, onRetry }: { failed: boolean; onRetry: () => void }) {
  if (!failed) return <Loader2 aria-label="Carregando" className="mx-auto my-16 h-8 w-8 animate-spin text-primary" />;
  return (
    <div role="alert" className="rounded-2xl border border-border bg-card p-8 text-center">
      <p className="font-semibold text-foreground">Não foi possível carregar.</p>
      <button type="button" onClick={onRetry} className={`${ghostButton} mt-4`}>Tentar de novo</button>
    </div>
  );
}
