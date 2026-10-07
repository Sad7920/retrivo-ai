import { cn } from "cn";
import Link from "next/link";

export function Wordmark({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link
      href={href}
      className={cn(
        "inline-flex items-center gap-2 rounded-pill text-sm font-medium text-foreground",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
        className
      )}
    >
      <span aria-hidden className="size-2 rounded-pill bg-primary" />
      Retrivo AI
    </Link>
  );
}
