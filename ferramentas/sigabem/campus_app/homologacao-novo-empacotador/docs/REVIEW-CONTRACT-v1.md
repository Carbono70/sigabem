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
- **Novos registros:** toque/clique e seletor de coluna/linha produzem somente `method: "cell"`, `position_normalized: null`, área da célula. Toque seleciona no pointerup, após deslocamento de no máximo 8 CSS px; arrasto, rolagem, pointercancel e saída do SVG não selecionam.
- **Legados `pointer`/`keyboard`:** continuam como ponto aproximado com `position_normalized: [u,v]` e `uncertainty: {kind: "approximate_point"}`; UI indica a célula da marca legada, oculta o círculo, mas não converte nem apaga coordenadas. Nova seleção explícita substitui a marca por célula-área.
- **Trajeto** mostra o plano inteiro, sem zoom. **Trecho** (default com vínculos reais) usa uma janela estável equivalente à visão geral ampliada 2×, centrada no bbox do trecho sem ajustar a escala ao seu tamanho; controles 1×/1,5×/3× multiplicam essa base (global 2×/3×/6×). Rolagem/pan interno permite consultar trechos longos sem mudar seleção. Sem vínculos reais, mostrar o trajeto completo com aviso.
- A apresentação desfaz a normalização independente dos eixos: plano com razão física derivada do `extent`; EPSG:4326 usa span longitude × cos(latitude média) / span latitude (aproximação local), projeções métricas conhecidas usam spans. Sistemas desconhecidos mantêm plano normalizado com aviso de proporção indisponível. Todos os elementos usam o mesmo plano; inversa de `SVG.getScreenCTM()` seguida da divisão pelas dimensões do plano recupera u/v globais. Grade, marcações e bytes exportados não mudam.
- Coordenadas normalizadas **não implicam GPS**; a correção visual não calcula nem exporta posição geográfica do usuário.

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
  "exporter": { "app_id": "sigabem", "app_version": "0.9.1" },
  "author": { "display_name": "Nome informado", "verification": "declared/unverified", "role": "sender" },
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

- Quatro categorias novas: `poi_condition` = "Ponto de interesse", `script` = "Erro no roteiro", `audio` = "Problemas no áudio", `observation` = "Outros". `map_error` continua legível/exportável como "Erro no mapa (categoria anterior)" e aparece no editor somente para relato já salvo nessa categoria; sem recategorização silenciosa.
- `author` é **opcional**, compatível com exportações antigas sem nome. Quando presente, allowlist exata: `display_name`, `verification: "declared/unverified"`, `role: "sender"`. Identifica a pessoa **enviando**, não autentica nem reatribui os snapshots/relatos originais. Nome é metadado editável da conta (display_name/full_name/name) ou informado pelo usuário, nunca deduzido de e-mail. Não exportar metadata Auth bruta, email, tokens ou user_id.
- Nome obrigatório e não branco **apenas para envio** na UI; salvar para depois não exige nome. Preferência local por conta; até 80 caracteres NFC, sem controles/formatadores. Arquivo: `sigabem-anotacoes-<nome-seguro>-<YYYYMMDD-HHmmssZ>-<idcurto>.zip`: nome normalizado NFKC até 60 caracteres, caracteres Windows/path/control substituídos, nomes reservados protegidos; timestamp UTC com segundos e id alfanumérico curto. JSON `created_at` usa ISO UTC. API antiga sem senderName continua gerando exportação sem author.
- Editor: **Salvar para depois** ou **Enviar agora**. Enviar conclui a mesma gravação validada/autorizada antes de preparar ZIP da anotação; quota/falha de gravação mantém texto e bloqueio de alterações não salvas e não prepara ZIP. Falha de exportação após commit informa que a anotação já está salva. Painel pronto oferece Compartilhar direto no clique e download; nunca escolhe WhatsApp/destinatário, nem afirma recebimento. Cancelar não apaga o registro.
- `session_id` é a identidade da coleta criada para sessões novas; anotações antigas exportam `null` e a limitação de contexto legado é declarada. Nenhum `session_id` é fabricado retroativamente. Se a seleção misturar sessões, exporta `null`.
- `source_bundle.sha256` é o hash do arquivo de mapa em uso na captura; `null` quando desconhecido (anotações antigas), nunca inferido.
- `completed` é sempre `false`: a exportação não comprova conclusão de percurso.
- O ZIP **não contém** e-mail, id de conta, token ou qualquer credencial; a autoria é explicitamente não verificada.
- Reexportações mantêm `annotation_id` estáveis e geram `review_id` novo; edições mudam o conteúdo e cabe ao Revisor tratar conflito — nunca sobrescrita implícita.

### Limites e recusas

- ZIP final ≤ 50 MiB (52428800 bytes); conteúdo expandido ≤ 200 MiB (209715200 bytes); ≤ 2000 arquivos. Sem divisão de pacotes nesta etapa.
- Foto ausente, vazia, ilegível ou com MIME fora da tabela (jpeg/png/webp/gif), ou assinatura binária inconsistente, **recusa a exportação** — anexos nunca são omitidos silenciosamente. A assinatura não é decodificação integral da imagem. HEIC/HEIF ainda não são verificados nesta etapa.
- Esquema capturado no contexto (mesmo sem localização marcada), ou referenciado por marcação, que não está mais guardado (ou foi alterado) recusa a exportação.
- As fotos são os arquivos originais e **podem conter metadados** (EXIF etc.); o aplicativo não afirma removê-los.

### Proteções do envelope e do desenho

- Todos os paths são gerados pelo aplicativo, validados antes do ZIP e únicos; ids externos nunca compõem paths. Esquemas são deduplicados pelo SHA-256, não pelo `scheme_id`.
- Seleções com mesmo id/versão mas hashes de origem conhecidos diferentes são recusadas. Ao misturar origem desconhecida com conhecida, o hash agregado é `null`; cada snapshot conserva seu próprio hash.
- Referências de áudio usam `audio_sha256`/`audio_text_hash` capturados. Enriquecimento pelo mapa ativo exige coincidência exata de `sourceSha256`, além de id/versão; sem coincidência, o hash é desconhecido.
- `context` usa allowlist explícita: package_id, package_version, map_name, route_id, route_title, origin_name/destination_name quando capturados, reading_mode, section (id/title/ordinal quando real/text/audio_id/audio_sha256/audio_text_hash), instructions (id/text/landmark/segment_id/audio_id/audio_sha256/audio_text_hash), consult_index, confirmed_index, captured_at, session_id, source_sha256, campus_id, source_revision, scheme (scheme_id/scheme_version/scheme_sha256/path). Propriedades extras não são exportadas.
- `context_segments` opcional é lista limitada de ramos com `segment_id` único, `normalized_geometry` validada, e `start_node_id`/`end_node_id` textuais opcionais. Geometrias original/orientada, se fornecidas, devem ser LineString finitas. São desenhados pontilhados, distintos do trajeto. Nós de início/fim são derivados das extremidades normalizadas e ids dos segmentos, com nomes apenas quando fornecidos em description.origin/destination. Direção textual usa orientation.route_direction; setas seguem a geometria orientada, sem inventar POIs ou coordenadas.

## 4. Catálogo de limitações (campo `limitations`)

1. Nome informado identifica o remetente quando presente, mas não comprova autoria dos relatos; não contém e-mail, id de conta ou credenciais.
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

## Prédios reais opcionais e contexto compacto (2026-11-06)

- Esquema pode conter `building_context_version: 1` e `buildings: [{building_id, name: string|null, original_geometry: Polygon|MultiPolygon, normalized_polygons: polygons[rings[[u,v]...]]}]`. Ausente = legado sem prédios; nunca fabricar silhuetas.
- IDs únicos não vazios; coordenadas normalizadas finitas 0..1; originais finitas; cada anel fechado com pelo menos 4 pontos. Limites: 500 prédios, 100 polígonos por prédio, 100 anéis por polígono, 10000 pontos por anel, 100000 pontos totais somando originais e normalizados. Geometria inválida isola recurso gráfico com diagnóstico; mapa e navegação continuam válidos.
- Desenho próprio `path` atrás do trajeto, `fillRule="evenodd"` preserva holes; nome opcional acessível via title. Viewbox recorta também o contexto/prédios; bytes originais e caminhos/hash do contrato de exportação continuam intactos.
- Novos snapshots capturam `origin_name`/`destination_name` dos POIs reais e `section.ordinal` da partição validada do trajeto. Contexto exportado acrescenta só esses campos na allowlist. Legados mantêm título/id real e nunca recebem ordinal fabricado. Roteiro e metadados longos ficam no painel controlado pelo ícone documento no editor.

## Revisão de usabilidade 0.9.1 (somente apresentação)

- Identificação em uma linha com nomes reais completos disponíveis ao leitor de tela/title; permite quebra com fonte ampliada. Documento abre/fecha roteiro, com estado e painel associados. Barra compacta, bloqueio de alterações não salvas e primeira hidratação do shell preservados.
- Categorias em lista vertical de radios, sem alterar ids/hints nem legados. “Onde fica” identifica o desenho; “Descrição da localização (opcional)” com exemplo fica imediatamente acima do campo textual, separado de “Descrição da anotação”.
- Preferências oferece “Nome” e “Salvar nome”, reutilizando a preferência local por conta do editor/lista. Confirma gravação ou falha; não altera perfil remoto. Restauração de áudio/fonte mantém esse nome explicitamente. Sem conta, a navegação normal continua disponível.
- Contrato v1, schema/min_version dos mapas, dados e bytes originais permanecem inalterados.
