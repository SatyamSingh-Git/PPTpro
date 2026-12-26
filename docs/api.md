# HTTP API

The studio is built on a JSON API that you can call yourself. With the app
running, interactive documentation for every endpoint is at
<http://127.0.0.1:8000/docs>.

The API has no authentication and may change between versions.

## Example: from prompt to PowerPoint

Generate a deck and save the response:

```bash
curl -X POST http://127.0.0.1:8000/api/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Launch plan for a bike-sharing app", "slides": 8}' \
  -o response.json
```

The response contains the deck under `deck`. Export endpoints take that same
object and return the file:

```python
import json
import urllib.request

deck = json.load(open("response.json", encoding="utf-8"))["deck"]
request = urllib.request.Request(
    "http://127.0.0.1:8000/api/export/pptx",
    data=json.dumps({"deck": deck}).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(request) as response, open("deck.pptx", "wb") as out:
    out.write(response.read())
```

Generated decks are also saved to the studio. Pass `"save": false` to skip that.
`slides` applies to AI generation; the built-in generator chooses its own length.

## Endpoints

### Generate

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/generate` | Generate a deck |
| POST | `/api/generate/outline` | Generate only the outline, for review |
| POST | `/api/generate/stream` | Generate with live progress (server-sent events) |
| POST | `/api/generate/from-source` | Generate from a URL or pasted material |
| POST | `/api/research/run`, `/api/research/brief` | Research a topic |

### Edit and review

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/copilot` | Apply a plain-language command to a deck |
| POST | `/api/edit-slide`, `/api/edit-slides` | Edit slides with an instruction |
| POST | `/api/slide/variations` | Get three alternatives for a slide |
| POST | `/api/critique` | Score a deck and list issues |
| POST | `/api/repair`, `/api/fix-slide` | Fix a deck or one slide |
| POST | `/api/transform` | Translate, change tone or audience, shorten or expand |
| POST | `/api/validate` | Check a deck's structure |

### Decks and templates

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/api/decks` | List or create decks |
| GET, PUT, DELETE | `/api/decks/{deck_id}` | Read, update or delete a deck |
| GET | `/api/decks/{deck_id}/versions` | List saved versions |
| POST | `/api/decks/{deck_id}/restore/{vid}` | Restore a version |
| GET | `/api/templates` | List starter templates |
| POST | `/api/templates/{tid}/use` | Create a deck from a starter template |
| POST | `/api/deck-templates/from-pptx` | Build a template from a PowerPoint file |
| POST | `/api/deck-templates/{tid}/apply` | Generate a deck from that template |

### Import and export

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/import/pptx`, `/api/import/url`, `/api/import/text` | Import existing material |
| POST | `/api/render` | Render a deck to HTML |
| POST | `/api/export/pptx` | Editable PowerPoint |
| POST | `/api/export/pdf` | PDF. Returns 503 if no browser is found |
| POST | `/api/export/html` | HTML file |
| POST | `/api/export/microsite` | Interactive single-page version |

### Brand, data and media

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/brands/ingest`, `/api/brands/from-logo` | Build a brand kit from a website or logo |
| POST | `/api/themes/generate` | Build a theme from one colour |
| POST | `/api/datasets`, `/api/datasets/from-url` | Add a dataset |
| POST | `/api/datasets/{ds_id}/refresh` | Reload a dataset from its URL |
| POST | `/api/images/search`, `/api/images/generate` | Find or generate images |
| GET | `/api/icons/search?q=` | Find an icon |

### Reference

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/archetypes`, `/api/themes`, `/api/formats` | Available layouts, themes and formats |
| GET | `/api/status`, `/api/providers` | Active engine and configured providers |
| GET | `/healthz` | Health check |
