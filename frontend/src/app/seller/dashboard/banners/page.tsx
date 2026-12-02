"use client";

import { useEffect, useState } from "react";
import { ImagePlus, Loader2, Trash2, Eye, EyeOff, ArrowUp, ArrowDown } from "lucide-react";
import { sellerApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { SellerPageShell, apiError, rows } from "@/components/seller/SellerPageShell";

type Banner = {
  id: number;
  title: string;
  subtitle: string;
  cta_text: string;
  image_url: string | null;
  link_url: string;
  active: boolean;
  order: number;
};

export default function SellerBannersPage() {
  return (
    <SellerPageShell
      title="Banners da página inicial"
      subtitle="Aparecem no topo da vitrine, na ordem abaixo. Sem banner ativo, a vitrine mostra a capa padrão."
      allow={["owner", "manager", "editor"]}
    >
      <BannersManager />
    </SellerPageShell>
  );
}

function BannersManager() {
  const { toast } = useToast();
  const [items, setItems] = useState<Banner[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [form, setForm] = useState({ title: "", subtitle: "", cta_text: "", link_url: "" });

  const load = () =>
    sellerApi.banners
      .list()
      .then(({ data }) => setItems(rows<Banner>(data)))
      .catch(() => toast("Não foi possível carregar os banners.", "error"))
      .finally(() => setLoading(false));

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pick = (f: File | null) => {
    setFile(f);
    setPreview(f ? URL.createObjectURL(f) : "");
  };

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return toast("Escolha a imagem do banner.", "error");
    setSaving(true);
    try {
      const fd = new FormData();
      fd.append("image", file);
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));
      fd.append("order", String(items.length));
      await sellerApi.banners.create(fd);
      setForm({ title: "", subtitle: "", cta_text: "", link_url: "" });
      pick(null);
      toast("Banner publicado.", "success");
      load();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const patch = async (b: Banner, data: Record<string, unknown>) => {
    try {
      await sellerApi.banners.update(b.id, data);
      load();
    } catch (err) {
      toast(apiError(err), "error");
    }
  };

  const move = async (idx: number, dir: -1 | 1) => {
    const j = idx + dir;
    if (j < 0 || j >= items.length) return;
    const a = items[idx];
    const b = items[j];
    await Promise.all([sellerApi.banners.update(a.id, { order: j }), sellerApi.banners.update(b.id, { order: idx })]).catch(
      (err) => toast(apiError(err), "error"),
    );
    load();
  };

  const remove = async (b: Banner) => {
    if (!confirm(`Apagar o banner "${b.title}"?`)) return;
    try {
      await sellerApi.banners.remove(b.id);
      toast("Banner apagado.", "success");
      load();
    } catch (err) {
      toast(apiError(err), "error");
    }
  };

  const field = "w-full rounded-xl bg-background border border-border/60 px-3 py-2 text-sm focus:outline-none focus:border-primary";

  return (
    <div className="space-y-8">
      <form onSubmit={create} className="p-5 rounded-2xl border border-border/40 bg-card/40 space-y-4">
        <h2 className="font-bold">Novo banner</h2>
        <label className="block cursor-pointer rounded-xl border-2 border-dashed border-border/60 hover:border-primary/60 transition-colors overflow-hidden">
          {preview ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={preview} alt="Prévia do banner" className="w-full aspect-[21/9] object-cover" />
          ) : (
            <div className="aspect-[21/9] flex flex-col items-center justify-center gap-2 text-muted-foreground">
              <ImagePlus className="h-8 w-8" />
              <span className="text-sm">Toque para escolher a imagem (horizontal, ideal 2100×900)</span>
            </div>
          )}
          <input type="file" accept="image/*" className="hidden" onChange={(e) => pick(e.target.files?.[0] ?? null)} />
        </label>
        <div className="grid sm:grid-cols-2 gap-3">
          <input required maxLength={150} placeholder="Título (ex.: Bem-vinda! 20% na 1ª compra)" className={field}
            value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <input maxLength={150} placeholder="Subtítulo (opcional)" className={field}
            value={form.subtitle} onChange={(e) => setForm({ ...form, subtitle: e.target.value })} />
          <input maxLength={50} placeholder="Texto do botão (ex.: Ver peças)" className={field}
            value={form.cta_text} onChange={(e) => setForm({ ...form, cta_text: e.target.value })} />
          <input maxLength={200} placeholder="Link ao clicar (ex.: /?category=bolsas)" className={field}
            value={form.link_url} onChange={(e) => setForm({ ...form, link_url: e.target.value })} />
        </div>
        <button disabled={saving} className="px-5 py-2.5 rounded-xl bg-primary text-primary-foreground font-bold text-sm disabled:opacity-50 flex items-center gap-2">
          {saving && <Loader2 className="h-4 w-4 animate-spin" />} Publicar banner
        </button>
      </form>

      <section className="space-y-3">
        <h2 className="font-bold">Banners da loja</h2>
        {loading ? (
          <Loader2 className="h-6 w-6 animate-spin text-primary" />
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum banner ainda. A vitrine mostra a capa padrão.</p>
        ) : (
          items.map((b, i) => (
            <div key={b.id} className={`flex gap-4 items-center p-3 rounded-2xl border border-border/40 bg-card/40 ${b.active ? "" : "opacity-60"}`}>
              {b.image_url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={b.image_url} alt="" className="w-32 aspect-[21/9] object-cover rounded-lg shrink-0" />
              )}
              <div className="flex-1 min-w-0">
                <p className="font-semibold truncate">{b.title}</p>
                <p className="text-xs text-muted-foreground truncate">{b.link_url || "sem link"}</p>
                <p className="text-xs mt-1">{b.active ? "No ar" : "Pausado"} · posição {i + 1}</p>
              </div>
              <div className="flex items-center gap-1">
                <IconBtn label="Subir" onClick={() => move(i, -1)} disabled={i === 0}><ArrowUp className="h-4 w-4" /></IconBtn>
                <IconBtn label="Descer" onClick={() => move(i, 1)} disabled={i === items.length - 1}><ArrowDown className="h-4 w-4" /></IconBtn>
                <IconBtn label={b.active ? "Pausar" : "Publicar"} onClick={() => patch(b, { active: !b.active })}>
                  {b.active ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </IconBtn>
                <IconBtn label="Apagar" onClick={() => remove(b)}><Trash2 className="h-4 w-4 text-rose-500" /></IconBtn>
              </div>
            </div>
          ))
        )}
      </section>
    </div>
  );
}

function IconBtn({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: React.ReactNode }) {
  return (
    <button type="button" title={label} aria-label={label} onClick={onClick} disabled={disabled}
      className="p-2 rounded-lg hover:bg-white/5 disabled:opacity-30 transition-colors">
      {children}
    </button>
  );
}
