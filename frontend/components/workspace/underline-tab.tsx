import { cva } from "class-variance-authority";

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
