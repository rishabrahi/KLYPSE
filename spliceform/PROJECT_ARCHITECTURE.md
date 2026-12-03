# Project architecture

Next.js App Router serves the public site from `src/app/page.tsx`. Studio routes share the layout in `src/app/(studio)`. Feature code is grouped below `src/features`.

Zustand stores workspace metadata in localStorage. The browser media service writes uploaded videos to IndexedDB and manages object URLs during playback. Settings maintain a separate preferences store. Provider credentials live only in the mounted settings form.

Sample projects, clips, and calendar entries are seeded in `src/data/studio.ts`. The demo clip analysis and live rehearsal are local processes. The downloadable edit plan contains the settings for clips queued from the active workspace. There is no server-side AI, media processing, or third-party account connection.

Run `npm run build` to export the production site to `out/`. The project analysis and editor pages read their IDs from the URL query so this static deployment can open both bundled and user-created projects. Use `npm run dev` for local development. Playwright tests validate the studio across viewport profiles.
