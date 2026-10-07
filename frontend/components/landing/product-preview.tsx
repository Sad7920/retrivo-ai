import { CitationChip } from "@/components/retrivo/citation-chip";
import { AssistantMessage, UserMessage } from "@/components/retrivo/message";
import { RefusalCard } from "@/components/retrivo/refusal-card";

/**
 * Built from the same components the app ships, not a screenshot. If the design
 * system changes, this changes with it.
 */
export function ProductPreview() {
  return (
    <div className="rounded-dialog border border-border bg-surface p-6 shadow-card dark:border-border-strong">
      <div className="flex items-center gap-2 border-b border-border pb-4">
        <span className="text-label text-subtle-foreground">Workspace</span>
        <span className="text-sm font-medium text-foreground">Security review</span>
      </div>

      <div className="flex flex-col gap-6 pt-6">
        <UserMessage>How long are audit logs retained?</UserMessage>

        <AssistantMessage>
          <p>
            Audit logs are retained for 90 days on the standard plan{" "}
            <CitationChip n={1} /> and for 400 days under an enterprise agreement{" "}
            <CitationChip n={2} />. Once the window closes, deletion is irreversible{" "}
            <CitationChip n={3} />.
          </p>
        </AssistantMessage>

        <div className="border-t border-border pt-6">
          <UserMessage>What is the SLA for the EU region?</UserMessage>
        </div>

        <RefusalCard
          passages={[
            {
              document: "security-policy.pdf",
              locator: "Page 11 · Paragraph 1",
              excerpt:
                "Availability targets are published per product tier and reviewed each quarter.",
            },
          ]}
        />
      </div>
    </div>
  );
}
