> Private hosting was explicitly authorized by the owner on 17 December 2026. This records the authorization provided to this workflow; it does not override third-party license terms. Public release has not been authorized. See RELEASE_SCOPE.md for the exact publication boundary.

# SIGABEM

Tools for accessible campus mapping, field inspection, and the preparation of text and recorded-audio navigation packages.

SIGABEM connects local Python services and browser interfaces with mobile React/TypeScript applications. It includes map editing, tactile-paving inspections, evidence review, package preparation, and application validation.

**Status:** source export under review. This is not a self-contained portable distribution. Private hosting has been authorized by the owner; the publication receipt records the destination and commit.

## Components

| Location | Purpose |
|---|---|
| `ferramentas/sigabem/` | Mapping, media, fieldwork, package preparation, and local services |
| `ferramentas/sigabem/hub/` | Tool launcher and path configuration |
| `ferramentas/sigabem/campus_app/` | Navigation clients and package preparation; validation versions are preserved |
| `ferramentas/sigabem/field_assistant/app-20261106/` | Gragoatá Campo, a separately named publication target |
| `ferramentas/sigabem/homologador/` | Validation harness and reference snapshots |
| `ferramentas/artista/` | Cartographic drawing tool |
| `scripts/` | Documentation generators and checks |

## Development and execution

The original Windows x64 installation separates applications (`ferramentas/`), installed runtimes (`runtime/`), and project state (`dados/`). Junctions connect application paths to external resources. Runtimes, real databases, media, junctions, and installed dependencies are excluded here.

Do not run the root portable-package launchers or `configurar.py` in this export: they require a complete portable installation. A standalone desktop installer and complete dependency manifest remain pending. Use `ferramentas/sigabem/hub/config.exemplo.json` to plan isolated paths; never point experiments at operational databases.

The web clients have separate package manifests and pnpm lockfiles. After selecting a client, compatible Node.js/pnpm versions, and reviewed service settings, the declared workflow is:

```powershell
cd ferramentas/sigabem/campus_app/frontend-validation
pnpm install --frozen-lockfile
pnpm run dev
```

Gragoatá Campo has a separate package root at `ferramentas/sigabem/field_assistant/app-20261106/`, with the same declared install/dev workflow. Binary UI assets were omitted conservatively and may be needed before a successful build. These commands were not executed during preparation and are not a verified clean-machine installation.

## Validation

Frontend manifests declare `pnpm run test`, `pnpm run lint`, and `pnpm run build`. Desktop tests live with their modules. Use isolated environments and synthetic data.

The earlier preparation checked syntax for 529 Python files and verified source hashes. Application tests and frontend builds were not run in this export. Historical reports do not establish physical accessibility, routing accuracy, or sensor validity.

## Privacy, provenance, and rights

Real maps, recordings, operator records, databases, browser profiles, model weights, and execution reports stay outside Git. Fixtures, contacts, personal paths, and service identifiers still require review. Gragoatá Campo must be compared with existing GitHub/Lovable history before repository extraction; preserve all reference versions until then.

No new license has been assigned. Preserve upstream notices and confirm authority to upload institutional code, even to private repositories. Initial publication requires approval and must be private; public release requires separate approval.

See [preparation notes](PREPARACAO.md), [original Portuguese README](README.pt-BR.md), [publication review](PUBLICATION_REVIEW.md), and the preserved module contracts and technical guides.

## Private repository

Canonical private repository: [Carbono70/sigabem](https://github.com/Carbono70/sigabem). The initial source push has been verified against its local commit. Operational data and local-only audit reports are not included.
