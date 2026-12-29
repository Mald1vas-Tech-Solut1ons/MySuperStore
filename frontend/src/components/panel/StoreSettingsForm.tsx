"use client";

import { useState } from "react";
import { ImagePlus, Loader2 } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import { apiError } from "@/components/seller/SellerPageShell";
import { PALETTE_DEFAULTS, type Palette, type Token } from "@/config/palette";
import { sellerApi } from "@/lib/api";
import { Card, Field, field, ghostButton, primaryButton } from "./ui";

type Group = Record<string, unknown>;
export type StoreSettings = {
  store_name: string;
  exclusive: boolean;
  catalog_only: boolean;
  domains: { host: string; is_primary: boolean }[];
  brand: Group;
  palette: Palette;
  shipping_mode: "platform" | "flat" | "melhor_envio";
  flat_shipping_price: string | null;
  free_shipping_min: string | null;
  has_melhor_envio_token: boolean;
};

type Path = [string] | [string, string];
type Item = { path: Path; label: string; hint?: string; long?: boolean; list?: boolean; max?: number };

const IDENTITY: Item[] = [
  { path: ["name"], label: "Nome no topo do site", max: 60 },
  { path: ["fullName"], label: "Nome completo", hint: "Aparece no Google e nos e-mails.", max: 90 },
  { path: ["tagline"], label: "Frase da loja", max: 140 },
  { path: ["location"], label: "Cidade ou bairro", max: 80 },
  { path: ["announcement"], label: "Aviso no topo", hint: "Uma linha curta, como “Frete grátis acima de R$ 299”.", max: 90 },
  { path: ["shipping"], label: "Onde a loja entrega", max: 90 },
  { path: ["whatsapp"], label: "WhatsApp", hint: "Com código do país e DDD, como 5511999998888." },
  { path: ["instagram"], label: "Instagram", hint: "Só o nome do perfil." },
];
const HOME: Item[] = [
  { path: ["hero", "title"], label: "Título da capa", max: 80 },
  { path: ["hero", "titleEmphasis"], label: "Parte do título em destaque", max: 60 },
  { path: ["hero", "subtitle"], label: "Texto da capa", long: true, max: 220 },
  { path: ["collectionSubtitle"], label: "Texto acima dos produtos", long: true, max: 220 },
  { path: ["search", "suggestions"], label: "Buscas sugeridas", list: true },
  { path: ["marquee"], label: "Faixa de palavras em movimento", list: true },
];
const GOOGLE: Item[] = [
  { path: ["meta", "title"], label: "Título no Google", hint: "Até 60 letras aparecem inteiras no resultado.", max: 70 },
  { path: ["meta", "description"], label: "Descrição no Google", hint: "Até 160 letras.", long: true, max: 300 },
];
const ASSISTANT: Item[] = [
  { path: ["chat", "greeting"], label: "Primeira mensagem", long: true, max: 300 },
  { path: ["chat", "chips"], label: "Perguntas prontas", list: true },
  { path: ["chat", "knowledge"], label: "O que o assistente precisa saber", hint: "Regras de troca, prazos, medidas. Só o assistente lê.", long: true, max: 4000 },
];
const LEGAL: Item[] = [
  { path: ["legal", "name"], label: "Razão social ou nome", max: 120 },
  { path: ["legal", "document"], label: "CNPJ ou CPF", max: 20 },
  { path: ["legal", "address"], label: "Endereço", max: 200 },
  { path: ["legal", "email"], label: "E-mail de atendimento", max: 120 },
];
const IMAGES: { key: string; label: string; hint: string }[] = [
  { key: "logo", label: "Logotipo", hint: "PNG ou WebP com fundo transparente." },
  { key: "favicon", label: "Ícone do navegador", hint: "Quadrado, 512 por 512." },
  { key: "hero", label: "Foto da capa", hint: "Aparece quando não há banner ativo." },
];
const COLORS: { token: Token; label: string }[] = [
  { token: "cream", label: "Fundo" },
  { token: "wall", label: "Fundo das páginas" },
  { token: "sand", label: "Caixas" },
  { token: "clay", label: "Destaque" },
  { token: "terracotta", label: "Destaque claro" },
  { token: "espresso", label: "Fundo escuro" },
  { token: "ink", label: "Texto e botões" },
];
const PRESETS: { name: string; palette: Palette }[] = [
  { name: "Natural", palette: PALETTE_DEFAULTS },
  { name: "Oceano", palette: { cream: "#F3F8FA", wall: "#E9F2F5", sand: "#D6E6EC", clay: "#0B6E8A", terracotta: "#4FB3C8", olive: "#3E6B5C", espresso: "#0F2A36", ink: "#12222B" } },
  { name: "Grafite", palette: { cream: "#F6F6F5", wall: "#EDEDEB", sand: "#DEDEDA", clay: "#B4430F", terracotta: "#F08A4B", olive: "#55604B", espresso: "#1C1C1E", ink: "#1A1A1C" } },
  { name: "Floresta", palette: { cream: "#F5F7F1", wall: "#EBF0E4", sand: "#DAE3CE", clay: "#3F6B2E", terracotta: "#8DB36A", olive: "#5B6146", espresso: "#1D2A1A", ink: "#1B231A" } },
];

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

const read = (brand: Group, path: Path): unknown => (path.length === 1 ? brand[path[0]] : (brand[path[0]] as Group | undefined)?.[path[1]]);
const write = (brand: Group, path: Path, value: unknown): Group =>
  path.length === 1 ? { ...brand, [path[0]]: value } : { ...brand, [path[0]]: { ...((brand[path[0]] as Group) ?? {}), [path[1]]: value } };

/** Marca, cores, textos, frete e dados legais. Usada pela loja e pelo super admin, cada um com o seu `save`. */
export function StoreSettingsForm({
  initial, save, platform = false,
}: { initial: StoreSettings; save: (data: Record<string, unknown>) => Promise<{ data: StoreSettings }>; platform?: boolean }) {
  const { toast } = useToast();
  const [data, setData] = useState(initial);
  const [token, setToken] = useState("");
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState("");
  const set = (patch: Partial<StoreSettings>) => setData((d) => ({ ...d, ...patch }));
  const setBrand = (path: Path, value: unknown) => setData((d) => ({ ...d, brand: write(d.brand, path, value) }));
  const color = (t: Token) => data.palette[t] ?? PALETTE_DEFAULTS[t];
  const weak = contrast(color("ink"), color("cream")) < 4.5
    ? "O texto fica difícil de ler sobre o fundo. Escolha um texto mais escuro ou um fundo mais claro."
    : contrast(color("clay"), "#FFFFFF") < 3
      ? "A cor de destaque está clara demais para os botões. Escolha um tom mais escuro."
      : "";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await save({
        brand: data.brand, palette: data.palette, catalog_only: data.catalog_only, shipping_mode: data.shipping_mode,
        flat_shipping_price: data.flat_shipping_price || null, free_shipping_min: data.free_shipping_min || null,
        ...(token ? { melhor_envio_token: token } : {}), ...(platform ? { exclusive: data.exclusive } : {}),
      });
      setData(res.data);
      setToken("");
      toast("Salvo. O site mostra a mudança em cerca de um minuto.", "success");
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const upload = async (key: string, file: File | undefined) => {
    if (!file) return;
    setUploading(key);
    try {
      const fd = new FormData();
      fd.append("image", file);
      const res = await sellerApi.storefront.uploadImage(fd);
      setBrand(["images", key], res.data.url);
      toast("Imagem enviada. Falta salvar.", "info");
    } catch (err) {
      toast(apiError(err, "Não foi possível enviar a imagem."), "error");
    } finally {
      setUploading("");
    }
  };

  // Função comum (não componente): recriar o componente a cada tecla tiraria o foco do campo.
  const inputs = (items: Item[]) => (
    <div className="grid gap-4 sm:grid-cols-2">
      {items.map((item) => {
        const value = read(data.brand, item.path);
        const text = item.list ? ((value as string[]) ?? []).join("\n") : ((value as string) ?? "");
        const onChange = (v: string) => setBrand(item.path, item.list ? v.split("\n") : v);
        return (
          <div key={item.path.join(".")} className={item.long || item.list ? "sm:col-span-2" : ""}>
            <Field label={item.label} hint={item.list ? "Um por linha." : item.hint}>
              {item.long || item.list
                ? <textarea rows={3} maxLength={item.max} className={field} value={text} onChange={(e) => onChange(e.target.value)} />
                : <input maxLength={item.max} className={field} value={text} onChange={(e) => onChange(e.target.value)} />}
            </Field>
          </div>
        );
      })}
    </div>
  );

  return (
    <form onSubmit={submit} className="space-y-6 pb-24">
      <Card title="Endereço da loja">
        {data.domains.length ? (
          <ul className="space-y-1 text-sm">
            {data.domains.map((d) => (
              <li key={d.host}>
                <a href={`https://${d.host}`} target="_blank" rel="noopener noreferrer" className="text-primary underline underline-offset-4">{d.host}</a>
                {d.is_primary && data.domains.length > 1 && <span className="text-muted-foreground"> · principal</span>}
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted-foreground">Nenhum domínio ligado a esta loja ainda.{!platform && " Peça ao suporte da MySuperStore."}</p>}
        {platform && (
          <label className="mt-4 flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-0.5 h-5 w-5" checked={data.exclusive} onChange={(e) => set({ exclusive: e.target.checked })} />
            <span><span className="font-medium text-foreground">Loja exclusiva</span><span className="block text-muted-foreground">Não aparece na vitrine da MySuperStore, só no domínio dela.</span></span>
          </label>
        )}
      </Card>

      <Card title="Identidade e contato" hint="Campo vazio usa o texto padrão.">{inputs(IDENTITY)}</Card>

      {!platform && (
        <Card title="Imagens">
          <div className="grid gap-4 sm:grid-cols-3">
            {IMAGES.map(({ key, label, hint }) => {
              const src = read(data.brand, ["images", key]) as string | undefined;
              return (
                <div key={key} className="space-y-2">
                  <p className="text-sm font-medium text-foreground">{label}</p>
                  <div className="grid h-32 place-items-center overflow-hidden rounded-xl border border-border bg-white/90">
                    {uploading === key ? <Loader2 className="h-6 w-6 animate-spin text-black/50" /> : src ? <img src={src} alt={label} className="h-full w-full object-contain p-2" /> : <ImagePlus aria-hidden className="h-6 w-6 text-black/40" />}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <label className={`${ghostButton} cursor-pointer focus-within:ring-2 focus-within:ring-primary`}>
                      {src ? "Trocar" : "Enviar"}
                      <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={(e) => { upload(key, e.target.files?.[0]); e.target.value = ""; }} />
                    </label>
                    {src && <button type="button" className={ghostButton} onClick={() => setBrand(["images", key], "")}>Tirar</button>}
                  </div>
                  <p className="text-xs text-muted-foreground">{hint}</p>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <Card title="Cores">
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button key={p.name} type="button" onClick={() => set({ palette: { ...p.palette } })} className={ghostButton}>
              <span aria-hidden className="flex">
                {(["cream", "clay", "espresso"] as Token[]).map((t) => <span key={t} className="h-4 w-4 border border-black/20" style={{ background: p.palette[t] }} />)}
              </span>
              {p.name}
            </button>
          ))}
        </div>
        <div className="mt-5 grid gap-6 lg:grid-cols-2">
          <div className="grid grid-cols-2 gap-3">
            {COLORS.map(({ token: t, label }) => (
              <label key={t} className="flex items-center gap-3 text-sm text-foreground">
                <input type="color" value={color(t)} onChange={(e) => set({ palette: { ...data.palette, [t]: e.target.value.toUpperCase() } })} className="h-11 w-11 cursor-pointer rounded-lg border border-border bg-transparent" />
                {label}
              </label>
            ))}
          </div>
          <div aria-label="Prévia das cores" role="img" className="overflow-hidden rounded-2xl" style={{ background: color("cream"), color: color("ink") }}>
            <div className="px-5 py-6 text-white" style={{ background: color("espresso") }}>
              <p className="font-serif text-2xl">{(data.brand.name as string) || data.store_name}</p>
              <p className="text-sm" style={{ color: color("terracotta") }}>{((data.brand.hero as Group)?.title as string) || "Título da capa"}</p>
            </div>
            <div className="flex items-center gap-4 p-5">
              <div className="h-16 w-16 rounded-xl" style={{ background: color("sand") }} />
              <div className="flex-1"><p className="font-serif text-lg">Produto</p><p className="text-sm font-semibold" style={{ color: color("clay") }}>R$ 99,90</p></div>
              <span className="rounded-full px-4 py-2 text-sm" style={{ background: color("ink"), color: color("cream") }}>Comprar</span>
            </div>
          </div>
        </div>
        {weak && <p role="alert" className="mt-4 text-sm font-medium text-amber-400">{weak}</p>}
      </Card>

      <Card title="Página inicial">{inputs(HOME)}</Card>
      <Card title="Google">{inputs(GOOGLE)}</Card>

      <Card title="Venda e frete">
        <div className="space-y-5">
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-0.5 h-5 w-5" checked={data.catalog_only} onChange={(e) => set({ catalog_only: e.target.checked })} />
            <span><span className="font-medium text-foreground">Só divulgar os produtos</span><span className="block text-muted-foreground">O site fica sem carrinho e o cliente pede pelo WhatsApp.</span></span>
          </label>
          {!data.catalog_only && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Como o frete é cobrado">
                <select className={field} value={data.shipping_mode} onChange={(e) => set({ shipping_mode: e.target.value as StoreSettings["shipping_mode"] })}>
                  <option value="platform">Configuração da MySuperStore</option>
                  <option value="flat">Preço fixo</option>
                  <option value="melhor_envio">Conta da loja no Melhor Envio</option>
                </select>
              </Field>
              {data.shipping_mode === "flat" && (
                <Field label="Preço do envio (R$)"><input required type="number" min="0" step="0.01" className={field} value={data.flat_shipping_price ?? ""} onChange={(e) => set({ flat_shipping_price: e.target.value })} /></Field>
              )}
              {data.shipping_mode === "melhor_envio" && (
                <Field label="Token do Melhor Envio" hint={data.has_melhor_envio_token ? "Já existe um token salvo. Preencha só para trocar." : "Criado em Melhor Envio, Gerenciar, Tokens."}>
                  <input type="password" autoComplete="off" required={!data.has_melhor_envio_token} className={field} value={token} onChange={(e) => setToken(e.target.value)} />
                </Field>
              )}
              <Field label="Frete grátis a partir de (R$)" hint="Vazio segue a regra da MySuperStore."><input type="number" min="0" step="0.01" className={field} value={data.free_shipping_min ?? ""} onChange={(e) => set({ free_shipping_min: e.target.value })} /></Field>
            </div>
          )}
        </div>
      </Card>

      <Card title="Assistente do site">{inputs(ASSISTANT)}</Card>
      <Card title="Dados da empresa" hint="A lei do comércio eletrônico pede nome, documento, endereço e contato no rodapé.">{inputs(LEGAL)}</Card>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background/95 p-4 backdrop-blur">
        <div className="mx-auto flex max-w-5xl justify-end">
          <button disabled={saving || Boolean(uploading)} className={primaryButton}>{saving && <Loader2 className="h-4 w-4 animate-spin" />} Salvar</button>
        </div>
      </div>
    </form>
  );
}
