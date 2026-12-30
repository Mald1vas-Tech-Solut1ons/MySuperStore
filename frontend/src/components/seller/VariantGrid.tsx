"use client";

import { useEffect, useState } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";
import { sellerApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { apiError } from "./SellerPageShell";
import { ghostButton, primaryButton, field } from "@/components/panel/ui";

type Row = { id?: string; attributes: Record<string, string>; sku: string; price: string; cost: string; stock: string };
type Option = { name: string; values: string };

const keyOf = (a: Record<string, string>) => JSON.stringify(Object.entries(a).map(([k, v]) => [k.toLowerCase(), v.toLowerCase()]).sort());
const split = (v: string) => [...new Set(v.split(",").map((s) => s.trim()).filter(Boolean))];

/** Opções (Tamanho, Cor) viram linhas com estoque, preço e custo próprios. Produto sem opção tem uma linha só. */
export function VariantGrid({ productId, basePrice, onSaved }: { productId: string; basePrice: string | number; onSaved: () => void }) {
  const { toast } = useToast();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [options, setOptions] = useState<Option[]>([]);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  const accept = (data: any[]) => {
    const list: Row[] = data.map((r) => ({
      id: r.id, attributes: r.attributes, sku: r.sku ?? "", price: r.price ?? "", cost: r.cost ?? "", stock: String(r.stock),
    }));
    setRows(list.length ? list : [{ attributes: {}, sku: "", price: "", cost: "", stock: "0" }]);
    const names = [...new Set(list.flatMap((r) => Object.keys(r.attributes)))];
    setOptions(names.map((name) => ({ name, values: [...new Set(list.map((r) => r.attributes[name]).filter(Boolean))].join(", ") })));
  };

  useEffect(() => {
    sellerApi.grid.get(productId).then((res) => accept(res.data)).catch(() => setFailed(true));
  }, [productId]);

  if (failed) return <p role="alert" className="py-8 text-center text-sm">Não foi possível carregar. Feche e abra de novo.</p>;
  if (!rows) return <Loader2 aria-label="Carregando" className="mx-auto my-10 h-8 w-8 animate-spin text-primary" />;

  const usable = options.map((o) => ({ name: o.name.trim(), values: split(o.values) })).filter((o) => o.name && o.values.length);
  const total = usable.reduce((n, o) => n * o.values.length, 1);

  // Mantém estoque, preço e custo das combinações que já existiam.
  const build = () => {
    if (total > 200) return toast("São mais de 200 combinações. Divida em dois produtos.", "error");
    if (new Set(usable.map((o) => o.name.toLowerCase())).size !== usable.length) return toast("Há duas opções com o mesmo nome.", "error");
    const known = new Map(rows.map((r) => [keyOf(r.attributes), r]));
    const combos = usable.reduce<Record<string, string>[]>((acc, o) => acc.flatMap((a) => o.values.map((v) => ({ ...a, [o.name]: v }))), [{}]);
    const first = rows[0];
    setRows(combos.map((attributes) => {
      const old = known.get(keyOf(attributes));
      return old ? { ...old, attributes } : { attributes, sku: "", price: first?.price ?? "", cost: first?.cost ?? "", stock: "0" };
    }));
  };

  const set = (i: number, patch: Partial<Row>) => setRows(rows.map((r, n) => (n === i ? { ...r, ...patch } : r)));
  const copyDown = (key: "price" | "cost" | "stock") => setRows(rows.map((r) => ({ ...r, [key]: rows[0][key] })));

  const save = async () => {
    setSaving(true);
    try {
      const res = await sellerApi.grid.save(productId, rows.map((r) => ({
        ...(r.id ? { id: r.id } : {}), attributes: r.attributes, sku: r.sku, stock: Number(r.stock) || 0,
        price: r.price === "" ? null : r.price, cost: r.cost === "" ? null : r.cost,
      })));
      accept(res.data);
      toast("Tamanhos, cores e custo salvos.", "success");
      onSaved();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const cell = `${field} min-w-24 px-2.5 py-2`;
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        {options.map((o, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[10rem_1fr_auto]">
            <input aria-label="Nome da opção" list="option-names" maxLength={50} placeholder="Tamanho" className={field} value={o.name} onChange={(e) => setOptions(options.map((x, n) => (n === i ? { ...x, name: e.target.value } : x)))} />
            <input aria-label={`Valores de ${o.name || "opção"}`} placeholder="P, M, G, GG" className={field} value={o.values} onChange={(e) => setOptions(options.map((x, n) => (n === i ? { ...x, values: e.target.value } : x)))} />
            <button type="button" aria-label={`Tirar ${o.name || "opção"}`} className={ghostButton} onClick={() => setOptions(options.filter((_, n) => n !== i))}><Trash2 className="h-4 w-4" /></button>
          </div>
        ))}
        <datalist id="option-names">{["Tamanho", "Cor", "Numeração", "Voltagem", "Medida", "Material"].map((n) => <option key={n} value={n} />)}</datalist>
        <div className="flex flex-wrap gap-2">
          {options.length < 3 && <button type="button" className={ghostButton} onClick={() => setOptions([...options, { name: options.length ? "Cor" : "Tamanho", values: "" }])}><Plus className="h-4 w-4" /> Adicionar opção</button>}
          <button type="button" className={ghostButton} onClick={build}>{usable.length ? `Montar ${total} ${total === 1 ? "combinação" : "combinações"}` : "Usar sem opções"}</button>
        </div>
        <p className="text-xs text-muted-foreground">Separe os valores por vírgula e clique em montar. Nada muda no site até salvar.</p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-muted-foreground">
            <tr>
              <th className="pb-2 pr-3 font-semibold">Combinação</th>
              {([["stock", "Estoque"], ["price", "Preço (R$)"], ["cost", "Custo (R$)"]] as const).map(([key, label]) => (
                <th key={key} className="pb-2 pr-3 font-semibold">
                  {label}
                  {rows.length > 1 && <button type="button" className="ml-2 font-normal text-primary underline" onClick={() => copyDown(key)} aria-label={`Copiar ${label} da primeira linha para todas`}>copiar</button>}
                </th>
              ))}
              <th className="pb-2 pr-3 font-semibold">Código</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const name = Object.values(r.attributes).join(" · ") || "Único";
              return (
                <tr key={r.id ?? keyOf(r.attributes)} className="border-t border-border">
                  <td className="py-2 pr-3 font-medium">{name}</td>
                  <td className="py-2 pr-3"><input aria-label={`Estoque de ${name}`} type="number" min="0" className={cell} value={r.stock} onChange={(e) => set(i, { stock: e.target.value })} /></td>
                  <td className="py-2 pr-3"><input aria-label={`Preço de ${name}`} type="number" min="0" step="0.01" placeholder={Number(basePrice).toFixed(2)} className={cell} value={r.price} onChange={(e) => set(i, { price: e.target.value })} /></td>
                  <td className="py-2 pr-3"><input aria-label={`Custo de ${name}`} type="number" min="0" step="0.01" className={cell} value={r.cost} onChange={(e) => set(i, { cost: e.target.value })} /></td>
                  <td className="py-2 pr-3"><input aria-label={`Código de ${name}`} maxLength={100} placeholder="Automático" className={cell} value={r.sku} onChange={(e) => set(i, { sku: e.target.value })} /></td>
                  <td className="py-2">{rows.length > 1 && <button type="button" aria-label={`Tirar ${name}`} className="grid h-11 w-11 place-items-center rounded-lg hover:bg-white/5" onClick={() => setRows(rows.filter((_, n) => n !== i))}><Trash2 className="h-4 w-4 text-rose-400" /></button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">Preço vazio usa o preço do produto. O custo só aparece no seu painel e serve para calcular o lucro.</p>
      <button type="button" disabled={saving} onClick={save} className={`${primaryButton} w-full`}>{saving && <Loader2 className="h-4 w-4 animate-spin" />} Salvar</button>
    </div>
  );
}
