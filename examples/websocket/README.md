# FastInvoke · local WebSocket lab

From the FastInvoke repository root with uv and Python 3.11–3.14:

```powershell
uv run --locked --with websockets==15.0.1 python -I examples/websocket/server.py
```

This opens a local file in your browser. If necessary copy the complete terminal URL into Chrome. Do not share it: the fragment carries the key for this run. Allow local network access only for this trusted file. Reload to reconnect, Ctrl+C to stop. A restart needs the new URL. `--no-browser` prints the URL without opening it.

No HTTP server, CDN or Node runtime is required to use the bundled `index.html`. The first Python dependency installation can need internet. The Python process listens on a dynamic IPv4 loopback port, accepts `null` origins from local files and checks a random token in the first frame. This is a local example, not an internet service. Each connection owns a registry and its workers. Do not expose the port or put untrusted code in the HTML.

Select **Alle testen** for the presets. This ignores custom selections and uses an in-memory sample upload. To test a real file, select **Datei lesen**, choose at most 64 KiB, then **Ausführen**. Files are read in memory; the result includes a short hex prefix. Do not use sensitive files. Edit JSON for a single scenario. The green check compares the actual behavior with that scenario's expectation; a negative case must return its specified error. JS abort/timeout reject locally, then the trace waits for Python's completion. Timings measure Promise settlement, not teardown.

`server.py` uses the real registry. `lab.js` binds callback IDs to the existing `../javascript/invoke.ts` adapter. Requests travel as JSON with optional file bytes encoded separately as base64. Responses are JSON or binary MessagePack. A second frame reports post-send cleanup. `cases.js` contains assertions, `app.jsx` is React. The examples demonstrate representative API paths, not all platform/provider configurations.

Rebuild and run the Chrome smoke test from the project root (optional, Node 24 and Chrome):

```powershell
npm --prefix examples/websocket ci --ignore-scripts
npm --prefix examples/websocket run build
uv venv --python 3.14 .venv-web
uv pip install --python .venv-web/Scripts/python.exe -e . websockets==15.0.1
npm --prefix examples/websocket test
```

Skip the venv creation if `.venv-web` already exists. `PYTHON` can point at another interpreter with the project and websockets installed. Set `CHANNEL` to select another installed Playwright browser channel. The test starts its own listener and closes it afterwards.