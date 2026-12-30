"use client";

import { sellerApi, PANEL_STORE_KEY } from "@/lib/api";
import { field } from "./ui";
import { useLoad } from "./useLoad";

type MyStore = { id: string; name: string; current: boolean };

/** Só aparece para quem é da equipe de mais de uma loja. */
export function StoreSwitcher() {
  const { data } = useLoad<MyStore[]>(() => sellerApi.stores(), []);
  if (!data || data.length < 2) return null;
  return (
    <label className="flex items-center gap-3 text-sm text-muted-foreground">
      Loja
      <select
        className={`${field} w-auto`}
        value={data.find((s) => s.current)?.id ?? ""}
        onChange={(e) => {
          localStorage.setItem(PANEL_STORE_KEY, e.target.value);
          window.location.reload(); // recarrega também o papel da pessoa na outra loja
        }}
      >
        {data.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>
    </label>
  );
}
