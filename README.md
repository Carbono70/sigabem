# SIGABEM

Research software for accessible campus mapping, tactile-paving field inspection, evidence review, and preparation of text/recorded-audio navigation packages. It combines local Python tools, browser interfaces and preserved mobile-web client versions.

## Portfolio purpose and status

This repository is being prepared as a **source-code demonstration and provenance record** of the project developed by the owner. It lets reviewers inspect implementation, structure and documented work. The source is research/prototype material; it does not certify physical accessibility, navigation accuracy, emergency response or production readiness.

Canonical repository: https://github.com/Carbono70/sigabem. **Public source demonstration**, opened with the owner's explicit approval on 21 December 2026. Project license for original content: **GPL-3.0-or-later**, approved by the owner. **Copyright (c) 2026 Ricardo Campanha Carrano.** See [LICENSE](LICENSE), [COPYRIGHT](COPYRIGHT) and the [license decision](LICENSE_PROPOSAL.md). Third-party terms remain independent.

The source baseline is the prepared Nitro export. The operational installation remains on the Nitro, outside this repository copy. Component/reference versions are deliberately retained. Gragoatá Campo also has its own private repository; its subtree extraction did not remove or rewrite these copies.

## Implementation to inspect

| Source area | What it demonstrates |
|---|---|
| `ferramentas/sigabem/` | Local map/media/fieldwork tools and services |
| `ferramentas/sigabem/campus_app/` | Navigation clients and package preparation |
| `ferramentas/sigabem/field_assistant/app-20261106/` | Gragoatá Campo field application |
| `ferramentas/sigabem/homologador/` | Isolated validation harness and reference copies |
| `ferramentas/artista/` | Cartographic drawing interface |
| `scripts/` | Documentation generators and checks |

## Development and validation boundary

The repository is a selected source export. The complete portable installer, external runtimes, operational databases, recordings, model weights and some binary assets are not included. Inspect a component's source/manifest before preparing an isolated development environment. Root portable launchers and `configurar.py` require a complete operational layout and must not be used as a clean-clone installation recipe.

Web clients have independent package roots, including `ferramentas/sigabem/campus_app/frontend-validation/` and the field application. Their lockfiles preserve historical versions with known advisories. Perform dependency remediation in a separate development copy before starting servers or accepting external files. This archive does not promise that `install`, `build` or the entire test suite will pass without the separately documented artifacts.

The preparation previously checked Python syntax and selected package/profile tests; it did not establish a clean, complete desktop installation or run every frontend suite. On 21 December 2026, the corrected encoded-contact assertion was run in an isolated Gragoatá component copy: **1 passed, 17 not selected**. This is a targeted regression check, not full-suite approval.

See [security and limitations](SECURITY_AND_LIMITATIONS.md) for the current dependency audit, data exclusions and unresolved issues. Successful selected tests/builds are not substitutes for complete operational validation.

## Authorship, licensing and release review

- [Authorship and provenance](AUTHORSHIP_AND_PROVENANCE.md): source commits, historical boundaries and preparation changes.
- [License proposal](LICENSE_PROPOSAL.md): proposed original-content license and suggested copyright attribution.
- [Third-party attributions](THIRD_PARTY_ATTRIBUTIONS.md): external components keep their own terms.
- [Public release checklist](PUBLIC_RELEASE_CHECKLIST.md): owner decisions and checks before visibility changes.

Real databases, participant/operator records, captures, recordings, field evidence, model weights, browser profiles and credentials remain outside the publication. Historical documentation may reference excluded local artifacts. Retain original source versions and do not infer a working runtime bundle from their presence in a source archive.

## Contact

Public project contact, designated by the owner: [carbonosetenta@gmail.com](mailto:carbonosetenta@gmail.com).
