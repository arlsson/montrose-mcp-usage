---
name: montrose-mcp-usage
description: Montrose brokerage MCP server usage — watchlist management, instrument search, trade ticket generation, and OAuth authentication.
type: reference
---
# Montrose MCP Usage

Montrose brokerage platform MCP server — watchlist management, instrument search, and trade ticket generation.

## Available Functions (9 total)

| Function | Purpose |
|----------|---------|
| `get_user_accounts` | List accounts → returns `{accountId: UUID, accountNumber: string}` |
| `get_holdings` | Holdings for one or all accounts |
| `search_instruments` | Search by ticker, name, or ISIN → `{orderbookId, ticker, name}` |
| `create_trade_ticket` | Generate trade URL (Buy/Sell, quantity/amount) |
| `create_watchlist` | Create watchlist by name |
| `get_watchlists` / `get_watchlist` | List all / read one watchlist |
| `add_to_watchlist` / `remove_from_watchlist` | Modify watchlist by orderbookId |

Optional MCP features `prompts/list` and `resources/list` are **not available** on the server.

## OAuth Authentication

### Register an OAuth client (API call — no account needed)

```bash
curl -X POST https://mcp.montrose.io/register \
  -H "Content-Type: application/json" \
  -d '{
    "client_name": "my-client",
    "redirect_uris": ["http://localhost:8765/callback"],
    "grant_types": ["authorization_code"],
    "response_types": ["code"],
    "token_endpoint_auth_method": "client_secret_post"
  }'
```

**Response fields:** `client_id`, `client_secret` (use these), `registration_access_token` (for deleting/updating the client later), `require_proof_key: true` (PKCE mandatory).

- Endpoint is **open** — no authentication required to register
- Identity provider: `identity.carnegie.se` (Carnegie BankID)

### Interactive Auth Flow (BankID — authorization_code + PKCE)

**Prerequisite:** Enable MCP access in your profile first:

**https://app.montrose.io/profil/mcp** → check *"Allow connection to external services via MCP"*

Without this, BankID auth will fail. Then run the auth script:

```bash
# Register a new OAuth client (open API — no account needed)
python3 montrose-mcp-usage/scripts/auth.py --register

# Full auth — opens BankID login, saves tokens
python3 montrose-mcp-usage/scripts/auth.py

# Refresh using stored credentials
python3 montrose-mcp-usage/scripts/auth.py --refresh
```

**Env vars:** `MONTROSE_CLIENT_ID` / `MONTROSE_CLIENT_SECRET` (or read from existing token file)

**Token file:** `~/.montrose_tokens.json` (chmod 600, JSON with: client_id, client_secret, access_token, refresh_token, expires_in, token_url)

## Pitfalls

- **accountId requires UUID, not accountNumber**: `create_trade_ticket` takes a UUID. *Fix: call `get_user_accounts()` first to find the matching UUID for your accountNumber.*
- **ISIN search returns empty for unavailable securities**: Securities not listed on exchanges available through Montrose (Swedish broker) return `[]`. *Workaround: search by ticker or name instead, or skip Canadian REITs, niche US BDCs, Brazilian ADRs.*
- **OAuth registration is open but auth requires enabled MCP**: Anyone can register a client via `POST /register`, but BankID login fails if you haven't enabled MCP access. *Fix: visit https://app.montrose.io/profil/mcp → check "Allow connection to external services via MCP" before running auth.*

## Workflows

### Add ISINs to Watchlist
1. `create_watchlist(name)` → get listId
2. For each ISIN: `search_instruments(isin)` → collect orderbookIds (skip empty)
3. `add_to_watchlist(listId, [orderbookIds...])` — batch all at once
4. Verify with `get_watchlists()`

### Create Trade Ticket
1. `get_user_accounts()` → find UUID for desired accountNumber
2. `search_instruments(ticker)` → get orderbookId
3. `create_trade_ticket(side, accountId: UUID, orderbookId, quantity)`

### Set Up Auth (Full flow)
1. `POST https://mcp.montrose.io/register` → get `client_id` + `client_secret`
2. Run BankID auth script → authenticate in browser
3. Tokens saved to `~/.montrose_tokens.json` → configure AI Agent MCP instance
