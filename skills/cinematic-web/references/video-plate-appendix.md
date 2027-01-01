# Optional AI Video Plate Appendix

Use this **only** as an optional enhancement after the full code-native 5-act journey is already working. The page must remain complete and legible without video.

## 1. One-Take 6.5-Second Camera Prompt Template

Substitute the bracketed nouns for your product domain (defaults shown for a resume → skill-gap → career-book journey):

> Create a 6.5 second, one-take cinematic camera move with no cuts. Start in extreme close-up on a clean modern `[starting artifact — e.g., resume page]` on a desk, with a few `[highlighted keywords — e.g., skill words]` softly highlighted and the headline area left clear for website text. The camera slowly pushes forward and rises as the highlighted items lift off the paper and become glowing nodes connected by one elegant path line. Continue flying through the `[diagnostic map — e.g., skill-gap map]` as missing nodes appear as clean outlines. End by pulling back into a bright product scene where the path leads to `[destination objects — e.g., an open career book and a sample report card]`. Premium minimal product style, realistic paper texture, soft daylight, deep navy, warm white and one fresh accent colour, smooth parallax, no people, no readable personal data, no logos, no watermark, no sudden morphing, no distorted text.

## 2. Start & End Frame Checklist
- **Start frame (`16:9` PNG/WebP):** Upper-left or top third clean negative space reserved for the real HTML `<h1>`; crisp surface texture; 3–5 softly highlighted abstract tokens without real names, emails, or logos.
- **End frame (`16:9` PNG/WebP):** Same daylight direction and palette (`#0F172A`, `#F8FAFC`, single accent `#0D9488`), showing the settled path leading into clean blank card/book surfaces where real HTML text overlays cleanly.

## 3. Accessible Lazy-Loaded Video Integration

Never bake headline or body copy into the video. Use a poster image, `muted`, `playsinline`, `preload="none"`, WebM + MP4 sources, and an `IntersectionObserver` that pauses off-screen playback.

```html
<div class="cw-video-wrap">
  <video
    class="cw-video"
    muted
    playsinline
    preload="none"
    poster="/assets/hero-poster.webp"
    aria-hidden="true"
  >
    <source data-src="/assets/hero-journey.webm" type="video/webm">
    <source data-src="/assets/hero-journey.mp4" type="video/mp4">
  </video>
  <img class="cw-video-fallback" src="/assets/hero-poster.webp" alt="" loading="lazy" decoding="async">
</div>
```

```js
(() => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const video = document.querySelector('.cw-video');
  if (!video || reduced) return;
  let loaded = false;
  const io = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        if (!loaded) {
          video.querySelectorAll('source[data-src]').forEach(s => { s.src = s.dataset.src; });
          video.load();
          loaded = true;
        }
        video.play().catch(() => {});
      } else {
        video.pause();
      }
    });
  }, { threshold: 0.25 });
  io.observe(video);
})();
```
