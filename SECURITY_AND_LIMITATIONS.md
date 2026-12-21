# Security and validation limitations

This is preparation for a source-code demonstration, not deployment. Review the original source in a controlled environment and keep production credentials and personal/operational data outside Git.

## Audit of the published source baseline

Baseline `1d68a10ec4502ebf3dc3616c56c878236a6b4485`: 2 reachable commits and 1753 unique historical blobs reviewed. Plain-text and selected encoded-contact patterns were checked. A pattern scan does not prove absolute absence of secrets; historical blobs that were never reachable locally, external Lovable Git objects and backend data are outside its coverage.

Five distinct pnpm lock graphs were queried on 21 December 2026. Some graphs share dependencies; **do not add their advisory counts as unique project vulnerabilities**.

| Audit / package graph | Reported advisories | Critical | High |
|---|---:|---:|---:|
| sigabem-pnpm-1.json | 18 | 2 | 5 |
| sigabem-pnpm-2.json | 15 | 2 | 5 |
| sigabem-pnpm-3.json | 5 | 1 | 1 |
| sigabem-pnpm-4.json | 15 | 2 | 5 |
| sigabem-pnpm-5.json | 1 | 0 | 1 |

Known reports include frontend/build-tool dependencies and validators; these are registry advisories, not confirmed exploitability in every component or evidence of compromise. Historical lockfiles are retained to identify the source that was produced, not promoted as a current secure deployment. Python optional/native tool/model advisories were not comprehensively queried in this round.

The current test contact was corrected in three copies and the targeted assertion passed. The same contact remains in Git history; visibility must stay private pending the owner's explicit history/privacy decision. Real data, recordings, models, credentials and operational databases remain excluded.

## Functional validation recorded

The preparation previously checked Python syntax and selected package/profile tests; it did not establish a clean, complete desktop installation or run every frontend suite. On 21 December 2026, the corrected encoded-contact assertion was run in an isolated Gragoatá component copy: **1 passed, 17 not selected**. This is a targeted regression check, not full-suite approval.

No new full-suite, cross-platform, sensor, field-accessibility, emergency-response or medical validation is claimed. Historical experiment totals retain their original date/scope. Old snapshot dependencies can remain visible as provenance only with their known status disclosed; remediation should create honest new commits rather than rewriting what was produced.

## Reporting and data boundary

Local audit logs/backups may contain personal paths or old test literals; they are not part of the intended public files. Do not publish them or paste secret values in issues. No new public vulnerability-report email is invented; use the repository owner's approved contact mechanism after visibility decisions.
