import { ArrowDown, ArrowUp, Minus } from "lucide-react";

import { formatScore } from "@/lib/debug-candidate";
import { rankDelta } from "@/lib/rank-delta";
import { cn } from "cn";

export function RankCell({
  rank,
  score,
  earlier,
}: {
  rank: number | null;
  score: number | null;
  earlier: number | null;
}) {
  return (
    <td className="px-2 py-2 text-right">
      <span className="block font-mono text-xs tabular-nums text-foreground">{rank ?? "—"}</span>
      <span className="mt-0.5 block font-mono text-micro tabular-nums text-muted-foreground">
        {formatScore(score)}
      </span>
      <RankArrow earlier={earlier} later={rank} />
    </td>
  );
}

function RankArrow({ earlier, later }: { earlier: number | null; later: number | null }) {
  const change = rankDelta(earlier, later);
  if (change.direction === "none") return null;
  if (change.direction === "flat") {
    return (
      <span className="mt-0.5 inline-flex items-center font-mono text-micro text-muted-foreground">
        <Minus className="size-3" aria-hidden />
        <span className="sr-only">Same rank</span>
      </span>
    );
  }
  const improved = change.direction === "up";
  const label = improved
    ? `Up ${change.places} from rank ${earlier}`
    : `Down ${change.places} from rank ${earlier}`;
  return (
    <span
      className={cn(
        "mt-0.5 inline-flex items-center gap-0.5 font-mono text-micro tabular-nums",
        improved ? "text-success" : "text-muted-foreground"
      )}
    >
      {improved ? <ArrowUp className="size-3" aria-hidden /> : <ArrowDown className="size-3" aria-hidden />}
      {change.places}
      <span className="sr-only">{label}</span>
    </span>
  );
}
