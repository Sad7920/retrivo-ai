import { cn } from "cn";
import Link from "next/link";

export function Wordmark({
  href = "/",
  className,
  onClick,
}: {
  href?: string;
  className?: string;
  onClick?: () => void;
}) {
  return (
    <Link
      href={href}
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-2 rounded-pill text-sm font-medium text-foreground",
        "focus-ring",
        className
      )}
    >
      <span aria-hidden className="size-2 rounded-pill bg-primary" />
      Retrivo AI
    </Link>
  );
}
