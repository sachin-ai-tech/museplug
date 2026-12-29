# Security

- MusePlug never accepts, stores, or prints API keys, tokens, or passwords.
- cURL input is parsed for host, path, method, and auth type only. Secret values are ignored.
- Generated connectors are read-only by default. Writes need explicit user approval.
- Report issues without pasting secrets.
