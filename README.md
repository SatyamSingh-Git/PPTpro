# DeckForge

**An AI presentation studio that exports PowerPoint files you can actually edit.**

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![No build step](https://img.shields.io/badge/frontend-no%20build%20step-7C5CFF)

Describe a deck and DeckForge plans it, writes it and designs it. Edit it in the
browser, then export to PowerPoint, PDF or HTML. In the `.pptx`, text, tables,
charts and diagrams are native PowerPoint objects, not a picture of a slide.

![The DeckForge editor, with slide list, live canvas and properties panel](docs/images/editor.png)

## Highlights

- **Prompt to deck.** Review and edit the outline before any slide is written, then watch progress live.
- **Editable export.** One deck model drives both the HTML and the PowerPoint renderer.
- **Bring your own model.** DeepSeek, OpenAI, Anthropic, OpenRouter, Groq, Mistral and others, or local models through Ollama and LM Studio.
- **Works without a key.** A built-in generator produces simpler decks with no AI provider.
- **Your data, not invented numbers.** Bind charts to a CSV or URL and the values are computed from it.
- **Your brand.** Build a theme from a website, a logo or a single colour.
- **Built-in review.** Seven automatic checks cover narrative, design, data, density, accessibility, facts and fit.

It ships with 21 slide layouts, 28 diagram types, 19 chart types and 76 themes.
See the [feature guide](docs/features.md) for everything else.

| | |
|---|---|
| ![Pricing slide](docs/images/slide-pricing.png) | ![Iceberg diagram slide](docs/images/slide-diagram.png) |
| ![Timeline slide](docs/images/slide-timeline.png) | ![KPI slide](docs/images/slide-kpi.png) |

## Quick start

You need Python 3.10 or newer. PDF export and reading brand colours from a
website screenshot also need Chrome or Edge.

```bash
git clone https://github.com/SatyamSingh-Git/PPTpro.git
cd PPTpro
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r server/requirements.txt
python run.py
```

Open <http://127.0.0.1:8000>. If that port is busy, DeckForge picks the next free
one and prints the address.

### Turn on AI generation

Copy `.env.example` to `.env`, add a key for one provider, and restart:

```ini
DEEPSEEK_API_KEY=your-key-here
```

The badge in the top bar shows which engine is active. Other providers, local
models, image generation and web research are covered in the
[configuration guide](docs/configuration.md).

## How it works

Every deck is a typed JSON document, the *Intent IR*. Generation, import and
editing all produce it, and both renderers read it.

```mermaid
flowchart LR
    P[Prompt] --> IR
    I[PPTX / URL / text] --> IR
    E[Editor] <--> IR
    IR[(Intent IR)] --> R[Bind data, apply brand, repair]
    R --> H[HTML renderer]
    R --> X[PowerPoint renderer]
    H --> W[Web preview / PDF / microsite]
    X --> F[Editable .pptx]
```

The [architecture guide](docs/architecture.md) walks through each stage.

## Project layout

```
deckforge/    Render engine: themes, charts, diagrams, HTML and PPTX renderers
server/       FastAPI app: generation, import, review, brand, data, export
web/          Browser studio in plain JavaScript
tools/        Visual regression harness and its baseline screenshots
docs/         Guides and design references
UI/           Original interface mockups
run.py        Starts the web app
build.py      Builds the sample deck from the command line
```

## Documentation

| Guide | Covers |
|---|---|
| [Features](docs/features.md) | Everything the studio can do |
| [Configuration](docs/configuration.md) | Providers, keys and settings |
| [Architecture](docs/architecture.md) | The deck model, pipeline and storage |
| [HTTP API](docs/api.md) | Using DeckForge from your own code |
| [Design playbook](docs/design-playbook.md) | The design rules behind generated slides |
| [Backlog](docs/backlog.md) | Known issues and planned improvements |

## Privacy and limitations

- Decks, uploads and exports are stored as files in `server/data/`, which git ignores.
- With a cloud AI provider configured, prompts and deck content are sent to that provider. Web research, stock images and image generation also contact their services.
- There are no user accounts or authentication. Run it on your own machine and don't expose it to the internet. See [SECURITY.md](SECURITY.md).
- DeckForge is developed on Windows. PDF export and website screenshots look for Chrome or Edge only in the standard Windows locations, so they are unavailable on macOS and Linux for now.
- The interface and exported HTML load fonts from Google Fonts. The interface also loads Tailwind from a CDN, so it needs an internet connection to display correctly.
- PowerPoint export supports 16:9 and 4:3. Square and story decks export to PowerPoint as 16:9.

## Contributing

Bug reports and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

DeckForge is available under the [MIT License](LICENSE).
