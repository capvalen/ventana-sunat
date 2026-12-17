# Taste

## Workflow & Communication
- Prefers the assistant to keep working autonomously through diagnostics without stopping to ask permission ("no te cortes, continua") — err on the side of continuing rather than pausing. Confidence: 0.6

## Coding Style
- Prefers minimal implementations without animated effects — no animated transitions/sliders, and shared modules kept to just the essentials (colors, icons, ttk styles). Confidence: 0.7
- For desktop GUIs, wants no classic OS window frame: an in-app title bar with its own minimize/maximize/close buttons (close in red) and rounded corners, drawn by the app itself. Confidence: 0.7
- Prefers UI controls drawn by the app with its own colors/icons over default ttk/OS widgets (e.g. replacing `ttk.Notebook` tabs with custom tab widgets) when the default look is not visually pleasant. Confidence: 0.55
- Wants the app version kept in a single dedicated, editable constant (the Python equivalent of the `version` field in a JS `package.json`), which the UI reads to display — not hardcoded in several places. Confidence: 0.6
