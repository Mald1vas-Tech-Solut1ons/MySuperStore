"use client";

import { useEffect, useState } from "react";
import { Loader2, Trash2, UserPlus } from "lucide-react";
import { sellerApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { useAuthStore } from "@/store/authStore";
import { ROLE_LABEL, SellerPageShell, type StoreRole, apiError, rows } from "@/components/seller/SellerPageShell";

type Member = { id: string; email: string; name: string; role: StoreRole; is_you: boolean; created_at: string };

const ROLE_HELP: Record<StoreRole, string> = {
  owner: "Tudo, inclusive dados da loja, recebimento e equipe.",
  manager: "Produtos, pedidos, devoluções, banners, cupons, mensagens e relatórios.",
  editor: "Produtos e banners.",
};

export default function SellerTeamPage() {
  return (
    <SellerPageShell
      title="Equipe da loja"
      subtitle="Cada pessoa entra com o próprio e-mail e senha. Nunca compartilhe senha."
      allow={["owner", "manager", "editor"]}
    >
      <TeamManager />
    </SellerPageShell>
  );
}

function TeamManager() {
  const { toast } = useToast();
  const isOwner = useAuthStore((s) => s.user?.store_role === "owner");
  const [items, setItems] = useState<Member[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"manager" | "editor">("manager");

  const load = () =>
    sellerApi.members
      .list()
      .then(({ data }) => setItems(rows<Member>(data)))
      .catch(() => toast("Não foi possível carregar a equipe.", "error"))
      .finally(() => setLoading(false));

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await sellerApi.members.add(email.trim(), role);
      setEmail("");
      toast("Pessoa adicionada à equipe.", "success");
      load();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const changeRole = async (m: Member, r: "manager" | "editor") => {
    try {
      await sellerApi.members.update(m.id, r);
      load();
    } catch (err) {
      toast(apiError(err), "error");
    }
  };

  const remove = async (m: Member) => {
    if (!confirm(`Tirar ${m.email} da equipe? A pessoa perde o acesso ao painel na hora.`)) return;
    try {
      await sellerApi.members.remove(m.id);
      toast("Acesso removido.", "success");
      load();
    } catch (err) {
      toast(apiError(err), "error");
    }
  };

  const field = "rounded-xl bg-background border border-border/60 px-3 py-2 text-sm focus:outline-none focus:border-primary";

  return (
    <div className="space-y-8">
      {isOwner && (
        <form onSubmit={add} className="p-5 rounded-2xl border border-border/40 bg-card/40 space-y-3">
          <h2 className="font-bold">Adicionar pessoa</h2>
          <p className="text-xs text-muted-foreground">A pessoa precisa ter uma conta na loja com este e-mail.</p>
          <div className="flex flex-col sm:flex-row gap-3">
            <input required type="email" placeholder="email@exemplo.com" className={`${field} flex-1`}
              value={email} onChange={(e) => setEmail(e.target.value)} />
            <select className={field} value={role} onChange={(e) => setRole(e.target.value as "manager" | "editor")}>
              <option value="manager">Gerente</option>
              <option value="editor">Editor(a)</option>
            </select>
            <button disabled={saving} className="px-5 py-2 rounded-xl bg-primary text-primary-foreground font-bold text-sm disabled:opacity-50 flex items-center justify-center gap-2">
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />} Adicionar
            </button>
          </div>
          <p className="text-xs text-muted-foreground">{ROLE_HELP[role]}</p>
        </form>
      )}

      <section className="space-y-3">
        <h2 className="font-bold">Quem tem acesso</h2>
        {loading ? (
          <Loader2 className="h-6 w-6 animate-spin text-primary" />
        ) : (
          items.map((m) => (
            <div key={m.id} className="flex flex-wrap gap-3 items-center p-4 rounded-2xl border border-border/40 bg-card/40">
              <div className="flex-1 min-w-[12rem]">
                <p className="font-semibold">{m.name || m.email} {m.is_you && <span className="text-xs text-muted-foreground">(você)</span>}</p>
                <p className="text-xs text-muted-foreground">{m.email}</p>
                <p className="text-xs text-muted-foreground mt-1">{ROLE_HELP[m.role]}</p>
              </div>
              {isOwner && m.role !== "owner" ? (
                <>
                  <select className={field} value={m.role} onChange={(e) => changeRole(m, e.target.value as "manager" | "editor")}>
                    <option value="manager">Gerente</option>
                    <option value="editor">Editor(a)</option>
                  </select>
                  <button type="button" onClick={() => remove(m)} aria-label={`Remover ${m.email}`} className="p-2 rounded-lg hover:bg-white/5">
                    <Trash2 className="h-4 w-4 text-rose-500" />
                  </button>
                </>
              ) : (
                <span className="text-xs font-semibold px-3 py-1 rounded-full bg-primary/10 text-primary">{ROLE_LABEL[m.role]}</span>
              )}
            </div>
          ))
        )}
      </section>
    </div>
  );
}
