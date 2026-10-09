import { Button } from "@/components/ui/button";

export function ThreadEmpty({
  heading,
  body,
  action,
  onAction,
}: {
  heading: string;
  body: string;
  action?: string;
  onAction?: () => void;
}) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
      <h2 className="font-display text-[28px] text-balance text-foreground">{heading}</h2>
      <p className="mt-3 max-w-sm text-muted-foreground">{body}</p>
      {action && onAction && (
        <Button type="button" className="mt-6" onClick={onAction}>
          {action}
        </Button>
      )}
    </div>
  );
}

export function ThreadSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-hidden>
      <div className="ml-auto h-10 w-2/5 animate-pulse rounded-2xl bg-veil" />
      <div className="h-24 animate-pulse rounded-row bg-veil" />
    </div>
  );
}
