"use client";

import { cn } from "cn";
import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, type Workspace } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
});

export function WorkspaceCard({ workspace }: { workspace: Workspace }) {
  const getApi = useApi();
  const router = useRouter();

  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [name, setName] = useState(workspace.name);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function run(action: (api: Awaited<ReturnType<typeof getApi>>) => Promise<unknown>) {
    setError(null);
    setPending(true);
    try {
      await action(await getApi());
      setRenaming(false);
      setDeleting(false);
      router.refresh();
    } catch (cause) {
      setError(
        cause instanceof ApiError && cause.status === 409
          ? "You already have a workspace with that name."
          : "Something went wrong. Check that the API is running."
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <Card className="relative transition-colors hover:border-border-strong">
        <CardHeader>
          <CardTitle>
            <Link
              href={`/app/w/${workspace.id}`}
              className="rounded-row after:absolute after:inset-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              {workspace.name}
            </Link>
          </CardTitle>
          <CardAction>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Actions for ${workspace.name}`}
                  className="relative z-10"
                >
                  <MoreHorizontal aria-hidden />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setRenaming(true)}>Rename</DropdownMenuItem>
                <DropdownMenuItem
                  onSelect={() => setDeleting(true)}
                  className="text-error focus:text-error"
                >
                  Delete
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </CardAction>
        </CardHeader>
        <CardContent>
          <p className={cn("text-xs text-subtle-foreground")}>
            Created {DATE_FORMAT.format(new Date(workspace.created_at))}
          </p>
        </CardContent>
      </Card>

      <Dialog open={renaming} onOpenChange={setRenaming}>
        <DialogContent showCloseButton={false}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void run((api) => api.renameWorkspace(workspace.id, name.trim()));
            }}
            className="flex flex-col gap-4"
          >
            <DialogHeader>
              <DialogTitle>Rename workspace</DialogTitle>
              <DialogDescription>
                Documents and conversations are unaffected.
              </DialogDescription>
            </DialogHeader>
            <div className="flex flex-col gap-2">
              <Label htmlFor={`rename-${workspace.id}`}>Name</Label>
              <Input
                id={`rename-${workspace.id}`}
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoFocus
                required
                maxLength={120}
              />
              {error && <p className="text-xs text-error">{error}</p>}
            </div>
            <DialogFooter>
              <Button type="button" variant="secondary" onClick={() => setRenaming(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={pending || name.trim().length === 0}>
                {pending ? "Saving…" : "Save"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={deleting} onOpenChange={setDeleting}>
        <DialogContent showCloseButton={false}>
          <DialogHeader>
            <DialogTitle>Delete “{workspace.name}”?</DialogTitle>
            <DialogDescription>
              This removes the workspace and everything in it. It cannot be undone.
            </DialogDescription>
          </DialogHeader>
          {error && <p className="text-xs text-error">{error}</p>}
          <DialogFooter>
            <Button variant="secondary" onClick={() => setDeleting(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive-solid"
              disabled={pending}
              onClick={() => void run((api) => api.deleteWorkspace(workspace.id))}
            >
              {pending ? "Deleting…" : "Delete workspace"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
