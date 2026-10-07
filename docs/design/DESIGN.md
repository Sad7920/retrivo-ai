# Retrivo AI — Design system

This document expands the `Design system` section of `.cursor/rules/retrivo.mdc`
into a working reference. **The rules file is canonical.** If anything here
disagrees with it, the rules file wins and this document is the thing that needs
fixing.

The live implementation of every token lives in
[`frontend/app/globals.css`](../../frontend/app/globals.css). The visual test for
the whole system is the dev-only page at `/dev/design`.

---

## 1. Mood

Calm, trustworthy, compact. A research desk, not a chatbot toy.

The interface is mostly neutral. There is exactly one blue, and it is reserved for
things the user can act on or things that are currently active. Status colors
(green, amber, red) appear only when they carry meaning — never as decoration.

Layout and component ideas are borrowed from Perplexity (app layout, chips,
composer), Voiceflow (pill buttons, chat bubbles, serif display), ChatGPT (sidebar
rows, hover veils), Together AI (mono labels and tags), and General Intelligence
Company (hairline borders, frosted nav pill). The tokens below always override
anything borrowed.

---

## 2. Color tokens

Every value is a design token. Components reference tokens through Tailwind
utilities (`bg-surface`, `text-text-muted`, `border-border-strong`) and never
through a literal hex value.

### 2.1 Surfaces

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `background` | `#F8FAFC` | `#0B1220` | Page background |
| `surface` | `#FFFFFF` | `#111A2E` | Cards, composer, panels |
| `surface-raised` | `#FFFFFF` | `#162036` | Popovers, dialogs, dropdowns |
| `sidebar` | `#F1F5F9` | `#0E1627` | The 260px app sidebar |

`surface` and `surface-raised` are identical in light mode — depth there comes from
the shadow, not the fill. In dark mode they differ, because dark surfaces separate
by lightness rather than by shadow.

### 2.2 Lines

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `border` | `#E2E8F0` | `#1E293B` | Default hairline on every surface |
| `border-strong` | `#CBD5E1` | `#334155` | Secondary button outlines, dark-mode elevation |

### 2.3 Text

| Token | Utility | Light | Dark | Used for |
| --- | --- | --- | --- | --- |
| `text` | `text-foreground` | `#0F172A` | `#E2E8F0` | Body and headings |
| `text-muted` | `text-muted-foreground` | `#475569` | `#94A3B8` | Secondary copy, metadata |
| `text-subtle` | `text-subtle-foreground` | `#64748B` | `#8493A8` | Placeholders, captions |

The utility names are shadcn's, because its primitives reference them directly.
One set of values, one set of class names, no duplicate definitions.

Never use pure `#000`. Never fake a lighter text color with opacity — pick the next
token down instead, so contrast stays predictable across both themes.

### 2.4 Primary (Citation Blue)

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `primary` | `#2563EB` | `#2563EB` | Primary fill, focus ring |
| `primary-hover` | `#1D4ED8` | `#1D4ED8` | Primary fill on hover |
| `primary-fg` | `#FFFFFF` | `#FFFFFF` | Text on a primary fill |
| `accent` (link text) | `#1D4ED8` | `#60A5FA` | Links, active nav text |
| `primary-tint` | `#EFF6FF` | `#172554` | Chip fill, active nav fill |
| `primary-border` | `#BFDBFE` | `#1E3A8A` | Chip and tinted-surface borders |
| `chip-text` | `#1D4ED8` | `#93C5FD` | Citation chip label |

The primary fill is the same blue in both themes deliberately: it is the one
constant the eye can anchor on when switching modes.

Blue appears in exactly five places:

1. The single primary action in a view
2. The active nav item or active tab
3. The active citation chip
4. Links
5. Focus rings

Anywhere else, it is a bug.

### 2.5 Status

| Token | Light | Dark |
| --- | --- | --- |
| `success` | `#16A34A` | `#22C55E` |
| `success-tint` | `#F0FDF4` | `#0F2A1B` |
| `warning` | `#F59E0B` | `#FBBF24` |
| `warning-tint` | `#FFFBEB` | `#2A2310` |
| `warning-border` | `#FCD34D` | `#5A4614` |
| `error` | `#DC2626` | `#EF4444` |
| `error-tint` | `#FEF2F2` | `#2D1517` |

### 2.6 Utility

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `citation-highlight` | `rgba(250,204,21,0.25)` | `rgba(250,204,21,0.25)` | The supporting passage inside a source card |
| `hover-veil` | `rgba(15,23,42,0.05)` | `rgba(226,232,240,0.06)` | Hover state on rows and ghost controls |
| `user-bubble` | `#0F172A` | `#1E293B` | User message bubble fill (light text on top) |
| `tooltip-bg` | `#0F172A` | `#E2E8F0` | Inverted tooltip fill |
| `tooltip-fg` | `#F8FAFC` | `#0F172A` | Inverted tooltip text |
| `overlay` | `rgba(15,23,42,0.35)` | `rgba(2,6,16,0.6)` | Dialog and sheet scrim |

### 2.7 The inverted band

The landing page carries exactly one inverted band. It is dark in both themes, so
these four tokens are declared once and never overridden.

| Token | Value | Used for |
| --- | --- | --- |
| `inverted` | `#0B1220` | Band background |
| `inverted-fg` | `#E2E8F0` | Band headings and stage labels |
| `inverted-muted` | `#94A3B8` | Band body copy and arrows |
| `inverted-border` | `#334155` | Band hairlines |

In dark mode the band and the page background are the same value, so the band's
top and bottom hairlines are what separate it from the sections around it.

The citation highlight is identical in both themes. It is the one place where a
value is intentionally theme-independent, because it marks *the same words* in the
source text and should read the same way regardless of mode.

---

## 3. Type

Three families, each with one job.

### 3.1 Inter — all UI

Weights **400 and 500 only**. Tracking 0, tightening to `-0.01em` at 18px and above.

| Role | Size / line-height | Weight |
| --- | --- | --- |
| Answer body | 16px / 1.6 | 400 |
| UI text | 14px / 1.45 | 400 |
| UI emphasis, buttons, labels | 14px / 1.45 | 500 |
| Caption | 12px / 1.4 | 400 |
| Card and dialog headings | 18px / 1.4 | 500 |

### 3.2 Source Serif 4 — display only

Weight **300 only**. Tracking `-0.02em`, line-height 1.15. **Never below 22px, never
bolder than 300.**

| Role | Size |
| --- | --- |
| Landing hero | 48–56px |
| Page title | 32px |
| Empty-state heading | 22–32px |

The serif signals "this is a document product." Using it at small sizes or heavier
weights turns it into decoration, which defeats the point.

### 3.3 JetBrains Mono — machine values

12–13px. Citation chips, retrieval scores, stage labels, timings, code.

Labels are uppercase 11px with `+0.04em` tracking. Anything numeric that appears in
a column — scores, timings, ranks — uses **tabular numerals** so digits line up.

---

## 4. Shape, spacing, layout

### 4.1 Spacing

4px base unit. Two densities:

| | Element gap | Card padding | Section gap |
| --- | --- | --- | --- |
| **App** (compact) | 8px | 16px | 24px |
| **Landing** (comfortable) | 16px | 24px | 80–120px |

Landing content is capped at 1200px.

### 4.2 Radii

| Token | Value | Applies to |
| --- | --- | --- |
| `pill` | 9999px | Buttons, chips, badges |
| `input` | 12px | Inputs, textareas |
| `sm` | 12px | Small cards, list rows |
| `card` | 16px | Cards, composer |
| `dialog` | 20px | Dialogs, sheets, large surfaces |

### 4.3 Elevation

1px hairline borders are the primary way surfaces are defined. Shadow is secondary.

| Surface | Shadow |
| --- | --- |
| Buttons | **none, ever** |
| Cards | `0 1px 2px rgba(15,23,42,0.06)` |
| Popovers, dialogs | `0 8px 24px rgba(15,23,42,0.12)` |

In dark mode, shadows read as mud. Use `border-strong` to separate raised surfaces
instead.

### 4.4 App layout

```
+--------+---------------------------+-----------------+
| 260px  |  chat column, max 760px   |     380px       |
| sidebar|  centered                 |  Sources /      |
|        |                           |  Documents      |
+--------+---------------------------+-----------------+
```

On mobile the sidebar and the right panel both become sheets.

---

## 5. Interaction

| State | Treatment |
| --- | --- |
| Hover (rows, ghost controls) | `hover-veil` fill |
| Focus (everything interactive) | 2px `primary` ring, 2px offset |
| Active nav item | `primary-tint` fill, `accent` text |
| Active tab | 2px `primary` underline dash |

Every interactive element gets a visible focus ring. No exceptions, including icon
buttons and sidebar rows.

---

## 6. Components

### 6.1 Buttons

Minimum height 36px, Inter 14px/500, pill radius, **no shadow**.

| Variant | Fill | Border | Text |
| --- | --- | --- | --- |
| Primary | `primary`, `primary-hover` on hover | none | `primary-fg` |
| Secondary | transparent | 1px `border-strong` | `text` |
| Ghost | transparent, `hover-veil` on hover | none | `text` |
| Destructive | transparent | 1px `border-strong` | `error` |

One primary button per view. A destructive action is a secondary button with error
text; only the final confirm inside a delete dialog may be a filled `error` button.

### 6.2 Messages

**User** — right-aligned bubble, 20px radius, max 80% of the column, `user-bubble`
fill with light text.

**Assistant** — no bubble. Full column width, 16px / 1.6, citation chips inline.
The asymmetry is deliberate: the answer is the document, not a chat turn.

### 6.3 Composer

A surface card (16px radius, hairline border) holding an auto-growing textarea and a
36px circular primary send button. It should be the largest interactive element on
screen.

### 6.4 Citation chip

Pill, 22px tall, JetBrains Mono 12px.

| State | Fill | Border | Text |
| --- | --- | --- | --- |
| Default | `primary-tint` | `primary-border` | `chip-text` |
| Active | `primary` | `primary` | `primary-fg` |

### 6.5 Source panel

A surface card. Header carries the document name, then a mono meta line
(`PAGE 4` for PDFs, or `SECTION Introduction › Scope` for Markdown and web), then
`PARAGRAPH n`. Below that, the full chunk text with `citation-highlight` behind the
specific supporting passage.

### 6.6 Status badges

Pill with a tint fill, a dot glyph, and text. **Always text plus glyph — never color
alone.**

| Status | Fill | Dot / glyph | Text |
| --- | --- | --- | --- |
| Ready | `success-tint` | `success` dot | `success` |
| Processing | neutral tint | spinner | `text-muted` |
| Failed | `error-tint` | `error` dot | `error` |

### 6.7 Refusal card

The visual home of "insufficient evidence," which is a **successful** state.

- `warning-tint` fill, 1px `warning-border`, 16px radius
- Amber `circle-alert` icon
- Heading in Inter 500 18px
- The fixed refusal message
- A "Closest passages" list labelled `related but insufficient`

**Never red. Never an error toast.** A refusal is the system working correctly.

### 6.8 Debug panel

Dense table, 13px, tabular numerals.

Stage tags are uppercase mono pills: `VECTOR` in `primary-tint`, `BM25` in slate
tint, `FUSED` in slate, `RERANK` in `primary`. Rank-change arrows are neutral, with
`success` used only when the rank improved. The timings bar uses tonal slate steps
with the rerank stage in `primary`.

### 6.9 Tooltips and dialogs

Tooltips are inverted (`tooltip-bg` / `tooltip-fg`). Dialogs use 20px radius and
pill buttons.

### 6.10 Landing page only

A frosted floating nav pill (backdrop blur, hairline border). Serif hero headline. A
product preview built from the real components, never a screenshot. Alternating
`background` / `surface` bands. Exactly **one** inverted dark band (`#0B1220`)
carrying the pipeline diagram.

---

## 7. Do

- Define surfaces with 1px hairline borders first, shadow second.
- Keep one primary action per view.
- Pair every status color with text and a glyph.
- Use tabular numerals for anything that appears in a numeric column.
- Give every interactive element a 2px primary focus ring with 2px offset.
- Treat a refusal as a success state, in amber.

## 8. Don't

- Don't use pure `#000`, or opacity, for body text.
- Don't use font weights above 500.
- Don't use Source Serif 4 at any weight but 300, or at any size below 22px.
- Don't add accent hues beyond the primary blue and the three status colors.
- Don't use status colors decoratively.
- Don't put a shadow on a button.
- Don't use a blue fill for a secondary action.
- Don't use gradients.
- Don't hard-code a hex value in a component — add a token instead.
