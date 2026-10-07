import { Show } from "@clerk/nextjs";
import { FileSearch, Layers, ShieldQuestion } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { LandingNav } from "@/components/landing/nav";
import { PipelineDiagram } from "@/components/landing/pipeline-diagram";
import { ProductPreview } from "@/components/landing/product-preview";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const FEATURES = [
  {
    icon: FileSearch,
    title: "Cited answers",
    body: "Every sentence that makes a factual claim carries a citation that resolves to an exact paragraph — document, page or heading path, and the chunk text itself.",
  },
  {
    icon: ShieldQuestion,
    title: "Honest refusals",
    body: "When the retrieved evidence does not support an answer, Retrivo says so and shows the closest passages instead of inventing a plausible paragraph.",
  },
  {
    icon: Layers,
    title: "Hybrid retrieval",
    body: "Dense vectors catch paraphrase, BM25 catches exact terms and identifiers. Results are fused and reranked, with every stage visible in the debug panel.",
  },
];

function GetStartedButton() {
  return (
    <Button asChild size="lg">
      <Link href="/sign-up">Get started</Link>
    </Button>
  );
}

export default function LandingPage() {
  return (
    <>
      <LandingNav />

      <main className="flex-1">
        {/* Hero */}
        <section className="px-6 pt-40 pb-20">
          <div className="mx-auto max-w-[1200px]">
            <div className="mx-auto max-w-3xl text-center">
              <h1 className="font-display text-[clamp(2.5rem,6vw,3.5rem)] text-balance text-foreground">
                Answers grounded in your documents. Or an honest &ldquo;I don&rsquo;t
                know.&rdquo;
              </h1>
              <p className="mx-auto mt-6 max-w-xl text-[18px] leading-relaxed text-muted-foreground">
                Upload PDFs, Markdown and web pages into a workspace. Ask questions. Get
                answers with exact-paragraph citations, and a clear refusal when the evidence
                is not there.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                {/* Reading auth state is runtime data; Suspense keeps the rest
                    of the landing page prerendered. */}
                <Suspense fallback={<GetStartedButton />}>
                  <Show when="signed-in" fallback={<GetStartedButton />}>
                    <Button asChild size="lg">
                      <Link href="/app">Open your workspaces</Link>
                    </Button>
                  </Show>
                </Suspense>
                <Button asChild variant="secondary" size="lg">
                  <Link href="#how-it-works">How it works</Link>
                </Button>
              </div>
            </div>

            <div className="mx-auto mt-20 max-w-3xl">
              <ProductPreview />
            </div>
          </div>
        </section>

        {/* Features */}
        <section id="how-it-works" className="bg-surface px-6 py-24">
          <div className="mx-auto max-w-[1200px]">
            <h2 className="font-display text-[32px] text-foreground">
              Built to be checkable
            </h2>
            <p className="mt-3 max-w-xl text-[18px] leading-relaxed text-muted-foreground">
              A research tool is only useful if you can verify it. Every part of the pipeline
              is inspectable.
            </p>

            <div className="mt-12 grid gap-6 md:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, body }) => (
                <Card key={title} className="[--card-spacing:--spacing(6)]">
                  <CardHeader>
                    <Icon className="size-5 text-muted-foreground" aria-hidden />
                    <CardTitle className="mt-3">{title}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="leading-relaxed text-muted-foreground">{body}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* The one inverted band */}
        {/* In dark mode this band and the page background are the same value,
            so a hairline is what separates it. */}
        <section
          id="pipeline"
          className="border-y border-inverted-border bg-inverted px-6 py-24"
        >
          <div className="mx-auto max-w-[1200px] text-center">
            <h2 className="font-display text-[32px] text-inverted-foreground">
              Six stages, nothing hidden
            </h2>
            <p className="mx-auto mt-3 max-w-xl text-[18px] leading-relaxed text-inverted-muted">
              Each stage reports what it did, what it scored, and how it changed the ranking.
            </p>
            <div className="mt-12">
              <PipelineDiagram />
            </div>
          </div>
        </section>

        {/* Close */}
        <section className="px-6 py-24">
          <div className="mx-auto max-w-[1200px] text-center">
            <h2 className="font-display text-[32px] text-foreground">
              Start with one document
            </h2>
            <p className="mx-auto mt-3 max-w-lg text-[18px] leading-relaxed text-muted-foreground">
              Create a workspace, drop a PDF in, and ask it something you already know the
              answer to.
            </p>
            <div className="mt-8">
              <Button asChild size="lg">
                <Link href="/sign-up">Get started</Link>
              </Button>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border px-6 py-10">
        <div className="mx-auto flex max-w-[1200px] flex-col items-center justify-between gap-4 sm:flex-row">
          <p className="text-sm text-muted-foreground">
            Retrivo AI — grounded answers with citations.
          </p>
          <p className="text-xs text-subtle-foreground">
            An engineering portfolio project. Correctness over features.
          </p>
        </div>
      </footer>
    </>
  );
}
