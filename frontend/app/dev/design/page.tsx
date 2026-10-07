import { notFound } from "next/navigation";

import { DesignSystemShowcase } from "./showcase";

// Dev-only. The route still exists in a production build, but it 404s there.
// See docs/decisions.md.
export const metadata = { title: "Design system — Retrivo AI", robots: { index: false } };

export default function DesignPage() {
  if (process.env.NODE_ENV === "production") {
    notFound();
  }

  return <DesignSystemShowcase />;
}
