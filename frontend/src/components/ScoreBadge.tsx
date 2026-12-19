export function ScoreBadge({ score, hasOutage }: { score: number; hasOutage?: boolean }) {
  let classes = "bg-emerald-100 text-emerald-800 border-emerald-200";
  if (hasOutage) {
    classes = "bg-red-600 text-white border-red-700 animate-pulse";
  } else if (score >= 70) {
    classes = "bg-red-100 text-red-800 border-red-200";
  } else if (score >= 40) {
    classes = "bg-amber-100 text-amber-800 border-amber-200";
  }

  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold ${classes}`}>
      {score.toFixed(0)} pts
    </span>
  );
}
