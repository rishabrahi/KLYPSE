# KLYPSE

KLYPSE is a browser-local studio for turning longer footage into short clips. Start with sample footage or a local file, explore suggested cuts, trim and caption a clip, then draft a release plan.

## Run locally

You’ll need Node.js 22 or newer.

```sh
npm ci
npm run dev
```

Open http://localhost:3000 and choose **Open studio**. The dashboard is at http://localhost:3000/dashboard.

## Workflow

- **New project** accepts a local video, a supported source URL, or the bundled sample. Browser-supported media plays directly. Local media is saved to IndexedDB.
- **Clip library** organizes editable candidates across the active workspace. Analysis creates explicitly labeled sample cuts and transcripts.
- **Editor** previews crop, aspect ratio, captions, audio, and timing. Queued clips can be downloaded as a JSON edit plan.
- **Live studio** rehearses clip capture from sample footage. **Publishing** stores a local calendar and demo queue.
- **Settings**, **Creators**, **Storage**, and **Analytics** manage workspace preferences, browser files, and local or clearly labeled example activity.

Provider fields validate configuration locally. API keys stay in memory and are never saved to browser storage. AI processing, recording, social publishing, and rendering need separate integrations.

## Verification

```sh
npm run lint
npm run typecheck
npm run test:unit
npm run build
npx playwright install chromium
npm run test:e2e
```

Set `PLAYWRIGHT_BASE_URL` to run Playwright against an existing server. The suite includes desktop, tablet, and phone viewport profiles.

See [Design system](DESIGN_SYSTEM.md), [Animation guidelines](ANIMATION_GUIDELINES.md), [Component catalog](COMPONENT_CATALOG.md), and [Project architecture](PROJECT_ARCHITECTURE.md).
