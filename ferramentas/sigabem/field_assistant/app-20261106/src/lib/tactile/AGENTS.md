## Architecture rules
- Route and tactile screen changes share screen-top's document reset; keys are committed screen identities only, never autosave/sensors/form state, and history restoration cannot replay old offsets.
- New executions carry local-only complete_flow version/stage completion; drafts stay coverage unknown and finalize checks fresh evidence/completion before assigning full. Unmarked/frozen histories preserve literal coverage.
- Camera requests serialize and use cancellation revisions; editable step-entry opens preview once and cleanup stops late streams without stopping an active recorder.
- Per-type colour pickers write independent textual answer keys; generic historical colour is display-only and never used to initialize them, keeping exchange record-string compatibility without schema changes.
- Condition validation is shared by forward navigation and finalization; explicit unknown is an answer, empty is not. Dimension text commit stays separate from required-field validation so backward correction remains available.- Tactile localization uses its own lazy OpenLayers viewport with packaged vectors and geographic accuracy circles; shared field-map behavior remains unchanged.
- Tactile map labels use supplied attributes without a zoom cutoff when enabled; canvas colors resolve semantic CSS tokens to sRGB for portable OpenLayers rendering.
- Media chunks store owned bytes checked against a capture-time hash; photo recovery (≤ photo limit) is read-only and accepted only on exact original size+hash, because WebKit may return whole sources for persisted slices.
- Capture and sensors share a take's monotonic origin and freeze its endpoint before storage waits; take-owned completion fences retakes against pending writes and stale synchronization.
- Module3 uses explicit mission validation, a per-take local ledger and step-scoped evidence; transactional finalization revalidates fresh media and ZIP serializes only selected evidence, while module1/2 snapshots remain unchanged.
- Module3 evidence edits use render diffs against an optimistic per-segment queue retained until commit/retry; occurrence observation and passage fencing share the controller so timestamps cannot migrate across segment boundaries.

