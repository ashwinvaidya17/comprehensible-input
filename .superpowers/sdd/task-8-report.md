# Task 8 report

## Implemented

- Added typed API helpers for lesson listing/loading/status, text and YouTube imports, word lookup/patching, and media URL normalization.
- Replaced the static library with API-backed lessons, import forms, status polling, error display, and automatic navigation when imports become ready.
- Replaced the static transcript with lesson segments and status-tinted tokens.
- Wired contextual lookup using the selected sentence plus one neighboring sentence on either side.
- Added global word status updates, editable saved notes, audio time synchronization, line seeking, and transport controls.
- Added Vite development proxies for `/api` and `/media`.

## Verification

- `npm test`: 1 test passed.
- `npm run lint`: passed with no warnings.
- `npm run build`: passed.
- `uv run --extra dev pytest -q`: 12 tests passed; one upstream Starlette deprecation warning.
- Manual smoke through both development servers:
  - imported “Korte Nederlandse les” through the Vite proxy;
  - confirmed it reached `ready` with two rendered transcript segments;
  - selected “Hallo” and marked it known in the UI.

## Concerns

- Ollama was not running during the smoke test, so contextual lookup correctly displayed `Ollama unavailable`.
- The default stub TTS writes only a placeholder RIFF file, so real playback requires a configured Piper model.
