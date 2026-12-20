import type { ScoreBreakdown } from "../types";

const ACTIVITY_LABELS: Record<string, string> = {
  AVICULTURA: "Avicultura",
  SUINOCULTURA: "Suinocultura",
  PISCICULTURA: "Piscicultura"
};

const STRUCTURE_LABELS: Record<string, string> = {
  ISOPAINEL: "Isotérmico / Dark House",
  FECHADO: "Climatizado / Fechado",
  CORTINA: "Convencional / Cortina",
  REVESTIDO: "Tanque Revestido / Intensivo",
  ESCAVADO: "Açude Escavado"
};

interface ScoreBreakdownCardProps {
  breakdown: ScoreBreakdown | null | undefined;
  policyVersion?: string | null;
}

export function ScoreBreakdownCard({ breakdown, policyVersion }: ScoreBreakdownCardProps) {
  if (!breakdown) {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
        Sem detalhamento de cálculo disponível para esta unidade.
      </div>
    );
  }

  const version = breakdown.policy_version || policyVersion || "v1.0";
  const activity = breakdown.activity_type
    ? ACTIVITY_LABELS[breakdown.activity_type] || breakdown.activity_type
    : "-";
  const structure = breakdown.structure_type
    ? STRUCTURE_LABELS[breakdown.structure_type] || breakdown.structure_type
    : "-";

  return (
    <div className="rounded-xl border border-teal-200 bg-teal-50/50 p-3.5 text-xs text-slate-700">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-teal-100 pb-2">
        <span className="font-bold text-teal-900">Por que este score?</span>
        <span className="rounded-full bg-teal-100 px-2 py-0.5 text-[11px] font-semibold text-teal-800">
          Política {version}
          {breakdown.reference_date ? ` • Ref. ${breakdown.reference_date}` : ""}
        </span>
      </div>

      <dl className="mt-2.5 grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
        <div>
          <dt className="text-[11px] text-slate-500">Atividade / Estrutura</dt>
          <dd className="font-semibold text-slate-900">
            {activity} • {structure}
          </dd>
        </div>
        <div>
          <dt className="text-[11px] text-slate-500">Peso-base</dt>
          <dd className="font-semibold text-slate-900">
            {breakdown.base_weight !== undefined ? `${breakdown.base_weight} pts` : "-"}
          </dd>
        </div>
        <div>
          <dt className="text-[11px] text-slate-500">Idade / Fator biológico</dt>
          <dd className="font-semibold text-slate-900">
            {breakdown.age_days !== null && breakdown.age_days !== undefined
              ? `${breakdown.age_days} d`
              : "Sem data"}{" "}
            ({breakdown.age_factor !== undefined ? `×${breakdown.age_factor.toFixed(2)}` : "-"})
          </dd>
        </div>
        <div>
          <dt className="text-[11px] text-slate-500">Fator de gerador</dt>
          <dd className="font-semibold text-slate-900">
            {breakdown.generator_multiplier !== undefined
              ? `×${breakdown.generator_multiplier.toFixed(2)}`
              : "-"}
          </dd>
        </div>
        <div>
          <dt className="text-[11px] text-slate-500">Bônus de queda ativa</dt>
          <dd className="font-semibold text-slate-900">
            {breakdown.outage_bonus !== undefined ? `+${breakdown.outage_bonus} pts` : "0 pts"}
          </dd>
        </div>
        <div>
          <dt className="text-[11px] text-slate-500">Score final</dt>
          <dd className="text-sm font-extrabold text-teal-900">
            {breakdown.final_score !== undefined ? `${breakdown.final_score.toFixed(1)} / 100` : "-"}
          </dd>
        </div>
      </dl>
    </div>
  );
}
