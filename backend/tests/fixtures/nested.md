---
title: Routing
---

# Routing

Routing maps incoming URLs to page components.

## Dynamic Routes

A dynamic segment is created by wrapping a folder name in square brackets.

```ts
app/blog/[slug]/page.tsx
```

### Catch-all Segments

Catch-all segments match nested paths under a single route.

## Linking

Use the Link component to navigate between routes without a full reload.
