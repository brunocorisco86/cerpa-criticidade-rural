import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../../api/client";
import { ConfirmDialog } from "../../components/ConfirmDialog";

interface ApiKeyItem {
  id: number;
  name: string;
  key_prefix: string;
  scopes_json: string[];
  is_active: boolean;
  last_used_at: string | null;
  created_at: string;
}

interface ApiKeyCreated extends ApiKeyItem {
  plaintext_key: string;
}

export function ApiKeysTab() {
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [name, setName] = useState("");
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<{
    title: string;
    description: string;
    confirmLabel: string;
    tone: "danger" | "warning";
    run: () => Promise<void>;
  } | null>(null);

  const loadKeys = useCallback(async () => {
    setError(null);
    try {
      setKeys(await apiRequest<ApiKeyItem[]>("/admin/api-keys"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar chaves de integração.");
    }
  }, []);

  useEffect(() => {
    void loadKeys();
  }, [loadKeys]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setRevealedKey(null);
    try {
      const created = await apiRequest<ApiKeyCreated>("/admin/api-keys", {
        method: "POST",
        body: JSON.stringify({ name, scopes: ["sync:structures"] })
      });
      setName("");
      setRevealedKey(created.plaintext_key);
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao criar chave.");
    }
  };

  const rotateKey = async (id: number) => {
    setError(null);
    try {
      const rotated = await apiRequest<ApiKeyCreated>(`/admin/api-keys/${id}/rotate`, {
        method: "POST"
      });
      setRevealedKey(rotated.plaintext_key);
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao rotacionar chave.");
    }
  };

  const revokeKey = async (id: number) => {
    setError(null);
    try {
      await apiRequest(`/admin/api-keys/${id}`, { method: "DELETE" });
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao revogar chave.");
    }
  };

  return (
    <div className="space-y-4">
      <ConfirmDialog
        open={pendingAction !== null}
        title={pendingAction?.title ?? ""}
        description={pendingAction?.description ?? ""}
        confirmLabel={pendingAction?.confirmLabel ?? "Confirmar"}
        tone={pendingAction?.tone ?? "warning"}
        onCancel={() => setPendingAction(null)}
        onConfirm={async () => {
          const action = pendingAction;
          setPendingAction(null);
          if (action) await action.run();
        }}
      />
      <form
        onSubmit={handleCreate}
        className="flex flex-wrap gap-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
      >
        <input
          type="text"
          required
          placeholder="Nome da integração (ex.: ERP AgroCenter)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
        >
          Gerar API Key
        </button>
      </form>

      {revealedKey && (
        <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900">
          <p className="font-bold">Copie agora — esta chave não será exibida novamente:</p>
          <code className="mt-1 block break-all rounded bg-white px-3 py-2 font-mono text-slate-900">
            {revealedKey}
          </code>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="space-y-2">
        {keys.map((k) => (
          <div
            key={k.id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-4 text-xs shadow-sm ring-1 ring-slate-200"
          >
            <div>
              <p className="text-sm font-bold text-slate-900">{k.name}</p>
              <p className="text-slate-600">
                Prefixo: <code>{k.key_prefix}…</code> • Escopos: {k.scopes_json.join(", ")} •{" "}
                <strong>{k.is_active ? "Ativa" : "Revogada"}</strong>
              </p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() =>
                  setPendingAction({
                    title: "Rotacionar API Key",
                    description: `A chave atual de "${k.name}" deixará de funcionar imediatamente nos ERPs conectados. Confirmar rotação?`,
                    confirmLabel: "Confirmar rotação",
                    tone: "warning",
                    run: () => rotateKey(k.id)
                  })
                }
                className="rounded-lg border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
              >
                Rotacionar
              </button>
              {k.is_active && (
                <button
                  type="button"
                  onClick={() =>
                    setPendingAction({
                      title: "Revogar API Key",
                      description: `Revogar "${k.name}" bloqueia todas as sincronizações que usam esta chave. Confirmar?`,
                      confirmLabel: "Revogar chave",
                      tone: "danger",
                      run: () => revokeKey(k.id)
                    })
                  }
                  className="rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white hover:bg-red-700"
                >
                  Revogar
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
