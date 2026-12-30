import { redirect } from "next/navigation";
import { getStore } from "@/lib/storeServer";

// Loja que só divulga os produtos não tem sacola nem pagamento.
export default async function Layout({ children }: { children: React.ReactNode }) {
  if ((await getStore()).catalogOnly) redirect("/");
  return children;
}
