# UB Library OneSearch MCP Server (Python)

A local MCP server that lets an MCP-compatible agent search **UB Library
OneSearch** for books, articles, journals, and other public resources.

This server is **public-facing only**. It never uses UB login, SAML,
My Account, or any other authenticated workflow.

## What it does

- Searches UB OneSearch by keyword, title, author, subject, ISBN, or ISSN.
- Filters by resource type (`books`, `articles`), public availability
  (`available_physical`), and institution/campus code.
- Returns clean, compact metadata: title, authors, year, publisher,
  subjects, description, identifiers, and a OneSearch detail link.
- Returns public physical holding/location info (library, collection,
  call number, stack map URL) when present in the response.
- Classifies availability as `available_physical`, `available_online`,
  `mixed`, `unavailable`, or `unknown` — never exposing request/renew/login
  options.

## What it explicitly does not do

- No SAML login, no My Account, no borrowing history.
- No placing requests, renewing items, or any Delivery+ authenticated action.
- No bearer tokens or session cookies are sent or stored.
- No bulk scraping — requests are throttled and cached.

## Project structure

```txt
ub-library-mcp-python/
  pyproject.toml
  README.md
  src/
    ub_library_mcp/
      __init__.py
      server.py
      record_cache.py
      onesearch/
        client.py
        params.py
        normalize.py
        types.py
        availability.py
      tools/
        search_library.py
        get_library_item.py
  tests/
    fixtures/
    test_params.py
    test_normalize.py
    test_availability.py
    test_tools.py
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Run tests

```bash
pytest -v
```

## Run the MCP server

```bash
python -m ub_library_mcp.server
```

This starts a stdio-based MCP server exposing two tools:

- `search_library` — primary search tool.
- `get_library_item` — fetch a single record by id (checks an in-memory
  cache from recent searches first, then falls back to a targeted lookup).

## Using with an MCP-compatible client (Below example is to add to Claude Desktop)

Open (or create) the Claude Desktop config file:

```bash
open -e ~/Library/Application\ Support/Claude/claude_desktop_config.json
```

If that file doesn't exist yet, create it:

```bash
mkdir -p ~/Library/Application\ Support/Claude
touch ~/Library/Application\ Support/Claude/claude_desktop_config.json
open -e ~/Library/Application\ Support/Claude/claude_desktop_config.json
```

If the file is empty, paste this in:

```json
{
  "mcpServers": {
    "ub-library-onesearch": {
      "command": "/Users/sai/ub-library-mcp/ub-library-mcp-python/.venv/bin/python",
      "args": ["-m", "ub_library_mcp.server"],
      "cwd": "/Users/sai/ub-library-mcp/ub-library-mcp-python"
    }
  }
}
```

If the file is not empty, add an entry to your MCP client's config:

```json
{
  "mcpServers": {
    "ub-library-onesearch": {
      "command": "python",
      "args": ["-m", "ub_library_mcp.server"],
      "cwd": "/absolute/path/to/ub-library-mcp-python"
    }
  }
}
```

Make sure the project's virtualenv is active (or point `command` at the
venv's Python interpreter directly), then restart the client.

## Example prompts

```txt
Find Python books available in UB libraries.
Find beginner JavaScript books and prefer physical copies.
Search for articles about attention and mindfulness.
For the first result, give me the OneSearch link and where it is located.
```

## Known limitations

- `get_search_facets` is not implemented in v1 — facet value mappings are
  hand-confirmed (`books`, `articles`, `available_physical`) rather than
  dynamically discovered. Unsupported facet values are rejected, not guessed.
- Availability parsing only covers what's present in the public,
  unauthenticated `/pnxs` response. It cannot report real-time hold queues,
  request eligibility, or anything from Delivery+.
- The single-record lookup in `get_library_item` (on a cache miss) is a
  best-effort exact-match query against OneSearch, not a dedicated
  by-id API — there isn't a public single-record endpoint exposed for this.
