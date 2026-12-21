# Third-party attribution and source boundaries

Prepared 21 December 2026. Project license and attribution were approved on 21 December 2026; see [the decision record](LICENSE_PROPOSAL.md), [LICENSE](LICENSE) and [COPYRIGHT](COPYRIGHT). Upstream code, software packages, fonts, models and assets retain their own terms.

| Component | Terms / evidence | Boundary |
|---|---|---|
| Proj4js, cartographic UI | MIT; full upstream author notice retained in `ferramentas/artista/web/proj4-LICENSE.md` | JavaScript is bundled as text; preserve the existing notice, including public upstream author contacts |
| polygon-clipping | MIT; existing full notice in `ferramentas/artista/web/polygon-clipping-LICENSE.md` | Bundled JavaScript; Mike Fogel / Alexander Milevski upstream credits retained |
| Atkinson Hyperlegible Next | Existing font notice `Atkinson-Hyperlegible-Next-LICENSE.txt` in frontend/reference trees | Preserve font-specific terms and names; binary font files are excluded from this source export |
| React, TanStack, Vite, OpenLayers and related frontend packages | Independent package terms; manifests/locks retained | Not vendored as installed dependencies; five distinct pnpm lockfiles were audited for advisories |
| Python tooling, ReportLab, image/geospatial/transcription tools | Separate package terms; local runtime and vendor directories excluded | The published minimal requirements are not a complete redistributable runtime SBOM |
| Piper and voice/phonemizer tooling | Engine/tool licenses differ from model/voice licenses | Source scripts reference separately installed tools; do not infer rights over models or recordings |
| Dii voice model, TigreGotico / OpenVoiceOS | [Model card](https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii), CC-BY-NC-ND-4.0 | Weights/recordings absent; do not describe them as GPL or unrestricted commercial assets |
| Supertonic models and other audition voices | Model-specific terms, including OpenRAIL references in historical scripts | Weights and generated recordings excluded; review exact artifacts before distribution |

Public upstream author contacts in required license notices are legitimate attribution and are preserved. They are distinct from the private operational contact corrected in test expectations. The inventory is a source-boundary review, not a claim that every optional runtime/model can be redistributed under the proposed project license.

The owner's statement authorizing the selected contents is the basis used for this preparation. This inventory does not erase other contributors' ownership, grant institutional endorsement, or authorize publishing databases, private media or excluded model weights. Source authorship/provenance and a deployable product's license compliance are related but different review scopes.
