import { cva } from "class-variance-authority";
import type { KeyboardEvent } from "react";

const underlineTab = cva("focus-ring -mb-px border-b-2 px-3 text-sm", {
  variants: {
    active: {
      true: "border-primary font-medium text-link",
      false: "border-transparent text-muted-foreground hover:text-foreground",
    },
    density: {
      compact: "py-2",
      regular: "py-3",
    },
  },
});

/** Arrow keys move across tabs in a tablist and select the one that receives focus. */
export function onTabListKeyDown(event: KeyboardEvent<HTMLDivElement>) {
  const tabs = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
  const index = tabs.indexOf(event.target as HTMLButtonElement);
  if (index < 0 || tabs.length === 0) return;

  let next = -1;
  if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
  else if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = tabs.length - 1;
  if (next < 0) return;

  event.preventDefault();
  const tab = tabs[next];
  if (!tab) return;
  tab.focus();
  tab.click();
}

export function UnderlineTab({
  active,
  density,
  id,
  panelId,
  onClick,
  children,
}: {
  active: boolean;
  density: "compact" | "regular";
  id?: string;
  panelId?: string;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      role="tab"
      id={id}
      aria-selected={active}
      aria-controls={panelId}
      onClick={onClick}
      className={underlineTab({ active, density })}
    >
      {children}
    </button>
  );
}
