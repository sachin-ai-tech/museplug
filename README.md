# MusePlug

![MusePlug](assets/banner.png)

**Describe the app. Get a Muse connector.**

MusePlug generates a ready custom connector pack for [Muse](https://muse.ai) — `connector.yaml`, `CONNECTOR.md`, a helper script, tests, and install steps — from an app name, a cURL example, or a built-in template.

Built for the Muse custom connector format. Independent community project, not affiliated with or endorsed by Meta.

[![License: MIT](https://img.shields.io/badge/license-MIT-black.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-black.svg)](pyproject.toml)
[![Zero dependencies](https://img.shields.io/badge/dependencies-zero-black.svg)](#install)
[![Safety first](https://img.shields.io/badge/safety-read--only%20default-black.svg)](#safety)

## How to use (step by step)

### Step 1 — Install MusePlug

```bash
pipx install git+https://github.com/sachin-ai-tech/museplug
```

No pipx? Clone and run directly:

```bash
git clone https://github.com/sachin-ai-tech/museplug
cd museplug
python3 -m museplug --help
```

### Step 2 — Describe your app

Pick one way:

**A. Built-in template (Indian SMB apps):**

```bash
museplug generate --template razorpay
museplug templates        # see all templates
```

**B. Any app, by name and API host:**

```bash
museplug generate --name "My App" --host api.myapp.com --describe "Orders and invoices"
```

**C. From a cURL example** (secret values are ignored and never stored):

```bash
museplug generate --name "My App" --curl "curl https://api.myapp.com/v1/orders"
```

### Step 3 — Get your connector pack

MusePlug creates a folder like `custom.razorpay/`:

```text
custom.razorpay/
  connector.yaml      <- connector identity for Muse
  CONNECTOR.md        <- guide Muse reads: operations, safety, recovery
  INSTALL.md          <- install steps
  bin/razorpay.py     <- helper script (read-only default)
  tests/              <- safety tests
```

### Step 4 — Add it to Muse

1. Copy the folder to `~/workspace/custom-connectors/`
2. In Muse chat, ask Muse to connect the app.
3. Enter your API key **only in the secure form Muse shows**. Never paste a key in chat.

### Step 5 — Use it

Ask Muse in plain words:

> "List my latest Razorpay payments."

Muse reads first. Any write — refund, invoice, message — asks your approval before it runs.

## Safety

- **Read-only by default.** Generated connectors list read operations first.
- **Writes need approval.** The helper blocks writes without explicit approval.
- **Secrets never printed.** MusePlug never accepts, stores, or prints keys. cURL secrets are ignored.
- **Allowlist only.** The helper runs only listed operations, only on the registered host.
- **Honest limits.** Generated packs are a starting point. Operations are labeled untested until you run a harmless read.

## Templates

| Template | App | What it covers |
|---|---|---|
| `razorpay` | Razorpay | Payments, orders, refunds |
| `zoho-books` | Zoho Books | Invoices, contacts, GST-ready books |
| `whatsapp-business` | WhatsApp Business | Templates, customer messages |
| `tally` | Tally | Local desktop accounting, read-only |

## Demo

![MusePlug demo](assets/demo.png)

```text
$ museplug generate --template razorpay
Connector pack ready: custom.razorpay
 - CONNECTOR.md
 - INSTALL.md
 - bin/razorpay.py
 - connector.yaml
 - tests/test_helper.py
```

## Roadmap

- OpenAPI import with curated operation selection (under 40 tools)
- More Indian SMB templates
- One-command install into Muse custom-connectors folder

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Never commit secrets. Keep English simple.

## License

MIT. See [LICENSE](LICENSE).
