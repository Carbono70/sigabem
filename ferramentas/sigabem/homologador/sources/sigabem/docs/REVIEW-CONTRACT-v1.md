# Contrato de revisão de campo v1 (sigabem-field-review)

Status: implementado no aplicativo nesta etapa. O Revisor (ferramenta que receberá o arquivo) **ainda não está integrado**; este documento é o envelope que ela deve consumir. O exemplo real de esquema enviado pela proposta do Empacotador (`status: proposal_example_not_a_distribution`) é apenas referência de contrato: **nunca** é embutido no aplicativo nem distribuído como mapa.

## 1. Recursos de revisão no mapa (opcionais)

Extensão opcional do manifesto do mapa (`manifest.json`):

```json
"review_resources": {
  "schema_version": 1,
  "capabilities": ["review-scheme-v1", "review-location-v1"],
  "index_path": "review/index.json",
  "index_sha256": "<hex sha256 do arquivo de índice>"
}
```

- `index_path` deve ser caminho seguro dentro de `review/` terminando em `.json`.
- O índice é `{ "schema_version": 1, "schemes": [{ "route_id", "scheme_id", "scheme_version", "path", "sha256" }] }`, um esquema por trajeto, paths únicos e seguros.
- Cada esquema é validado por completo no import: `source.package_id`/`package_version` devem casar com o manifesto; `route_id`, seções, instruções e segmentos referenciados devem existir e ser coerentes; coordenadas finitas; `normalized_geometry` em pares `[u,v]` entre 0 e 1; grade fixa com 1..26 colunas (A..Z) e 1..100 linhas; ids únicos; hash SHA-256 do índice e de cada esquema conferido contra os bytes reais do ZIP.
- O aplicativo guarda os **bytes originais** do índice e dos esquemas no pacote armazenado e os revalida (hash + forma) a cada reabertura/restauração. Bytes adulterados bloqueiam a restauração.
- Recursos inválidos **isolam a função gráfica com aviso** ("Marcação no esquema indisponível…"): o mapa continua importando e a navegação normal nunca é afetada. Geometria inválida nunca é liberada.
- Mapas antigos sem `review_resources` seguem funcionando; a anotação fica somente textual.
- O aplicativo **renderiza o próprio SVG** a partir dos dados validados; SVG/HTML importados nunca são executados.

## 2. Grade e localização (review-location-v1)

- Grade fixa por esquema: colunas `A..Z` (máx. 26), linhas `1..N` (máx. 100), origem no canto superior esquerdo. Zoom e tamanho de tela **nunca** mudam a célula.
- `u/v = 1` cai na última célula; bordas internas usam `floor`.
- Uma célula (ex.: `C4`) é uma **ÁREA**: `position_normalized: null` e `uncertainty: { kind: "cell_area", normalized_bounds: [u0, v0, u1, v1] }`.
- Marcação por toque/clique (`pointer`) ou teclado (`keyboard`) é **ponto aproximado**: `position_normalized: [u, v]` com a célula correspondente, `uncertainty: { kind: "approximate_point" }`. Sem precisão métrica falsa.
- Coordenadas normalizadas **não implicam GPS**; o esquema pode ser distorcido e o aplicativo não calcula coordenadas reais a partir dele.

Objeto `location` da anotação (v1):

```json
{
  "schema_version": 1,
  "scheme_id": "…", "scheme_version": "…", "scheme_sha256": "<hex>",
  "coordinate_system": { "id": "EPSG:4326", "axis_order": ["longitude", "latitude"] },
  "extent": [minX, minY, maxX, maxY],
  "orientation": { "north": "up", "normalization_origin": "top-left", "route_direction": "A -> B" },
  "grid": { "columns": 8, "rows": 8, "fixed": true },
  "method": "cell | pointer | keyboard",
  "cell": "C4",
  "position_normalized": [0.3, 0.4] ,
  "uncertainty": { "kind": "approximate_point" },
  "source_geometry_refs": [],
  "description": "texto livre do campo “Onde fica”"
}
```

## 3. Exportação (sigabem-field-review v1)

Fluxo na interface: selecionar registros próprios → resumo (quantidade, fotos, mapa/versão) → **Preparar arquivo** → **Baixar arquivo** (sempre disponível) e **Compartilhar** (quando `navigator.canShare({files})` permite). O compartilhamento é acionado diretamente pelo clique com o ZIP já preparado; cancelar o compartilhamento não é falha. Mudança de seleção, conteúdo ou conta invalida o arquivo preparado. Não é possível misturar mapas/versões numa exportação; exportar sem concluir o percurso é válido.

### Estrutura do ZIP

```
review.json          envelope principal (abaixo)
relatorio.txt        resumo legível em português
review/index.json    esquemas dos snapshots e das marcações (sem duplicar)
review/<sha256>.json bytes originais validados; versões do mesmo id coexistem por hash
photos/<uuid-gerado>.<ext> fotos originais (ext por MIME e assinatura verificados)
integridade.json     { schema_version: 1, files: [{ path, bytes, mime, sha256 }] }
                     cobre TODOS os arquivos, inclusive review.json, exceto ele mesmo
```

### review.json

```json
{
  "format": "sigabem-field-review",
  "schema_version": 1,
  "review_id": "<UUID NOVO a cada exportação>",
  "session_id": "<string|null>",
  "created_at": "<ISO>",
  "completed": false,
  "exporter": { "app_id": "sigabem", "app_version": "0.7.0" },
  "source_bundle": {
    "package_id": "…", "version": "…",
    "sha256": "<hex|null>", "source_revision": "<número|texto|null>",
    "campus_id": "<string|null>", "map_name": "<string|null>"
  },
  "annotations": [{
    "annotation_id": "<id estável da anotação>",
    "created_at": "…", "updated_at": "…",
    "category": "poi_condition | map_error | script | audio | observation",
    "description": "…", "location_text": "…",
    "persistence": "permanent | temporary | unknown",
    "context": { "…snapshot imutável da captura…" },
    "location": { "…objeto v1…" } ,
    "photo_refs": [{ "id", "path", "mime", "bytes", "sha256", "name" }]
  }],
  "resources": {
    "schemes": [{ "scheme_id", "scheme_version", "sha256", "path" }],
    "audio": [{ "audio_id", "status": "not_included", "reason": "…", "sha256?", "text_hash?" }]
  },
  "limitations": [ "…" ]
}
```

- `category` preserva o enum interno; rótulos de interface: `poi_condition` = "Ponto ou condição do caminho", `map_error` = "Erro no mapa", `script` = "Roteiro", `audio` = "Áudio", `observation` = "Observação". Subcategoria é reservada para o futuro.
- `session_id` é a identidade da coleta criada para sessões novas; anotações antigas exportam `null` e a limitação de contexto legado é declarada. Nenhum `session_id` é fabricado retroativamente. Se a seleção misturar sessões, exporta `null`.
- `source_bundle.sha256` é o hash do arquivo de mapa em uso na captura; `null` quando desconhecido (anotações antigas), nunca inferido.
- `completed` é sempre `false`: a exportação não comprova conclusão de percurso.
- O ZIP **não contém** e-mail, id de conta, token ou qualquer credencial; a autoria é explicitamente não verificada.
- Reexportações mantêm `annotation_id` estáveis e geram `review_id` novo; edições mudam o conteúdo e cabe ao Revisor tratar conflito — nunca sobrescrita implícita.

### Limites e recusas

- ZIP final ≤ 50 MiB; conteúdo expandido ≤ 200 MB; ≤ 2000 arquivos. Sem divisão de pacotes nesta etapa.
- Foto ausente, vazia, ilegível ou com MIME fora da tabela (jpeg/png/webp/gif), ou assinatura binária inconsistente, **recusa a exportação** — anexos nunca são omitidos silenciosamente. A assinatura não é decodificação integral da imagem. HEIC/HEIF ainda não são verificados nesta etapa.
- Esquema capturado no contexto (mesmo sem localização marcada), ou referenciado por marcação, que não está mais guardado (ou foi alterado) recusa a exportação.
- As fotos são os arquivos originais e **podem conter metadados** (EXIF etc.); o aplicativo não afirma removê-los.

### Proteções do envelope e do desenho

- Todos os paths são gerados pelo aplicativo, validados antes do ZIP e únicos; ids externos nunca compõem paths. Esquemas são deduplicados pelo SHA-256, não pelo `scheme_id`.
- Seleções com mesmo id/versão mas hashes de origem conhecidos diferentes são recusadas. Ao misturar origem desconhecida com conhecida, o hash agregado é `null`; cada snapshot conserva seu próprio hash.
- Referências de áudio usam `audio_sha256`/`audio_text_hash` capturados. Enriquecimento pelo mapa ativo exige coincidência exata de `sourceSha256`, além de id/versão; sem coincidência, o hash é desconhecido.
- `context` usa allowlist explícita: package_id, package_version, map_name, route_id, route_title, reading_mode, section (id/title/text/audio_id/audio_sha256/audio_text_hash), instructions (id/text/landmark/segment_id/audio_id/audio_sha256/audio_text_hash), consult_index, confirmed_index, captured_at, session_id, source_sha256, campus_id, source_revision, scheme (scheme_id/scheme_version/scheme_sha256/path). Propriedades extras não são exportadas.
- `context_segments` opcional é lista limitada de ramos com `segment_id` único, `normalized_geometry` validada, e `start_node_id`/`end_node_id` textuais opcionais. Geometrias original/orientada, se fornecidas, devem ser LineString finitas. São desenhados pontilhados, distintos do trajeto. Nós de início/fim são derivados das extremidades normalizadas e ids dos segmentos, com nomes apenas quando fornecidos em description.origin/destination. Direção textual usa orientation.route_direction; setas seguem a geometria orientada, sem inventar POIs ou coordenadas.

## 4. Catálogo de limitações (campo `limitations`)

1. Autoria não verificada: o arquivo não contém identificadores da conta.
2. Áudios do mapa não incluídos; apenas referências com `status: "not_included"`.
3. Fotos originais podem conter metadados do aparelho.
4. Marcações são áreas de célula ou pontos aproximados; não são coordenadas de GPS.
5. A exportação não comprova conclusão do percurso (`completed=false`).
6. Anotações antigas podem não ter identidade de sessão nem hash do mapa (contexto legado).

## Metadados de acessibilidade por segmento (correção 2026-11-06)

Substitui qualquer instrução anterior sobre `tatil_alerta`. Aplica-se a `segments[]` e, quando presentes, a `context_segments[]`.

| Campo | Tipo | Semântica |
|---|---|---|
| `ramp` | `boolean \| null` (obrigatório em `segments`) | `true` rampa, `false` sem rampa, `null` **não informado** (nunca coagido a `false`; não bloqueia o esquema). Tracejado só quando `ramp === true`. Texto: “Rampa: sim/não/não informada”. |
| `slope_direction` | `"forward" \| "reverse" \| null` | Sentido da inclinação; `null` não permite concluir sentido. |
| `tactile_paving` | `boolean \| null`, opcional | Representa `piso_tatil` da fonte. Validado separadamente; nunca confundido com alerta. Descrito em texto (sim/não/não informada), nunca como ícone/bloco de alerta. |
| `alert_surface` | `boolean \| null`, opcional | Metadado legado/opcional. **Ausência é aceita sem aviso, não é pendência e não significa ausência física de alerta.** Não recebe default; valores presentes são preservados. O app nunca infere bloco pontual, posição ou checkpoint e nunca narra “Piso de alerta cadastrado” por segmento. |

Strings, números ou outros tipos nesses campos invalidam o esquema (isolando apenas a função gráfica). Alertas pontuais futuros exigirão entidades próprias no contrato; não existem nesta versão. Os bytes originais do esquema são preservados em importação, snapshot e exportação, portanto um campo omitido continua omitido.
