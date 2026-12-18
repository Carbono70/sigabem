# Transições tátil ↔ orientação métrica — consumidor 0.17.0

Contrato alinhado com o documento congelado do Empacotador `GUIDANCE-TRANSITIONS-v1.txt`. O Editor guarda planos `sigabem.orientation-transition/1`; o app recebe eventos de roteiro adaptados, nunca entidades cruas, spans ou conectores inferidos.

Capacidade obrigatória `guidance-transitions-v1`, mínimo `0.17.0`; campo opcional `manifest.guidance_transitions` com `contract_version`, `schema_version:1`, `source_revision`, `source_sha256`, `entries`. Pacotes anteriores sem a extensão continuam aceitos, com a política atual de lista compartilhada e os bloqueios editoriais preservados.

Cada evento operacional é `leave_tactile`, `resume_tactile` ou `before_vehicle_zone`, com vínculos exatos `route_id`, `section_id`, `at_instruction_id` e `instruction_id` iguais; âncora `segment_id/fraction/direction/segment_revision/segment_sha256`; métodos `tactile_follow|metric_guidance`; distância `meters/method/source/uncertainty_m`; `reference_kind` (`operational_point|physical_landmark|tactile_physical`), marco, superfície, risco de veículos, evidências e revisão.

Só `reviewed+verified`, conexão `confirmed`, passagem física confirmada, autoria/data ISO, marco/superfície/métrica com fonte/incerteza e instrução/áudio existentes podem operar. Rascunhos ou rejeitados nunca liberam orientação; podem permanecer como metadados inertes de revisão, sem completar campos desconhecidos. A exportação operacional do produtor não inclui planos sem vínculo revisado.

O método de destino também precisa corresponder ao segmento ancorado: `metric_guidance` exige `piso_tatil=false`; `tactile_follow` exige `piso_tatil=true` e `tatil_interrupcoes=false` explícitos. Estado desconhecido não vira continuidade tátil nem ausência de piso. A âncora exportada é a de destino da mudança; não se antecipa uma orientação métrica para um segmento ainda tátil.

**Limite explícito:** evento antecede a instrução. Portanto uma âncora operacional deve estar no início orientado: fração 0 em `forward`, fração 1 em `reverse`. Frações são sempre A→B geométricas, não são invertidas na leitura. Ponto interior exige divisão rastreável no Editor e reimportação/revisão; não se antecipa um giro de 11,7 m para o início de outro segmento nem se cria uma junção por proximidade. Draft interior é somente consulta.

O sentido é conferido com `route.oriented_path`: adaptadores explícitos aceitam o formato existente `{id,forward:boolean}` e o formato tipado `{segment_id,direction}`; campos conflitantes são recusados. Ida/volta exigem seus próprios eventos, sem espelhamento textual automático.

## Integridade e invalidação

- Raiz compara revisão e `manifest.source_info.sha256`, não apenas dados copiados dentro da extensão.
- Revisão do segmento compara `manifest.segment_revisions[id]`.
- `manifest.segment_provenance[id]` carrega `{revision,sha256,canonical_json}`. O app recalcula SHA-256 UTF-8 da string Python exata e compara estruturalmente `JSON.parse(canonical_json)` ao registro real de `manifest.segments`. Assim 1.0/1 não causa divergência falsa, mas alteração de geometria, atributos, revisão ou sentido invalida o evento.
- O hash nativo `{id,rev,data}` e o hash do segmento snapshot são diferentes objetos e não são comparados como iguais.
- Importação, revalidação dos slots e guardas de navegação mantêm esses limites; uma sessão precisa conservar os requisitos de confirmação do mapa/versão usados.

## Consumo e confirmação

O aviso aparece antes da instrução vinculada. Na seção com eventos, o player usa instruções individuais e para a fila no próximo evento, sem tocar o áudio agregado que atravessaria o bloqueio. O usuário recebe a orientação revisada, confirma o marco/decisão ou o reencontro/alinhamento tátil, e somente depois recebe a continuação. Alertas de veículos aparecem antes da zona; não prometem prioridade ou segurança.

Confirmar um evento não altera `confirmedIndex`, chegada nem posição presumida. O fim do trecho só pode ser confirmado após os eventos exigidos. Terminar áudio não confirma nada. Rever instruções anteriores mostra o conteúdo sem reescrever o último ponto confirmado. O modo completo sem checkpoints é recusado para trajetos com transições. Preferência de leitor não toca gravações nem cria TTS.

Método métrico não equivale a acessibilidade, piso tátil instalado, alerta físico ou liberação de cadeira de rodas. Metros cartográficos aparecem como estimativa, com fonte/incerteza explícitas; nenhuma dimensão de peça é presumida. Sem evidência ou revisão, o percurso continua bloqueado.

## Verificações e limites

Regressões cobrem fonte/revisão, sentido, âncora interior, vínculo de instrução, passagem física, métrica, capacidade, canonical JSON Python, hashes copiados adulterados, fila de áudio e confirmação manual separada de chegada. O ZIP de transições gerado pelo produtor é **sintético**, com WAVs silenciosos, e não comprova condições em campo. O ZIP real r2422 continua somente para consulta; não recebeu aprovação, áudio ou transição operacional nova.

Os acordos de 0.16.0 permanecem: mapa → apoio tátil → mesma lista origem/destino → unidade/acesso → alternativas → preparação → Iniciar → confirmações manuais → chegada e Siga Bem. Sensores, localização ampla e listas distintas continuam futuros. Autenticação, autorização do anotador, hashes/importador, biblioteca e PWA não são substituídos por esse recurso.

Defensive approval scope guard: Legacy absence of approval_scope or explicit physical_guidance permits evaluation of all existing physical gates. topology_and_route_logic and every unknown/null/number scope make transitionOperational false. Reviewed entries then fail manifest validation; draft entries remain inert. Topology approval never substitutes for physical passage evidence.

