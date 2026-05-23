#!/usr/bin/env python3
"""Montrose MCP OAuth authentication helper.

Usage:
  python3 auth.py --register    Register a new OAuth client (open API)
  python3 auth.py               Full auth (BankID, localhost server)
  python3 auth.py --refresh     Refresh tokens using stored credentials

Env vars: MONTROSE_CLIENT_ID, MONTROSE_CLIENT_SECRET
Token file: ~/.montrose_tokens.json (chmod 600)
"""

import argparse, http.server, os, secrets, hashlib, base64, stat
import urllib.parse, urllib.request, json, sys

TOKEN_FILE = os.path.expanduser("~/.montrose_tokens.json")
IDENTITY_URL = "https://identity.carnegie.se/oauth/v2/oauth-authorize"
TOKEN_URL = "https://mcp.montrose.io/token"
REGISTER_URL = "https://mcp.montrose.io/register"


def register_client(client_name="agent-kent-mcp"):
    """Register a new OAuth client via the open API."""
    body = json.dumps({
        "client_name": client_name,
        "redirect_uris": ["http://localhost:8765/callback"],
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "client_secret_post",
    }).encode()

    req = urllib.request.Request(
        REGISTER_URL, data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    resp = urllib.request.urlopen(req)
    result = json.loads(resp.read())

    cid = result["client_id"]
    cs = result["client_secret"]

    # Save to token file with placeholder tokens
    tokens = {
        "client_id": cid,
        "client_secret": cs,
        "access_token": None,
        "refresh_token": None,
        "expires_in": None,
        "token_url": TOKEN_URL,
    }
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                 stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as f:
        json.dump(tokens, f)

    print(f"[+] Registered: {cid}")
    print(f"[+] Saved to {TOKEN_FILE} (600)")
    print(f"\n[*] Now run auth without --register to login:")
    print(f"    python3 {sys.argv[0]}")


def get_client_creds():
    """Get client_id/secret from env or existing token file."""
    cid = os.environ.get("MONTROSE_CLIENT_ID")
    cs = os.environ.get("MONTROSE_CLIENT_SECRET")

    if not cid and os.path.exists(TOKEN_FILE):
        t = json.load(open(TOKEN_FILE))
        cid = cid or t.get("client_id")
        cs = cs or t.get("client_secret")

    if not cid or not cs:
        print("[-] Need client credentials.")
        print(f"    Set env vars MONTROSE_CLIENT_ID + MONTROSE_CLIENT_SECRET,")
        print(f"    or ensure {TOKEN_FILE} exists with prior auth.")
        sys.exit(1)

    return cid, cs


def exchange_code(code, cid, cs):
    """Exchange authorization code for tokens via PKCE."""
    code_verifier = secrets.token_urlsafe(64)[:128]
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode()).digest()
    ).rstrip(b"=").decode()

    def do_exchange():
        data = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://localhost:8765/callback",
            "client_id": cid,
            "client_secret": cs,
            "code_verifier": code_verifier,
        }).encode()

        req = urllib.request.Request(
            TOKEN_URL, data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        resp = urllib.request.urlopen(req)
        return json.loads(resp.read())

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)
            code = params.get("code", [None])[0]
            if not code:
                self.send_response(200); self.end_headers(); return

            try:
                result = do_exchange()
                if "error" in result:
                    print(f"[-] Error: {result['error']}")
                    self.send_response(500); self.end_headers(); return

                tokens = {
                    "client_id": cid,
                    "client_secret": cs,
                    "access_token": result["access_token"],
                    "refresh_token": result["refresh_token"],
                    "expires_in": result.get("expires_in"),
                    "token_url": TOKEN_URL,
                }
                fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                             stat.S_IRUSR | stat.S_IWUSR)
                with os.fdopen(fd, "w") as f:
                    json.dump(tokens, f)

                print(f"[+] access_token ({len(tokens['access_token'])} chars)")
                print(f"[+] refresh_token ({len(tokens['refresh_token'])} chars)")
                print(f"[+] expires_in: {tokens['expires_in']}")
                print(f"[+] Saved to {TOKEN_FILE} (600)")

            except Exception as e:
                print(f"[-] Exchange error: {e}")

            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done - check terminal")
        def log_message(self, *a): pass

    auth_url = (
        f"{IDENTITY_URL}?client_id={cid}"
        f"&redirect_uri=http%3A%2F%2Flocalhost%3A8765%2Fcallback"
        f"&response_type=code&scope=mcp"
        f"&code_challenge={challenge}&code_challenge_method=S256"
    )

    print(f"[*] Listening on localhost:8765")
    print(f"\nOpen this URL in your browser:\n{auth_url}")

    http.server.HTTPServer(("localhost", 8765), Handler).serve_forever()


def refresh_tokens(cid, cs):
    """Refresh tokens using stored credentials."""
    if not os.path.exists(TOKEN_FILE):
        print(f"[-] No token file at {TOKEN_FILE}. Run full auth first.")
        sys.exit(1)

    t = json.load(open(TOKEN_FILE))
    rt = t.get("refresh_token")
    if not rt:
        print("[-] No refresh token in stored file. Run full auth first.")
        sys.exit(1)

    data = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "client_id": cid,
        "client_secret": cs,
        "refresh_token": rt,
    }).encode()

    req = urllib.request.Request(
        TOKEN_URL, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    resp = urllib.request.urlopen(req)
    result = json.loads(resp.read())

    if "error" in result:
        print(f"[-] Error: {result['error']}")
        sys.exit(1)

    t["access_token"] = result["access_token"]
    t["refresh_token"] = result.get("refresh_token", rt)
    t["expires_in"] = result.get("expires_in")

    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                 stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as f:
        json.dump(t, f)

    print(f"[+] Refreshed (expires_in: {t['expires_in']})")


def main():
    parser = argparse.ArgumentParser(description="Montrose MCP auth helper")
    parser.add_argument("--register", action="store_true", help="Register new OAuth client")
    parser.add_argument("--refresh", action="store_true", help="Refresh tokens")
    args = parser.parse_args()

    if args.register:
        register_client()
    else:
        cid, cs = get_client_creds()
        if args.refresh:
            refresh_tokens(cid, cs)
        else:
            exchange_code(None, cid, cs)


if __name__ == "__main__":
    main()
