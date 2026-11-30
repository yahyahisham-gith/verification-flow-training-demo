# Verification Flow Training Demo

A clearly labelled local/LAN security-awareness exercise for Windows 10/11 and Python 3.8+. It demonstrates a realistic verification prompt using a **harmless local simulation command** that notifies the local demo API and transitions the user's browser tab to the educational debrief screen.

**Not affiliated with Cloudflare, Google, or any verification provider.**

## Quick Start

1. Extract all files into a folder.
2. Double-click `START-ALL.bat` or run in PowerShell/Command Prompt:
   ```powershell
   py app.py --all
   ```
3. Open the **LOCAL WEBSITE** URL printed in the terminal (`http://127.0.0.1:8765/`).
4. Click the verification checkbox — it copies a safe local `mshta` command that pings `/api/verified` and pops up a harmless **"Training Simulation Acknowledged"** alert, automatically flipping the browser tab to the **"This Was a Simulated ClickFix Attack"** debrief screen.

## GitHub Pages Documentation

The `index.html` file in the root of this repository is the static documentation site. Enable GitHub Pages under **Settings → Pages → Deploy from a branch → `main` → `/(root)`**.
