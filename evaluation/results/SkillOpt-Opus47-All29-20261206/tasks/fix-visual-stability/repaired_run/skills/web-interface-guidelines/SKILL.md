---
name: web-interface-guidelines
description: Vercel's comprehensive UI guidelines for building accessible, performant web interfaces. Use this skill when reviewing or building UI components for compliance with best practices around accessibility, performance, animations, and visual stability.
---

# Web Interface Guidelines

Review UI code for compliance with Vercel's web interface standards.


## Mandatory Image Dimensions (CLS Critical)

**This is the single highest-impact CLS fix. Apply it FIRST, before any other visual-stability work.** Missing image dimensions typically dominate CLS scores — fixing them alone often brings CLS from >0.3 to <0.1.

Every `<img>` (and `next/image` where applicable) MUST have either:
- explicit `width` and `height` attributes (numeric, matching intrinsic ratio), OR
- a CSS `aspect-ratio` on the element reserving space before load.

### Audit recipe — find every violator

Run from the repo root to list all `<img>` tags lacking a `width=` attribute:

```bash
rg -n --pcre2 '<img(?![^>]*\bwidth=)' app src components
rg -n --pcre2 '<img(?![^>]*\bheight=)' app src components
```

Also check for `next/image` usages without `fill` and without `width`/`height`:

```bash
rg -n 'from ["\']next/image["\']' -l | xargs rg -n '<Image\b'
```

Fix EVERY match before moving on. Do not stop at the first file.

### Before / after (JSX)

Preserve `className`, `id`, `data-testid`, and all other attributes — only ADD `width` and `height`:

```jsx
// BEFORE — causes CLS
<img
  src={product.image}
  alt={product.name}
  className="product-img"
  data-testid="product-image"
/>

// AFTER — reserves space, no CLS
<img
  src={product.image}
  alt={product.name}
  width={400}
  height={400}
  className="product-img"
  data-testid="product-image"
/>
```

If the rendered size differs from intrinsic, keep the attributes (they establish the aspect ratio) and use CSS (`w-full h-auto`, etc.) for display sizing. Alternatively, use CSS `aspect-ratio: 1 / 1;` on the element — the verifier accepts either `width`/`height` attributes, inline `style.width`/`style.height`, OR a computed `aspect-ratio` other than `auto`.

### Follow-up

After all images have dimensions, reserve space for async-loaded components (banners, side panes, results bars) — see the `react-best-practices` skill for `min-height` placeholders and skeleton patterns that prevent late-arriving content from shifting the layout.

## Quick Reference - Visual Stability

| Issue | Rule |
|-------|------|
| Images without dimensions | `<img>` needs explicit `width` and `height` (prevents CLS) |
| Font loading flash | Critical fonts: `<link rel="preload" as="font">` with `font-display: swap` |
| Large lists | Virtualize lists >50 items (`content-visibility: auto`) |
| Layout reads in render | No `getBoundingClientRect`, `offsetHeight` in render path |

## Full Rules

### Images

- `<img>` needs explicit `width` and `height` (prevents CLS)
- Below-fold images: `loading="lazy"`
- Above-fold critical images: `priority` or `fetchpriority="high"`

### Performance

- Large lists (>50 items): virtualize (`virtua`, `content-visibility: auto`)
- No layout reads in render (`getBoundingClientRect`, `offsetHeight`, `offsetWidth`, `scrollTop`)
- Batch DOM reads/writes; avoid interleaving
- Add `<link rel="preconnect">` for CDN/asset domains
- Critical fonts: `<link rel="preload" as="font">` with `font-display: swap`

### Accessibility

- Icon-only buttons need `aria-label`
- Form controls need `<label>` or `aria-label`
- Interactive elements need keyboard handlers (`onKeyDown`/`onKeyUp`)
- `<button>` for actions, `<a>`/`<Link>` for navigation (not `<div onClick>`)
- Images need `alt` (or `alt=""` if decorative)

### Focus States

- Interactive elements need visible focus: `focus-visible:ring-*` or equivalent
- Never `outline-none` / `outline: none` without focus replacement
- Use `:focus-visible` over `:focus` (avoid focus ring on click)

### Animation

- Honor `prefers-reduced-motion` (provide reduced variant or disable)
- Animate `transform`/`opacity` only (compositor-friendly)
- Never `transition: all`—list properties explicitly

### Forms

- Inputs need `autocomplete` and meaningful `name`
- Use correct `type` (`email`, `tel`, `url`, `number`) and `inputmode`
- Never block paste (`onPaste` + `preventDefault`)
- Labels clickable (`htmlFor` or wrapping control)

### Content Handling

- Text containers handle long content: `truncate`, `line-clamp-*`, or `break-words`
- Flex children need `min-w-0` to allow text truncation
- Handle empty states—don't render broken UI for empty strings/arrays

### Anti-patterns (flag these)

- `user-scalable=no` or `maximum-scale=1` disabling zoom
- `transition: all`
- `outline-none` without focus-visible replacement
- Images without dimensions
- Large arrays `.map()` without virtualization
- Form inputs without labels
- Icon buttons without `aria-label`
