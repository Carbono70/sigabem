<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.
<!-- LOVABLE:END -->

## Project rules
- Cloud Storage is private distribution-only: catalog writes happen only via server RPCs; clients write only through an authenticated publisher reservation (publisher allowlist separate from the reader/validator allowlist, checked live server-side against confirmed Auth email or user_id); repository-only auth; users' files, positions, preferences and navigation sessions stay local. Signup grants no repository access.
- Static clients use native Cloud Auth/REST/RPC/Storage HTTPS and RLS, never an app API/Edge Function; registered release paths plus live validator approval govern Storage signing, trusted-origin signed ZIP GETs omit JWT, and logout preserves offline packages.
- Repository validation/comparison/download lives in browser-safe pure modules; download through the provider mutation guard before consent and atomic commit, with optional distribution metadata stored alongside the pinned package for trustworthy release comparisons.
- Package validation and navigation state are pure modules (`schema.ts`, `importer.ts`, `navigation.ts`) covered by `src/test/package.test.ts`; keep UI logic out of them.
- Import/restore validate locally before active-session ending consent; cancellation preserves both session and map, and atomic active→previous commit occurs only after consent. A provider ref-based mutation lock spans validation, dialog and commit so rapid starts/imports cannot race.
- Consult index and physically confirmed index are separate; sessions are pinned to package_id+package_version.
- Reading modes and imported section partition/checkpoints are pure navigation functions; persist mode in the pinned session to preserve behavior on reopening.
- Section narration takes precedence over individual instructions only in section mode; optional farewell finalization is persisted separately from manually confirmed arrival so playback can stay mounted.
- Start routes only through the provider's guarded beginSession; an immediate session ref prevents rapid starts replacing an active session.
- Navigation audio is owned by use-navigation-audio and one generation-guarded player: automatic instruction queues only in app_audio on content entry/review/resume, synchronous cancellation, success-only heard state and ended handling; legacy completo is manual and farewell is explicit, avoiding duplicate or stale playback without advancing checkpoints.
- Service worker: vite-plugin-pwa generateSW uses the resolved client environment build.outDir for globDirectory/swDest/Workbox; never assume dist/client or .output/public. Registration only via `src/lib/pwa-register.ts` guards.
- Generate the worker in a final buildApp hook after TanStack's static SPA shell; NetworkFirst uses precacheFallback to that shell for local navigations so never-visited deep links open offline.
- PWA builds refuse missing shell/chunks or incomplete/empty precache; the generated output report drives local static validation without publishing or a server runtime.
- Keep bottom navigation in normal document flow with exactly three equal-width columns and internally wrapping labels; use rem-aware auto-fit grids for other controls so enlarged text is never covered.
- Test fixtures are fictitious and live only in tests, never in the UI.
- Interface rehearsal is a separate session purpose gated by `interfaceTestability` (package publication_status AND route interface_test); it never alters status/eligible and reuses place/instruction/session guards.
- Output preference (`src/lib/prefs.ts`) is pure: screen-reader mode never plays recordings and the app never uses browser TTS.
- Setup is separate routes (home, audio choice, map choice, points, alternatives, preparation); no setup route imports a player because preference affects navigation recordings only.
- Route recommendation and its explanation share pure length-based logic in navigation.ts: valid finite nonnegative distances, deterministic ID ties and unknown-distance caveats, never legacy reasons or weighted graph costs. Choice/preparation preserve disclosures and explicit session start.
- Preference/session migration and physical-stage selection remain pure in `prefs.ts`/`prototype.ts`; legacy completo remains readable and review cannot confirm a different checkpoint.
- Presentation-only surface classes and icon badges are shared through global CSS and flow-ui; high contrast strips decorative colors without lowering disabled-label opacity.
- Global semantic tokens and local public font/icon files are authoritative; PWA generation requires those assets in its verified precache to preserve offline presentation.
- Optional map_info is validated in schema.ts; map-info.ts computes counts from manifest arrays and MapInformation shares honest metadata presentation. MAPA.txt is human documentation only and never a decision source; byteSize is local import evidence, not inferred expanded size.
- Bundle compatibility lives in a dependency-free pure module imported by schema validation and navigation guards; import/download/restore/reopening validate before consent or use, preventing cycles and preserving rejected local slots/session for recovery.
- Publisher upload protocol v1 (reserve → exact-path Storage INSERT → finalize/abandon) is documented in docs/EMPACOTADOR-UPLOAD-v1.md; SQL checks object metadata only, so clients must run the real importer before upload and downloads re-verify.
- Visual identity uses the approved kit files as-is (public/brand, public/icons, local TTF fonts); never redraw the lettering or filter the logo, and keep all of them in the verified PWA precache.

- User-visible interface copy uses mapa/mapas/Mapa/Mapas, including navigation, metadata, accessible labels, dialogs and errors; use “O mapa inclui os caminhos, roteiros e áudios.” Preserve technical bundle identifiers, functions, constants, JSON fields, route URLs, RPCs, schemas, upload contracts and ZIP contents, because this terminology change is presentation-only. Do not edit the local packager.
- /ajuda: static help, no audio. Add each local route to SW nav allowlist and serve-production localRoute (offline deep links).
