# Cloudflare-Style ClickFix Training Demo

A clearly labelled local/LAN security awareness exercise simulating a Cloudflare browser verification challenge that copies a masked background PowerShell command (`powershell -NoProfile -WindowStyle Hidden ...`) to demonstrate social engineering vectors.

**Not affiliated with Cloudflare, Inc.**

## Quick Start

```powershell
py app.py --all
```

Open `http://127.0.0.1:8765/` in your browser. Clicking the verification checkbox copies the masked PowerShell payload to your clipboard, presenting instructions to verify and transitioning to the educational debrief upon completion.
