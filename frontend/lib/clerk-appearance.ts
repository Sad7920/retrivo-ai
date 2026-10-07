import type { ClerkProvider } from "@clerk/nextjs";
import type { ComponentProps } from "react";

type Appearance = NonNullable<ComponentProps<typeof ClerkProvider>["appearance"]>;

/**
 * Clerk's components are styled through class names rather than colour values,
 * so they resolve the same design tokens as the rest of the app and follow the
 * dark-mode override automatically. No hex values live here.
 */
export const clerkAppearance: Appearance = {
  options: {
    socialButtonsVariant: "blockButton",
    shimmer: false,
  },
  variables: {
    fontSize: "14px",
    borderRadius: "12px",
  },
  elements: {
    rootBox: "w-full",
    cardBox: "shadow-none",
    card: "bg-surface border border-border rounded-dialog shadow-card p-6",
    header: "gap-1",
    headerTitle: "font-display text-[22px] text-foreground",
    headerSubtitle: "text-muted-foreground text-sm",

    socialButtonsBlockButton:
      "border border-border-strong rounded-pill min-h-9 text-sm font-medium text-foreground hover:bg-veil",
    socialButtonsBlockButtonText: "text-foreground font-medium",

    dividerLine: "bg-border",
    dividerText: "text-subtle-foreground text-xs",

    formFieldLabel: "text-foreground text-sm font-medium",
    formFieldInput:
      "bg-surface border border-border rounded-input text-sm text-foreground placeholder:text-subtle-foreground",
    formFieldInputShowPasswordButton: "text-muted-foreground hover:text-foreground",

    formButtonPrimary:
      "bg-primary hover:bg-primary-hover text-primary-foreground rounded-pill min-h-9 text-sm font-medium normal-case shadow-none after:hidden",
    formButtonReset: "text-muted-foreground hover:text-foreground rounded-pill",

    footer: "bg-transparent",
    footerAction: "bg-transparent",
    footerActionText: "text-muted-foreground text-sm",
    footerActionLink: "text-link font-medium hover:underline",

    identityPreview: "bg-surface border border-border rounded-row",
    identityPreviewText: "text-foreground",
    identityPreviewEditButton: "text-link",

    otpCodeFieldInput: "border border-border rounded-input text-foreground",

    userButtonAvatarBox: "size-7",
    userButtonPopoverCard:
      "bg-surface-raised border border-border rounded-dialog shadow-popover",
    userButtonPopoverMain: "bg-transparent",
    userButtonPopoverActionButton: "text-foreground hover:bg-veil rounded-row",
    userButtonPopoverActionButtonText: "text-foreground text-sm",
    userButtonPopoverActionButtonIcon: "text-muted-foreground",
    userButtonPopoverFooter: "hidden",

    badge: "bg-primary-tint text-chip-text border border-primary-border rounded-pill",
    alert: "bg-warning-tint border border-warning-border rounded-card",
    alertText: "text-foreground text-sm",
    formFieldErrorText: "text-error text-xs",
  },
};
