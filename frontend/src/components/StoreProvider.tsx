"use client";

import { createContext, useContext, type ReactNode } from "react";
import { buildStore, type StoreInfo } from "@/config/store";

const StoreContext = createContext<StoreInfo>(buildStore(null));

/** A loja do domínio, resolvida no servidor (lib/storeServer.ts) e entregue ao navegador. */
export function StoreProvider({ store, children }: { store: StoreInfo; children: ReactNode }) {
  return <StoreContext.Provider value={store}>{children}</StoreContext.Provider>;
}

export const useStore = () => useContext(StoreContext);
export const useBrand = () => useContext(StoreContext).brand;
