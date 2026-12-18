# Declaração opcional de compatibilidade — app 0.11.0

Complementa EMPACOTADOR-UPLOAD-v1.md e EMPACOTADOR-UPLOAD-v2.md. **As chamadas antigas e os respectivos `p_release` strict permanecem inalterados.** Não envie novas chaves dentro de `p_release`.

## Novas chamadas de reserva

Mesmo Auth nativo, HTTPS RPC e publicador autorizado ao vivo; mesmos INSERTs Storage, MIME, caminhos server-generated, finalize/status/abandon e tratamento de incerteza dos contratos anteriores.

ZIP <=50MiB:
`POST /rest/v1/rpc/reserve_distribution_upload_with_compatibility`
```json
{"p_release":{"package_id":"<id real>","package_version":"<versão real>","sha256":"<hash ZIP>","bytes":1234,"publication_status":"interface_test","map_name":"<nome real>"},"p_declaration":{"manifest_schema_version":1,"compatibility":null}}
```
Multipart:
`POST /rest/v1/rpc/reserve_distribution_upload_v2_with_compatibility`
```json
{"p_release":"<objeto release v2, sem novas chaves>","p_distribution":"<objeto distribution.json v1>","p_index_sha256":"<SHA dos bytes originais do índice>","p_index_bytes":1234,"p_declaration":{"manifest_schema_version":2,"compatibility":{"app_id":"sigabem","min_app_version":"0.10.0","required_features":["mp3-audio-v1","large-package-v1"]}}}
```
Exemplos esquemáticos: objetos/valores devem vir dos arquivos reais, não destas strings ilustrativas. O publicador do app deriva `p_declaration` do manifest do ZIP após validação local completa; o empacotador deve fazer o mesmo, não inferir da versão do pacote. Schema1 sem compatibility declara null; schema2 exige objeto. `max_app_version` opcional numérico x.y.z, conferido pelo consumidor/importador0.11.0. Unknown required features são recusadas pelo consumidor; declarar não prova integridade.

## Respostas, imutabilidade e idempotência

Resposta é **exatamente o recibo de reserva v1/v2**, inclusive `already_published`; upload/finalização não mudam. Reserva e declaração são gravadas na mesma transação/advisory lock `sigabem-dist:<package_id>` e falham juntas. A declaração é congelada por id+versão+SHA; retry com a mesma declaração é idempotente; declaração diferente retorna `compatibility_conflict`409. Uma release antiga publicada sem declaração não pode ser reescrita por esta chamada (`published_metadata_immutable`409). Gere nova versão para declarar novos metadados. Cancelamento preserva a declaração congelada; retentar mesmo conteúdo/declaração após abandono segue regras anteriores. Nenhuma identidade/hash/sequence é redefinida, crossformat continua protegido.

Não use as novas chamadas para retentar publicação antiga que não tinha declaração: use a mesma chamada antiga. As novas reservas são opcionais; produtor0.10 continua operacional e desconhecido no catálogo.

## Consulta nova, sem quebrar leitores antigos

`POST /rest/v1/rpc/distribution_catalog_v3` com `{}` e sessão de leitor aprovado ao vivo. Retorna a shape v2 discriminada ZIP/multipart com `created_at` servidor e campos `manifest_schema_version`, `compatibility` adicionais nullable. Os RPCs catálogo v2 e legacy SELECT continuam intactos. Só a release atual publicada com SHA correspondente expõe a declaração; reservas privadas não aparecem. Sem declaração antiga = null/desconhecida, sem backfill inventado.

Consumidor ordena `created_at DESC`, inválidas/ausentes no fim, desempates determinísticos id/versão/hash, nunca sequence entre mapas distintos. Indica Compatível/Incompatível/Compatibilidade a verificar. Incompatível explicitamente bloqueia download; desconhecido permite baixar e validar. Mesmo checker app_id/schema/min/max/features do importador; validação de voz e hashes só no ZIP real. Declaração malformada não derruba catálogo. Bucket privado50MiB/objeto, multipart256MiB ZIP/40MiB partes/1MiB índice,512MiB expandidos/5000entradas intactos.

## Segurança e limites de alegações

Metadados são declarados pelo publicador. SQL verifica forma, não lê ZIP nem calcula hash binário. A tabela auxiliar não tem grants anon/authenticated nem escrita direta; RPCs SECURITY DEFINER search_path vazio e grants authenticated; catálogo valida aprovação leitor. Não há API app/Edge Function/chave service no cliente. Revogação/paths exatos/expiração/finalize idempotente mantidos. Nenhum mapa ou fixture é publicado nesta tarefa.
