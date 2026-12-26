# Contributing to DeckForge

Thanks for helping out. For anything larger than a small fix, please open an
issue first so we can agree on the approach.

## Set up

Follow the [quick start](README.md#quick-start), then run the app with auto-reload:

```bash
python run.py --reload
```

You don't need an API key. Set `DECKFORGE_PROVIDER=deterministic` in `.env` to
work with the built-in generator only.

## Check your change

There is no unit test suite yet. Before opening a pull request:

1. **Build the sample deck.** It covers a wide range of layouts and reports design warnings.

   ```bash
   python build.py
   ```

2. **Run the visual regression check** if you touched `deckforge/`. It renders 21
   layouts in 4 formats and compares them with the saved screenshots. It needs
   Windows, Chrome or Edge, and Node.js.

   ```bash
   python tools/visreg.py run
   ```

   If you meant to change how slides look, update the screenshots with
   `python tools/visreg.py run --baseline` and commit them with your change.

3. **Open an exported `.pptx` in PowerPoint** if you touched the PowerPoint
   renderer. The regression check covers HTML only.

## Guidelines

- **Keep both renderers in step.** A new layout, chart or diagram needs an HTML version and a native PowerPoint version.
- **Don't flatten slides.** Draw with native shapes, text and charts rather than images.
- **Keep the no-key path working.** AI features need a fallback or a clear message when no provider is set.
- **Check URLs before fetching them.** Server-side fetches of user-supplied URLs must go through the guard in `server/branding.py`.
- **Follow the [design playbook](docs/design-playbook.md)** for anything visual.
- **Never commit** `.env`, API keys or anything from `server/data/`.

## Pull requests

Keep each one to a single change, explain why it's needed, and include before and
after screenshots for visual changes.
