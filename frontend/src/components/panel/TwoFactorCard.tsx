"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { authApi } from "@/lib/api";
import { useToast } from "@/components/ui/Toast";
import { apiError } from "@/components/seller/SellerPageShell";
import { Card, Field, field, ghostButton, primaryButton } from "./ui";
import { useLoad } from "./useLoad";

export function TwoFactorCard() {
  const { toast } = useToast();
  const { data, reload } = useLoad<{ enabled: boolean }>(() => authApi.twoFactor.status(), []);
  const [setup, setSetup] = useState<{ secret: string; qr_code: string } | null>(null);
  const [turningOff, setTurningOff] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  if (!data) return null;

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await work();
    } catch (err) {
      toast(apiError(err), "error");
    } finally {
      setBusy(false);
    }
  };
  const start = () => run(async () => setSetup((await authApi.twoFactor.start()).data));
  const confirm = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      await (data.enabled ? authApi.twoFactor.disable(code) : authApi.twoFactor.confirm(code));
      toast(data.enabled ? "Verificação em duas etapas desligada." : "Verificação em duas etapas ligada.", "success");
      setSetup(null);
      setTurningOff(false);
      setCode("");
      reload();
    });
  };

  return (
    <Card title="Verificação em duas etapas" hint={data.enabled ? "Ligada. Ao entrar, pedimos também o código do seu aplicativo." : "Além da senha, pedimos um código do seu celular. Recomendada para quem administra loja."}>
      {setup || turningOff ? (
        <form onSubmit={confirm} className="max-w-md space-y-4">
          {setup && (
            <>
              <p className="text-sm text-muted-foreground">Abra um aplicativo autenticador, como Google Authenticator, e leia o código abaixo.</p>
              <img src={setup.qr_code} alt="Código QR para o aplicativo autenticador" className="h-48 w-48 rounded-xl bg-white p-2" />
              <p className="break-all text-xs text-muted-foreground">Sem câmera? Digite a chave <span className="font-mono text-foreground">{setup.secret}</span></p>
            </>
          )}
          <Field label="Código de 6 números">
            <input required autoFocus inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} className={field} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
          </Field>
          <div className="flex gap-2">
            <button disabled={busy || code.length !== 6} className={primaryButton}>{busy && <Loader2 className="h-4 w-4 animate-spin" />}{data.enabled ? "Desligar" : "Ligar"}</button>
            <button type="button" className={ghostButton} onClick={() => { setSetup(null); setTurningOff(false); setCode(""); }}>Cancelar</button>
          </div>
        </form>
      ) : (
        <button type="button" disabled={busy} className={data.enabled ? ghostButton : primaryButton} onClick={data.enabled ? () => setTurningOff(true) : start}>
          {data.enabled ? "Desligar" : "Ligar agora"}
        </button>
      )}
    </Card>
  );
}
