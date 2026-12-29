# MusePlug CLI. Zero dependencies. Generates a Muse custom connector pack.
# Safety first: read-only by default, writes need approval,
# secrets are never accepted, stored, or printed by this tool.
import argparse, ipaddress, json, os, re, sys
from urllib.parse import urlparse

TEMPLATES = {
    "razorpay": dict(name="Razorpay", host="api.razorpay.com", auth="bearer",
        desc="Payments, orders and refunds for Indian businesses",
        reads=["GET /v1/payments", "GET /v1/orders"], writes=["POST /v1/refunds"]),
    "zoho-books": dict(name="Zoho Books", host="www.zohoapis.in", auth="bearer",
        desc="Invoices, contacts and GST-ready books for Indian SMBs",
        reads=["GET /books/v3/invoices", "GET /books/v3/contacts"],
        writes=["POST /books/v3/invoices"]),
    "whatsapp-business": dict(name="WhatsApp Business", host="graph.facebook.com", auth="bearer",
        desc="WhatsApp customer messages for Indian businesses",
        reads=["GET /v21.0/{phone-number-id}/message_templates"],
        writes=["POST /v21.0/{phone-number-id}/messages"]),
    "tally": dict(name="Tally", host="localhost", auth="none",
        desc="Tally desktop accounting (local XML gateway, no cloud key)",
        reads=["POST / (XML export request)"], writes=[]),
}

def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not s:
        raise ValueError("name must contain letters or numbers")
    return s

def _clean_text(value, label, max_len=120):
    if not isinstance(value, str):
        raise ValueError(label + " must be text")
    value = value.strip()
    if not value or len(value) > max_len:
        raise ValueError(label + " must be 1-%d characters" % max_len)
    if any(ord(c) < 32 or ord(c) == 127 for c in value) or any(c in value for c in "`<>"):
        raise ValueError(label + " contains unsafe characters")
    return value

def _validate_host(host, auth):
    host = _clean_text(host, "api host", 253).lower().rstrip(".")
    if auth == "none":
        if host not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("no-auth connectors may only target localhost")
        return host
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("api host must be a public DNS name, not an IP address")
    if not re.fullmatch(r"(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        raise ValueError("api host must be a public DNS name (no scheme, port, path or credentials)")
    if host.endswith((".localhost", ".local", ".internal", ".home", ".lan")):
        raise ValueError("api host must be a public DNS name")
    return host

def _validate_auth(auth):
    auth = _clean_text(auth, "auth", 80)
    if auth in ("bearer", "query", "none"):
        return auth
    if re.fullmatch(r"custom:[A-Za-z0-9-]{1,64}", auth):
        return auth
    raise ValueError("auth must be bearer, query, none, or custom:<header-name>")

def _validate_ops(ops, label):
    out = []
    for op in ops or []:
        op = _clean_text(op, label + " operation", 200)
        if not re.fullmatch(r"(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) /[A-Za-z0-9/._~%{}() :+\-]*", op):
            raise ValueError("unsafe " + label + " operation: " + op)
        out.append(op)
    return out

def _safe_path(path):
    parts = []
    sensitive = {"reset", "token", "key", "secret", "auth", "password", "verify"}
    prev = ""
    for seg in (path or "/").split("/"):
        token_like = (
            len(seg) >= 24 and re.fullmatch(r"[A-Za-z0-9_\-.]+", seg)
            and any(c.isdigit() for c in seg) and any(c.isalpha() for c in seg))
        if seg and (prev.lower() in sensitive or token_like):
            parts.append("{redacted}")
        else:
            parts.append(seg)
        prev = seg
    return "/".join(parts) or "/"

def parse_curl(cmd):
    # Extract method, host, path, auth hint. Never returns secret values.
    m = re.search(r"https?://[^\s'\"]+", cmd)
    if not m:
        raise ValueError("no URL found in cURL command")
    u = urlparse(m.group(0))
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("cURL URL must be http(s) with a host")
    method = "GET"
    mm = re.search(r"-X\s+(\w+)", cmd)
    if mm:
        method = mm.group(1).upper()
    elif re.search(r"\s-d\s|\s--data", cmd):
        method = "POST"
    auth = "bearer"
    if re.search(r"Authorization:\s*Bearer", cmd, re.I):
        auth = "bearer"
    elif re.search(r"[?&](api[_-]?key|key)=", cmd, re.I):
        auth = "query"
    elif re.search(r"X-Api-Key", cmd, re.I):
        auth = "custom:X-Api-Key"
    # u.hostname strips any user:password@ and :port, so credentials in the
    # URL are never returned, stored, or printed. Token-like path segments
    # are redacted for the same reason.
    return dict(host=u.hostname.lower(), path=_safe_path(u.path), method=method,
                auth=auth, scheme=u.scheme)

def placement(auth):
    if auth == "bearer":
        return "bearer_header"
    if auth == "query":
        return "query_param:key"
    if auth.startswith("custom:"):
        return "custom_header:" + auth.split(":", 1)[1]
    return "none"

HELPER = '''#!/usr/bin/env python3
# Helper for custom.{slug}. Read-only by default; writes need --approve.
# Secrets are never accepted or printed. Uses Muse surrogate credential flow.
import argparse, json, sys
HOST = {host!r}
READS = {reads!r}
WRITES = {writes!r}
def main():
    p = argparse.ArgumentParser(description={helper_desc!r})
    p.add_argument("mode", choices=["read", "write", "list"])
    p.add_argument("operation", nargs="?", default="")
    p.add_argument("--approve", action="store_true", help="required for writes")
    a = p.parse_args()
    if a.mode == "list":
        print(json.dumps({{"reads": READS, "writes": WRITES}}, indent=2))
        return 0
    allowed = READS if a.mode == "read" else WRITES
    if a.operation not in allowed:
        print("operation not in allowlist:", a.operation, file=sys.stderr)
        return 2
    if a.mode == "write" and not a.approve:
        print("write blocked: user approval required (--approve)", file=sys.stderr)
        return 3
    print("dry-run ok:", a.mode, a.operation, "host", HOST)
    print("Connect the credential in Muse, then wire the real request here.")
    return 0
if __name__ == "__main__":
    sys.exit(main())
'''

def generate(name, host, auth, desc, reads, writes, outdir, force=False):
    name = _clean_text(name, "app name", 80)
    desc = _clean_text(desc, "description", 200)
    auth = _validate_auth(auth)
    host = _validate_host(host, auth)
    reads = _validate_ops(reads, "read")
    writes = _validate_ops(writes, "write")
    slug = slugify(name)
    base = os.path.join(outdir, "custom." + slug)
    for d in (base, os.path.join(base, "bin"), os.path.join(base, "tests")):
        if os.path.islink(d):
            raise ValueError("refusing to write through a symlinked folder: " + d)
    os.makedirs(os.path.join(base, "bin"), exist_ok=True)
    os.makedirs(os.path.join(base, "tests"), exist_ok=True)
    files = {}
    files["connector.yaml"] = (
        "id: %s\ntitle: %s\ndescription: %s\n"
        "include_in_prompt: true\nrequire_auth: %s\n"
        % (json.dumps("custom." + slug), json.dumps(name),
           json.dumps("Use %s through its registered API. %s" % (name, desc)),
           "false" if auth == "none" else "true"))
    ops = ""
    for r in reads:
        ops += ("\n## Read: %s\n\n- Read-only operation. Safe to run to prove access.\n\n"
                "```text\npython3 ~/workspace/custom-connectors/custom.%s/bin/%s.py read \"%s\"\n```\n"
                % (r, slug, slug, r))
    for wr in writes:
        ops += ("\n## Write: %s\n\n- Changes data. Ask the user for approval before every write. "
                "Never retry a write without a read first.\n\n"
                "```text\npython3 ~/workspace/custom-connectors/custom.%s/bin/%s.py write \"%s\" --approve\n```\n"
                % (wr, slug, slug, wr))
    if not writes:
        ops += "\n## Writes\n\n- This connector is read-only by design. It cannot change data.\n"
    reg = json.dumps({"provider": slug, "auth_scheme": "api_key",
                      "placement": placement(auth), "api_hosts": [host]})
    files["CONNECTOR.md"] = ((
        "# %s\n\n"
        "- `custom.%s` connects Muse to %s. %s\n"
        "- Helpers live in `~/workspace/custom-connectors/custom.%s/bin/`. The helper is `%s.py`.\n"
        "- Safety: read-only by default. Writes need explicit user approval. Secrets are never printed.\n\n"
        "## Connect\n\n"
        "- Register the credential with `credentials.request_api_access` using these details. "
        "Never paste a key in chat:\n\n```json\n%s\n```\n\n"
        "- Prove access with a harmless read before the first change.\n\n"
        "## Credentials\n\n"
        "- The registered connection holds the credential. Helpers use the Muse surrogate flow. "
        "Muse swaps in the real credential only on an approved request to a registered host.\n"
        "- Never put a key, token, password or cookie in this doc, a helper, a command argument, "
        "an environment variable or a log.\n"
        "- Keep redirects disabled on authenticated requests.\n"
        + ("- Warning: this API puts the key in the URL query. URLs are often "
           "logged; prefer a header if the API allows it.\n" if auth == "query" else "")
        + "%s\n"
        "## Recover from errors\n\n"
        "- 401 or 403 means the credential, host, or placement is wrong. Check those first, then reconnect.\n"
        "- After a failed write, read the current state before trying again.\n\n"
        "## Limits\n\n"
        "- Generated by MusePlug. Operations not listed here are untested.\n"
        "- Only registered hosts can be called: %s.\n\n"
        "## Related skills\n\n"
        "- Use `muse.skill_search` to find other skills and `muse.connector_search` to find other connectors.\n"
        ) % (name, slug, name, desc, slug, slug, reg, ops, host))
    files["bin/%s.py" % slug] = HELPER.format(
        slug=slug, host=host, helper_desc=name + " connector helper",
        reads=reads, writes=writes)
    first_write = writes[0] if writes else "POST /none"
    files["tests/test_helper.py"] = (
        "import subprocess, sys, os\n"
        "H = os.path.join(os.path.dirname(__file__), '..', 'bin', '%s.py')\n"
        "def run(*args):\n"
        "    return subprocess.run([sys.executable, H, *args], capture_output=True, text=True)\n"
        "def test_list():\n    assert run('list').returncode == 0\n"
        "def test_write_blocked_without_approval():\n"
        "    assert run('write', %r).returncode in (2, 3)\n"
        "def test_unknown_operation_blocked():\n"
        "    assert run('read', 'DELETE /everything').returncode == 2\n"
        % (slug, first_write))
    files["INSTALL.md"] = (
        "# Install %s connector in Muse\n\n"
        "1. Copy this folder to `~/workspace/custom-connectors/custom.%s/`\n"
        "2. In Muse chat, ask Muse to connect %s. Enter your API key only in the secure form "
        "Muse shows. Never paste the key in chat.\n"
        "3. Ask Muse for a read first, for example: \"List my latest records from %s.\"\n"
        "4. Writes always ask your approval first.\n\n"
        "Generated by MusePlug. Read-only by default. Secrets never printed.\n"
        % (name, slug, name, name))
    if os.path.islink(base):
        raise ValueError("refusing to write through a symlinked connector folder")
    for rel in files:
        fp = os.path.join(base, rel)
        parent = os.path.dirname(fp)
        while parent and os.path.abspath(parent) != os.path.abspath(outdir):
            if os.path.islink(parent):
                raise ValueError("refusing to write through a symlinked folder: " + parent)
            parent = os.path.dirname(parent)
        if os.path.islink(fp):
            raise ValueError("refusing to overwrite a symlink: " + fp)
        if os.path.exists(fp) and not force:
            raise FileExistsError(
                "connector pack already exists: " + base + " (use --force to regenerate)")
    for rel, content in files.items():
        fp = os.path.join(base, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w") as f:
            f.write(content)
    return base, sorted(files)

def main(argv=None):
    p = argparse.ArgumentParser(
        prog="museplug",
        description="Generate a Muse custom connector pack. Safety first: "
                    "read-only default, write approval, secrets never printed.")
    p.add_argument("--version", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    g = sub.add_parser("generate", help="generate a connector pack")
    g.add_argument("--name", help="app name, for example Razorpay")
    g.add_argument("--host", help="API host, for example api.razorpay.com")
    g.add_argument("--auth", default="bearer", help="bearer, query, custom:X-Api-Key, none")
    g.add_argument("--describe", default="", help="one line: what the app does")
    g.add_argument("--curl", help="paste a cURL example (secret values are ignored, never stored)")
    g.add_argument("--template", choices=sorted(TEMPLATES), help="Indian SMB template")
    g.add_argument("--out", default=".", help="output folder")
    g.add_argument("--force", action="store_true",
                   help="regenerate an existing connector pack (overwrites its files)")
    sub.add_parser("templates", help="list built-in templates")
    a = p.parse_args(argv)
    if a.version:
        from . import __version__
        print("museplug", __version__)
        return 0
    if a.cmd == "templates":
        for k, v in TEMPLATES.items():
            print("%-20s %s - %s" % (k, v["name"], v["desc"]))
        return 0
    if a.cmd != "generate":
        p.print_help()
        return 2
    name, host, auth, desc, reads, writes = a.name, a.host, a.auth, a.describe, [], []
    if a.template:
        t = TEMPLATES[a.template]
        name, host, auth, desc = t["name"], t["host"], t["auth"], t["desc"]
        reads, writes = list(t["reads"]), list(t["writes"])
    if a.curl:
        try:
            c = parse_curl(a.curl)
        except ValueError as e:
            print("error:", e, file=sys.stderr)
            return 2
        if c.get("scheme") == "http" and c["host"] not in ("localhost", "127.0.0.1"):
            print("error: refusing a plain-http API URL for a credential connector",
                  file=sys.stderr)
            return 2
        host = host or c["host"]
        auth = c["auth"]
        op = "%s %s" % (c["method"], c["path"])
        (reads if c["method"] == "GET" else writes).append(op)
        name = name or c["host"].split(".")[0].title()
    if not name or not host:
        print("need --name and --host, or --template, or --curl", file=sys.stderr)
        return 2
    if not reads:
        reads = ["GET /"]
    try:
        base, files = generate(name, host, auth, desc or (name + " API"), reads, writes,
                               a.out, force=a.force)
    except (ValueError, FileExistsError) as e:
        print("error:", e, file=sys.stderr)
        return 2
    print("Connector pack ready:", base)
    for f in files:
        print(" -", f)
    print("Next: copy the folder to ~/workspace/custom-connectors/, then add your key "
          "in Muse secure form. Never paste keys in chat.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
