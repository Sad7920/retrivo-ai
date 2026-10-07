"use client";

import { useState } from "react";

import { CitationChip } from "@/components/retrivo/citation-chip";
import { AssistantMessage, UserMessage } from "@/components/retrivo/message";
import { RefusalCard } from "@/components/retrivo/refusal-card";
import { SourceCard, Supporting } from "@/components/retrivo/source-card";
import { StatusBadge } from "@/components/retrivo/status-badge";
import { ThemeToggle } from "@/components/theme-toggle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-4 border-t border-border pt-8">
      <h2 className="text-label text-subtle-foreground">{title}</h2>
      {children}
    </section>
  );
}

function Swatch({ name, className }: { name: string; className: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className={`h-14 rounded-row border border-border ${className}`} />
      <span className="font-mono text-xs text-muted-foreground">{name}</span>
    </div>
  );
}

const SURFACES = [
  { name: "background", className: "bg-background" },
  { name: "surface", className: "bg-surface" },
  { name: "surface-raised", className: "bg-surface-raised" },
  { name: "sidebar", className: "bg-sidebar" },
  { name: "border", className: "bg-border" },
  { name: "border-strong", className: "bg-border-strong" },
];

const BRAND = [
  { name: "primary", className: "bg-primary" },
  { name: "primary-hover", className: "bg-primary-hover" },
  { name: "primary-tint", className: "bg-primary-tint" },
  { name: "primary-border", className: "bg-primary-border" },
  { name: "link", className: "bg-link" },
  { name: "user-bubble", className: "bg-user-bubble" },
];

const STATUS = [
  { name: "success", className: "bg-success" },
  { name: "success-tint", className: "bg-success-tint" },
  { name: "warning", className: "bg-warning" },
  { name: "warning-tint", className: "bg-warning-tint" },
  { name: "error", className: "bg-error" },
  { name: "error-tint", className: "bg-error-tint" },
];

const TEXT_TOKENS = [
  { name: "foreground", className: "text-foreground" },
  { name: "muted-foreground", className: "text-muted-foreground" },
  { name: "subtle-foreground", className: "text-subtle-foreground" },
  { name: "link", className: "text-link" },
  { name: "chip-text", className: "text-chip-text" },
];

export function DesignSystemShowcase() {
  const [activeChip, setActiveChip] = useState(2);

  return (
    <main className="mx-auto w-full max-w-4xl px-6 py-12">
      <header className="flex items-start justify-between gap-6">
        <div>
          <h1 className="font-display text-[32px] text-foreground">Design system</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            The visual test for every token and component. Toggle the theme and check that
            nothing shifts meaning. Canonical reference:{" "}
            <span className="font-mono text-xs">docs/design/DESIGN.md</span>.
          </p>
        </div>
        <ThemeToggle />
      </header>

      <div className="mt-10 flex flex-col gap-10">
        <Section title="Surfaces and lines">
          <div className="grid grid-cols-3 gap-4 sm:grid-cols-6">
            {SURFACES.map((token) => (
              <Swatch key={token.name} {...token} />
            ))}
          </div>
        </Section>

        <Section title="Citation blue">
          <div className="grid grid-cols-3 gap-4 sm:grid-cols-6">
            {BRAND.map((token) => (
              <Swatch key={token.name} {...token} />
            ))}
          </div>
        </Section>

        <Section title="Status">
          <div className="grid grid-cols-3 gap-4 sm:grid-cols-6">
            {STATUS.map((token) => (
              <Swatch key={token.name} {...token} />
            ))}
          </div>
        </Section>

        <Section title="Text tokens">
          <div className="flex flex-col gap-1.5">
            {TEXT_TOKENS.map((token) => (
              <p key={token.name} className={`text-sm ${token.className}`}>
                {token.name} — the quick brown fox jumps over the lazy dog
              </p>
            ))}
          </div>
        </Section>

        <Section title="Type scale">
          <div className="flex flex-col gap-5">
            <div>
              <p className="text-label text-subtle-foreground">
                Source Serif 4 / 300 / hero 52px
              </p>
              <p className="font-display mt-1 text-[52px] text-foreground">
                Answers grounded in your documents.
              </p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">
                Source Serif 4 / 300 / page title 32px
              </p>
              <p className="font-display mt-1 text-[32px] text-foreground">Your workspaces</p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">
                Source Serif 4 / 300 / empty state 22px
              </p>
              <p className="font-display mt-1 text-[22px] text-foreground">Nothing here yet</p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">Inter / 400 / answer 16px / 1.6</p>
              <p className="mt-1 text-answer text-foreground">
                Retrieval runs twice: a dense vector pass and a lexical BM25 pass, fused before
                reranking. Every sentence that makes a claim carries a citation.
              </p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">Inter / 400 / UI 14px / 1.45</p>
              <p className="mt-1 text-sm text-foreground">
                Interface copy, list rows, buttons and form labels.
              </p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">Inter / 400 / caption 12px</p>
              <p className="mt-1 text-xs text-muted-foreground">Created 7 October 2026</p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">
                JetBrains Mono / 13px / tabular numerals
              </p>
              <p className="mt-1 font-mono text-[13px] tabular-nums text-foreground">
                vector 0.8421 · bm25 0.6310 · rerank 0.9104 · 182 ms
              </p>
            </div>
            <div>
              <p className="text-label text-subtle-foreground">
                JetBrains Mono / 11px / uppercase label
              </p>
              <p className="text-label mt-1 text-foreground">Page 4 · Paragraph 2</p>
            </div>
          </div>
        </Section>

        <Section title="Buttons">
          <div className="flex flex-wrap items-center gap-3">
            <Button>Primary action</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="destructive">Delete workspace</Button>
            <Button variant="destructive-solid">Yes, delete it</Button>
            <Button variant="link">A text link</Button>
            <Button disabled>Disabled</Button>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm">Small</Button>
            <Button size="default">Default</Button>
            <Button size="lg">Large</Button>
            <Button size="icon" aria-label="Icon button">
              <span aria-hidden>+</span>
            </Button>
          </div>
        </Section>

        <Section title="Input and card">
          <div className="grid gap-6 sm:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor="demo-input">Workspace name</Label>
              <Input id="demo-input" placeholder="Q3 research" />
              <p className="text-xs text-subtle-foreground">
                12px radius, hairline border, 2px primary focus ring.
              </p>
            </div>
            <Card>
              <CardHeader>
                <CardTitle>Q3 research</CardTitle>
                <CardDescription>Created 7 October 2026</CardDescription>
              </CardHeader>
              <CardContent>
                <p className="text-sm text-muted-foreground">
                  16px radius, hairline border, subtle shadow in light mode and a stronger
                  border in dark.
                </p>
              </CardContent>
            </Card>
          </div>
        </Section>

        <Section title="Citation chips">
          <div className="flex items-center gap-2">
            {[1, 2, 3, 4].map((n) => (
              <CitationChip
                key={n}
                n={n}
                active={n === activeChip}
                onClick={() => setActiveChip(n)}
              />
            ))}
            <span className="ml-2 text-xs text-subtle-foreground">
              Click to move the active state.
            </span>
          </div>
        </Section>

        <Section title="Status badges">
          <div className="flex flex-wrap items-center gap-3">
            <StatusBadge status="ready" />
            <StatusBadge status="processing" />
            <StatusBadge status="failed" />
            <Badge variant="outline">Outline</Badge>
            <Badge variant="muted">Muted</Badge>
            <Badge>Primary</Badge>
          </div>
        </Section>

        <Section title="Tooltip and dialog">
          <div className="flex flex-wrap items-center gap-3">
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="secondary">Hover for a tooltip</Button>
              </TooltipTrigger>
              <TooltipContent>Inverted fill, both themes</TooltipContent>
            </Tooltip>

            <Dialog>
              <DialogTrigger asChild>
                <Button variant="secondary">Open a dialog</Button>
              </DialogTrigger>
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>New workspace</DialogTitle>
                  <DialogDescription>
                    20px radius, pill buttons, raised surface.
                  </DialogDescription>
                </DialogHeader>
                <div className="flex flex-col gap-2">
                  <Label htmlFor="dialog-input">Name</Label>
                  <Input id="dialog-input" placeholder="Q3 research" />
                </div>
                <DialogFooter>
                  <DialogClose asChild>
                    <Button variant="secondary">Cancel</Button>
                  </DialogClose>
                  <Button>Create</Button>
                </DialogFooter>
              </DialogContent>
            </Dialog>
          </div>
        </Section>

        <Section title="Message pair">
          <div className="flex max-w-[760px] flex-col gap-5">
            <UserMessage>What is the retention period for audit logs?</UserMessage>
            <AssistantMessage>
              <p>
                Audit logs are retained for 90 days on the standard plan{" "}
                <CitationChip n={1} /> and for 400 days on enterprise agreements{" "}
                <CitationChip n={2} active />. Deletion is irreversible once the window
                closes <CitationChip n={3} />.
              </p>
            </AssistantMessage>
          </div>
        </Section>

        <Section title="Source card">
          <SourceCard document="security-policy.pdf" meta="Page 4 · Paragraph 2">
            Logs are written to immutable storage on ingest.{" "}
            <Supporting>
              Standard-plan audit logs are retained for 90 days, after which they are purged
              permanently.
            </Supporting>{" "}
            Customers may export logs at any point during the retention window.
          </SourceCard>
        </Section>

        <Section title="Refusal card">
          <RefusalCard
            passages={[
              {
                document: "security-policy.pdf",
                locator: "Page 11 · Paragraph 1",
                excerpt:
                  "Access reviews are performed quarterly by the security team and recorded in the compliance tracker.",
              },
              {
                document: "onboarding.md",
                locator: "Getting started › Accounts · Paragraph 4",
                excerpt:
                  "New members are granted read access by default and must request elevation.",
              },
            ]}
          />
        </Section>

        <Section title="Interaction states">
          <div className="max-w-sm overflow-hidden rounded-card border border-border bg-surface">
            <button className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm text-foreground hover:bg-veil focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary">
              Row with a hover veil
            </button>
            <button className="flex w-full items-center justify-between bg-primary-tint px-4 py-2.5 text-left text-sm font-medium text-link focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary">
              Active row, primary tint
            </button>
            <button className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm text-foreground hover:bg-veil focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary">
              Tab through these to see the focus ring
            </button>
          </div>
        </Section>
      </div>
    </main>
  );
}
