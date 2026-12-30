"use client";

type Option = { attribute_name: string; value: string };
type Variant = { id: string; stock: number; attributes: Option[] };

const valueOf = (v: Variant, name: string) => v.attributes.find((a) => a.attribute_name === name)?.value;

/** Uma linha de botões por opção (Tamanho, Cor). Trocar uma mantém as outras quando a combinação existe. */
export function VariantPicker<T extends Variant>({
  variants, selected, onSelect,
}: { variants: T[]; selected: T | null; onSelect: (v: T) => void }) {
  const names = [...new Set(variants.flatMap((v) => v.attributes.map((a) => a.attribute_name)))];
  const pill = (active: boolean, soldOut: boolean) =>
    `min-h-11 rounded-full border px-4 py-2 text-sm font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-atelie-clay ${
      active ? "border-atelie-ink bg-atelie-ink text-atelie-cream" : "border-black/15 text-atelie-ink hover:border-atelie-ink"
    } ${soldOut ? "opacity-50 line-through" : ""}`;

  if (names.length === 0) {
    return variants.length < 2 ? null : (
      <div className="flex flex-wrap gap-2">
        {variants.map((v, i) => (
          <button key={v.id} type="button" aria-pressed={v.id === selected?.id} onClick={() => onSelect(v)} className={pill(v.id === selected?.id, v.stock === 0)}>
            Opção {i + 1}
          </button>
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {names.map((name) => {
        const values = [...new Set(variants.map((v) => valueOf(v, name)).filter((x): x is string => Boolean(x)))];
        return (
          <div key={name} role="group" aria-label={name}>
            <p className="mb-1.5 text-xs text-atelie-ink/60">{name}</p>
            <div className="flex flex-wrap gap-2">
              {values.map((value) => {
                const withValue = variants.filter((v) => valueOf(v, name) === value);
                // Mesma combinação das outras opções; se não existir, a primeira com estoque.
                const same = withValue.find((v) =>
                  names.every((n) => n === name || !selected || valueOf(v, n) === valueOf(selected, n)));
                const target = same ?? withValue.find((v) => v.stock > 0) ?? withValue[0];
                return (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={!!selected && valueOf(selected, name) === value}
                    onClick={() => onSelect(target)}
                    className={pill(!!selected && valueOf(selected, name) === value, target.stock === 0)}
                  >
                    {value}
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
