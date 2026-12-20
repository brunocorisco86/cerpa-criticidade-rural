import { useState, type ChangeEvent } from "react";
import { apiRequest } from "../../api/client";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import type { CsvImportCommitResult, CsvImportPreviewResult } from "../../types";

export function ImportCsvTab() {
  const [fileName, setFileName] = useState("");
  const [rawCsv, setRawCsv] = useState("");
  const [preview, setPreview] = useState<CsvImportPreviewResult | null>(null);
  const [commitResult, setCommitResult] = useState<CsvImportCommitResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setPreview(null);
    setCommitResult(null);
    setFileName(file.name);
    const text = await file.text();
    setRawCsv(text);
  };

  const runPreview = async () => {
    if (!rawCsv.trim()) return;
    setBusy(true);
    setError(null);
    setCommitResult(null);
    try {
      const data = await apiRequest<CsvImportPreviewResult>("/admin/imports/preview", {
        method: "POST",
        headers: { "Content-Type": "text/plain" },
        body: rawCsv
      });
      setPreview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao validar CSV.");
    } finally {
      setBusy(false);
    }
  };

  const runCommit = async () => {
    if (!rawCsv.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const data = await apiRequest<CsvImportCommitResult>("/admin/imports/commit", {
        method: "POST",
        headers: { "Content-Type": "text/plain" },
        body: rawCsv
      });
      setCommitResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao importar CSV.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <ConfirmDialog
        open={confirmOpen}
        title="Confirmar importação de CSV"
        description={
          preview
            ? `Arquivo "${fileName || "CSV"}": importar ${preview.valid_rows} linha(s) válida(s) e ignorar ${preview.invalid_rows} inválida(s)?`
            : ""
        }
        confirmLabel="Confirmar importação"
        tone="primary"
        busy={busy}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={async () => {
          setConfirmOpen(false);
          await runCommit();
        }}
      />
      <div>
        <h3 className="text-base font-bold text-slate-900">Importar CSV Anonimizado</h3>
        <p className="mt-1 text-xs text-slate-600">
          O servidor rejeita automaticamente colunas PII não anonimizadas (cpf, email, endereco).
          Passe o arquivo por <code>anonymize_coop.py</code> antes de importar.
        </p>
      </div>

      <input
        type="file"
        accept=".csv,text/csv"
        onChange={(e) => void handleFileChange(e)}
        className="block w-full text-sm text-slate-700"
      />

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={!rawCsv.trim() || busy}
          onClick={() => void runPreview()}
          className="rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
        >
          Pré-visualizar
        </button>
        <button
          type="button"
          disabled={
            !preview || preview.valid_rows === 0 || preview.pii_columns_detected.length > 0 || busy
          }
          onClick={() => setConfirmOpen(true)}
          className="rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
        >
          Confirmar Importação
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {preview && (
        <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
          <p>
            Total: <strong>{preview.total_rows}</strong> • Válidas:{" "}
            <strong className="text-emerald-700">{preview.valid_rows}</strong> • Inválidas:{" "}
            <strong className="text-red-700">{preview.invalid_rows}</strong>
          </p>
          {preview.pii_columns_detected.length > 0 && (
            <p className="font-semibold text-red-700">
              PII detectada (bloqueado): {preview.pii_columns_detected.join(", ")}
            </p>
          )}
          {preview.errors.length > 0 && (
            <ul className="mt-2 list-disc pl-4 text-red-700">
              {preview.errors.slice(0, 10).map((err) => (
                <li key={`${err.row_number}-${err.reason}`}>
                  Linha {err.row_number}: {err.reason}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {commitResult && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
          Importação concluída: {commitResult.users_created} usuários criados,{" "}
          {commitResult.units_upserted} UCs e {commitResult.structures_upserted} estruturas
          atualizadas ({commitResult.skipped_rows} ignoradas).
        </div>
      )}
    </div>
  );
}
