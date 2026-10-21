import { cva, type VariantProps } from "class-variance-authority";

const stageTagVariants = cva("text-label rounded-pill px-1.5 py-0.5", {
  variants: {
    kind: {
      vector: "bg-primary-tint text-chip-text",
      bm25: "bg-muted text-muted-foreground",
      fused: "border border-border-strong bg-muted text-foreground",
      rerank: "bg-primary text-primary-foreground",
      muted: "border border-border text-muted-foreground",
    },
  },
});

export type StageKind = NonNullable<VariantProps<typeof stageTagVariants>["kind"]>;

export function StageTag({ kind, children }: { kind: StageKind; children: string }) {
  return <span className={stageTagVariants({ kind })}>{children}</span>;
}
