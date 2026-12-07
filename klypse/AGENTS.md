# KLYPSE

Preserve the documentary-inspired visual identity and the studio's browser-local workflows. Read the design and architecture documents before changing layout or persistence. Use the current Next.js docs bundled with the installed version when changing routing or build configuration.

- Keep browser-only capabilities in client components and media services. Preserve IndexedDB cleanup and revoke object URLs.
- Label analysis, live recording, and publishing demo states clearly. Provider secrets stay in component memory.
- Honor reduced motion and accessible keyboard interaction. Use the shared studio theme tokens.
- Run lint, type checks, applicable unit and browser tests, and a production build before shipping.

Project skills are in `.agents/skills/`. Use the relevant skill for design, motion, architecture, browser workflows, and visual QA.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
