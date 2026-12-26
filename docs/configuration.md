# Configuration

DeckForge reads settings from a `.env` file in the project folder. Copy
`.env.example` to get started, and restart the app after any change. Variables
already set in your shell take priority over the file.

Everything here is optional. With no settings, DeckForge uses its built-in generator.

## AI provider

Set one key and DeckForge uses that provider. If several are set, it picks the
first one in this order:

| Provider | Key | Default model |
|---|---|---|
| DeepSeek | `DEEPSEEK_API_KEY` | `deepseek-v4-flash` |
| OpenAI | `OPENAI_API_KEY` | `gpt-4o-mini` |
| OpenRouter | `OPENROUTER_API_KEY` | `openai/gpt-4o-mini` |
| Groq | `GROQ_API_KEY` | `llama-3.3-70b-versatile` |
| Together | `TOGETHER_API_KEY` | `meta-llama/Llama-3.3-70B-Instruct-Turbo` |
| Mistral | `MISTRAL_API_KEY` | `mistral-large-latest` |
| Fireworks | `FIREWORKS_API_KEY` | `accounts/fireworks/models/llama-v3p3-70b-instruct` |
| xAI | `XAI_API_KEY` | `grok-2-latest` |
| Anthropic | `ANTHROPIC_API_KEY` | `claude-sonnet-4-6` |

Model names change often. If a default has been retired, set a current one.

| Variable | Purpose |
|---|---|
| `DECKFORGE_PROVIDER` | Force a provider: any name above in lower case, or `ollama`, `lmstudio`, `custom` or `deterministic` |
| `DECKFORGE_MODEL` | Model to use with whichever provider is active |
| `<PROVIDER>_MODEL` | Model for one provider, such as `OPENAI_MODEL`. Not available for Anthropic; use `DECKFORGE_MODEL` |
| `<PROVIDER>_BASE_URL` | Alternative endpoint. Not available for Anthropic |
| `<PROVIDER>_VISION_MODEL` | Model for image understanding. Not available for Anthropic |

If a request to the provider fails, DeckForge falls back to the built-in generator
and shows a banner saying so.

### Local models

Local providers have to be chosen explicitly:

```ini
DECKFORGE_PROVIDER=ollama
OLLAMA_MODEL=llama3.1
```

Ollama is expected at `http://localhost:11434/v1` and LM Studio at
`http://localhost:1234/v1`. Use `OLLAMA_BASE_URL` or `LMSTUDIO_BASE_URL` to change that.

### Any OpenAI-compatible endpoint

```ini
DECKFORGE_PROVIDER=custom
CUSTOM_API_KEY=your-key
CUSTOM_BASE_URL=https://example.com/v1
CUSTOM_MODEL=your-model
```

## Brand extraction

Reading a brand's colours from a website screenshot works best with a vision
model through OpenRouter. Without one, DeckForge samples colours from the
screenshot, then falls back to the page's CSS.

| Variable | Default |
|---|---|
| `OPENROUTER_API_KEY` | – |
| `OPENROUTER_VISION_MODEL` | `qwen/qwen3-vl-32b-instruct` |

`OPENROUTER_API_KEY` also makes OpenRouter available for writing decks. Set
`DECKFORGE_PROVIDER` if you want a different provider for that.

## Web research

Research works without a key, using DuckDuckGo and Wikipedia. These services are
used first when a key is present:

| Service | Key |
|---|---|
| Tavily | `TAVILY_API_KEY` |
| Brave Search | `BRAVE_API_KEY` |
| Serper | `SERPER_API_KEY` |
| Bing | `BING_SEARCH_KEY` |

`RESEARCH_PROVIDER` forces one, for example `RESEARCH_PROVIDER=tavily`.

## Images

| Service | Used for | Key | Model setting |
|---|---|---|---|
| OpenAI | Generation | `OPENAI_API_KEY` | `OPENAI_IMAGE_MODEL` |
| fal.ai | Generation | `FAL_KEY` | `FAL_IMAGE_MODEL` |
| Replicate | Generation | `REPLICATE_API_TOKEN` | `REPLICATE_IMAGE_MODEL` |
| Stability AI | Generation | `STABILITY_API_KEY` | `STABILITY_IMAGE_MODEL` |
| Unsplash | Stock photos | `UNSPLASH_ACCESS_KEY` | – |
| Pexels | Stock photos | `PEXELS_API_KEY` | – |

`IMAGE_PROVIDER` forces a generation service. Without any of these keys, DeckForge
draws simple abstract images itself, and Iconify icons are still available.

## Other settings

| Variable | Default | Purpose |
|---|---|---|
| `DECKFORGE_ICON_EMBED` | off | Set to `1` for smarter icon matching. Needs `pip install fastembed` and downloads a model on first use |
| `DECKFORGE_ICON_EMBED_MODEL` | `BAAI/bge-small-en-v1.5` | Model used for icon matching |
| `DECKFORGE_PPTX_RENDER` | on | Set to `0` to stop DeckForge opening PowerPoint when it builds a template from a deck |

## Command-line options

```
python run.py [--host HOST] [--port PORT] [--reload]
python build.py [--theme NAME] [--no-pdf] [--themes]
```

`run.py` listens on `127.0.0.1:8000` by default. DeckForge has no authentication,
so read [SECURITY.md](../SECURITY.md) before changing `--host`.
