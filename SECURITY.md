# Security

## Reporting a vulnerability

Please don't post exploit details in a public issue. Open an issue that says you
have a security report, without the details, and a maintainer will arrange a
private way to share them.

## What to expect from DeckForge

DeckForge is a single-user tool meant to run on your own computer.

- **There is no authentication.** Anyone who can reach the port can read, change and delete decks, and use your AI provider keys through the app. It listens on `127.0.0.1` by default. Don't expose it to a network you don't trust.
- **Keys live in `.env`**, which git ignores. If a key is ever committed, revoke it with the provider; deleting the file isn't enough.
- **URL fetching has a basic guard.** User-supplied addresses that resolve to private or local networks are refused. Treat this as a safety net for local use, not as protection for a public deployment.
- **Imported files are parsed as data.** Macros in PowerPoint files are never run by the importer. When building a template from a deck, DeckForge may open the file in your installed PowerPoint to take slide images. Set `DECKFORGE_PPTX_RENDER=0` to turn that off.
