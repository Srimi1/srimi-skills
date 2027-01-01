# Code-Native 5-Act Choreography Patterns

Drop-in HTML/CSS/JS patterns for [`cinematic-web`](../SKILL.md). Adapt class names and tokens to React, Next.js, Astro, Svelte, Vue, or plain HTML without changing the invariants.

## 1. Progressive Enhancement Gate (No-JS Safe)

Add `.js-motion-ready` synchronously in a tiny inline `<head>` script (or root layout effect). Never hide content with an unguarded root `opacity: 0`.

```html
<script>document.documentElement.classList.add('js-motion-ready');</script>
```

```css
:root {
  --cw-bg: #f8fafc;
  --cw-surface: #ffffff;
  --cw-ink: #0f172a;
  --cw-muted: #475569;
  --cw-accent: #0d9488;
  --cw-accent-ink: #0f766e;
  --cw-ease-out: cubic-bezier(0.22, 1, 0.36, 1);
  --cw-ease-camera: cubic-bezier(0.45, 0, 0.55, 1);
}

/* Visible by default without JS */
.cw-reveal { opacity: 1; transform: none; filter: none; }
.js-motion-ready .cw-reveal {
  opacity: 0;
  transform: translate3d(0, 18px, 0);
  filter: blur(4px);
  transition: opacity 900ms var(--cw-ease-out),
              transform 900ms var(--cw-ease-out),
              filter 900ms var(--cw-ease-out);
}
.js-motion-ready .cw-reveal.is-settled {
  opacity: 1;
  transform: translate3d(0, 0, 0);
  filter: blur(0);
}
```

## 2. Hero Camera Push (Act 1) & Reserved-Height Sticky Track (Act 3)

Keep `h1` real HTML and unpainted-delay-free. Reserve sticky track height up front so Cumulative Layout Shift stays `0`.

```css
.cw-track {
  position: relative;
  min-height: 210vh; /* desktop scrub distance */
}
.cw-sticky {
  position: sticky;
  top: 0;
  min-height: 100svh;
  display: grid;
  align-items: center;
  overflow: clip;
}
.cw-camera {
  transform: scale(calc(1 + var(--p, 0) * 0.14)) translate3d(0, calc(var(--p, 0) * -28px), 0);
  transform-origin: center 42%;
  will-change: transform;
  transition: transform 120ms linear;
}
.cw-report-card {
  transform: perspective(1200px)
             translate3d(0, calc((1 - var(--p, 1)) * 42px), 0)
             rotateX(calc((1 - var(--p, 1)) * 8deg));
  box-shadow: 0 24px 64px rgba(15, 23, 42, calc(0.08 + var(--p, 1) * 0.10));
}
```

## 3. SVG Self-Drawing Path & Pulsing Missing Nodes (Acts 2 & 4)

Use `pathLength="1"` so `stroke-dashoffset` stays normalized regardless of viewport scale. Keep pulse restrained on missing nodes only.

```css
.cw-path {
  fill: none;
  stroke: var(--cw-accent);
  stroke-width: 2.5;
  stroke-dasharray: 1;
  stroke-dashoffset: calc(1 - var(--p, 1));
}
.cw-node--known { fill: var(--cw-accent); }
.cw-node--gap {
  fill: var(--cw-surface);
  stroke: var(--cw-accent-ink);
  stroke-width: 2.5;
  animation: cw-gap-pulse 2.8s var(--cw-ease-camera) infinite;
}
@keyframes cw-gap-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.55; }
}
```

*For book page-turn / fan-out cards (Act 4):*

```css
.cw-page-turn {
  transform-origin: left center;
  transform: perspective(1400px) rotateY(calc((1 - var(--p, 1)) * -18deg));
}
.cw-path-card {
  min-height: 44px;
  transition: transform 320ms var(--cw-ease-out), border-color 320ms var(--cw-ease-out), box-shadow 320ms var(--cw-ease-out);
}
.cw-path-card:hover,
.cw-path-card:focus-visible {
  transform: translate3d(0, -6px, 0);
  border-color: var(--cw-accent);
  box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.18);
  outline: none;
}
```

## 4. Restrained Magnetic CTA (Act 5) & Touch Target Floor

```css
.cw-cta {
  min-height: 48px;
  min-width: 48px;
  padding: 12px 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transform: translate3d(var(--mx, 0px), var(--my, 0px), 0);
  transition: transform 240ms var(--cw-ease-out), box-shadow 240ms var(--cw-ease-out);
}
.cw-cta:focus-visible {
  outline: 3px solid var(--cw-accent-ink);
  outline-offset: 4px;
}
```

```js
(() => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = window.matchMedia('(pointer: fine)').matches;
  if (reduced) return;

  const tracks = Array.from(document.querySelectorAll('[data-cw-track]'));
  let ticking = false;
  function update() {
    ticking = false;
    const vh = window.innerHeight || 1;
    tracks.forEach(track => {
      const rect = track.getBoundingClientRect();
      const span = Math.max(1, rect.height - vh);
      const p = Math.max(0, Math.min(1, -rect.top / span));
      track.style.setProperty('--p', p.toFixed(4));
    });
  }
  window.addEventListener('scroll', () => {
    if (!ticking) { ticking = true; requestAnimationFrame(update); }
  }, { passive: true });
  update();

  const io = new IntersectionObserver(entries => {
    entries.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add('is-settled'); io.unobserve(e.target); }
    });
  }, { threshold: 0.2 });
  document.querySelectorAll('.cw-reveal').forEach(el => io.observe(el));

  if (finePointer) {
    document.querySelectorAll('.cw-cta').forEach(btn => {
      btn.addEventListener('pointermove', e => {
        const r = btn.getBoundingClientRect();
        const mx = Math.max(-8, Math.min(8, (e.clientX - (r.left + r.width / 2)) * 0.14));
        const my = Math.max(-6, Math.min(6, (e.clientY - (r.top + r.height / 2)) * 0.14));
        btn.style.setProperty('--mx', `${mx.toFixed(1)}px`);
        btn.style.setProperty('--my', `${my.toFixed(1)}px`);
      });
      btn.addEventListener('pointerleave', () => {
        btn.style.setProperty('--mx', '0px');
        btn.style.setProperty('--my', '0px');
      });
    });
  }
})();
```

## 5. Mobile Simplification (`< 768px`) & Reduced Motion

```css
@media (max-width: 767px) {
  html, body { overflow-x: clip; }
  .cw-track { min-height: auto; }
  .cw-sticky { position: relative; min-height: auto; padding-block: 48px; }
  .cw-camera, .cw-report-card, .cw-page-turn { transform: none !important; }
  .cw-decorative-particle { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  .js-motion-ready .cw-reveal { opacity: 1 !important; transform: none !important; filter: none !important; }
  .cw-camera, .cw-report-card, .cw-page-turn, .cw-cta { transform: none !important; transition: none !important; }
  .cw-path { stroke-dashoffset: 0 !important; }
  .cw-node--gap { animation: none !important; }
}
```
