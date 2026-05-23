# Avrothix Visual Template Library

`openclaw-2026-5-2-release` is the default runtime shell used by the renderer because it already contains the 7-slide click/reveal/audio logic.

Each visual system now has its own folder:

```text
template/visual-systems/<visual-template-id>/
  app.js
  index.html
  script-90s.txt
  style.css
```

The four core files follow the same structure as the OpenClaw reference template. `image.png` is kept beside them as the shared local asset referenced by the template HTML. During AI Builder generation, Avrothix copies the selected visual folder, rewrites the 7-slide script/content, and keeps all styling inside that template's own `style.css`.

All generated projects must follow `worfklow.md` exactly: 7 slides, Slide 4 `highlight`, Slide 5 `traffic-light`, Slide 7 two reveal units, and semantic 1:1 between voiceover sentences and reveal order.

Current visual templates:

- `editorial-paper`: magazine/newsletter style.
- `market-ledger`: business, finance, commerce dashboard style.
- `chalkboard-class`: education and tutorial style.
- `broadcast-signal`: breaking news/platform update style.
- `pop-sticker`: colorful social poster style.
- `lab-glass`: AI/science/research style.
- `luxury-mono`: premium brand/case-study style.
