# SigaBem — publicação privada multipart v2 (app 0.10.0)

## Compatibilidade e autoridade

Native Auth/REST/RPC/Storage HTTPS, sem API do app, Edge Function ou chave
privilegiada no produtor. Publicador ativo por user_id ou email confirmado,
checado ao vivo. Leitores não recebem escrita; signup não autoriza repositório.
Nenhum perfil ou allowlist existente é alterado por este protocolo.

ZIP <=50 MiB continua no protocolo v1. ZIP >50 MiB até256 MiB usa v2.
O produtor deve rodar **parsePackageFile** no ZIP original, não reempacotar nem
transformar gravações. MP3 exige mp3-audio-v1 + min_app_version >=0.10.0;
ultrapassar limites legados requer large-package-v1 + mínimo0.10.0.
Schemas manifest1/2 não mudam. Transporte: docs/MULTIPART-v1.md.

## Catálogo/identidade global

`distribution_release_history` guarda versões publicadas, append-only; unique
package_id+version, package_id+hash e package_id+sequence. V1 reserva/finalização
e register administrativo usam a mesma sequência global e lock
`pg_advisory_xact_lock(hashtext('sigabem-dist:' || package_id))`.
Uma versão publicada não pode reaparecer com outro hash **nem outro transporte**.

`distribution_releases` permanece último ZIP <=50MiB, com object_path.zip;
clientes0.9.1 continuam lendo essa tabela. Multipart nunca entra nela.
`POST /rest/v1/rpc/distribution_catalog_v2 {}` retorna array do último registro
global por package_id, com discriminante `transport: "zip" | "multipart"`.
Ambos: package_id/version/release_sequence/sha256/bytes/publication_status/
map_name/description/object_path. Multipart inclui index_sha256/index_bytes/
distribution_manifest. URL é construída pelo consumidor a partir do Cloud fixo,
nunca enviada pelo produtor. Acesso exige leitor aprovado vivo.

## Preparação determinística

1. Valide ZIP inteiro e SHA original. Teto256MiB ZIP/512MiB expandidos/5000entries.
2. Divida bytes sem transformar, fatias40MiB (`41943040`) sequenciais.
3. Calcule SHA de cada parte e total. Gere distribution.json UTF-8 <=1MiB,
   até7partes, índice0-based, path part-00000.bin, offsets contíguos, última>0.
4. Calcule **SHA e tamanho do JSON original**; não hash de JSON resserializado.
   `bundle.filename` safe basename.zip; app usa deterministic `bundle.zip`.
5. Preserve os mesmos bytes do índice e partes para retries.

## Reserva v2

POST `/rest/v1/rpc/reserve_distribution_upload_v2`, JSON:

```json
{
 "p_release": {
  "package_id":"identidade-real-do-manifest",
  "package_version":"versao-real-do-manifest",
  "sha256":"HASH_HEX_MINUSCULO_64_DO_ZIP",
  "bytes":52428801,
  "publication_status":"interface_test",
  "map_name":"nome-real-do-manifest",
  "description":"opcional"
 },
 "p_distribution": {"format":"sigabem-multipart","schema_version":1,"package_id":"mesma-identidade","package_version":"mesma-versao","bundle":{"filename":"bundle.zip","bytes":52428801,"sha256":"MESMO_HASH_ZIP"},"part_size":41943040,"parts":[]},
 "p_index_sha256":"HASH_HEX_MINUSCULO_64_DO_JSON_ORIGINAL",
 "p_index_bytes":1234
}
```

Exemplo acima é um **molde**, não payload válido: substitua valores e partes
reais completas conforme MULTIPART-v1. Nunca invente identidade/nome/áudios.
Release usa regras v1 (id até128/version64/nome200/descrição1000,
status interface_test|draft|guidance), bytes agora até268435456.
Servidor valida tipos/limites, esquema/ordem/gaps/nomes/bytes/hashes do índice
e igualdade bundle == release. O hash do JSON é declarado pelo produtor:
SQL **não calcula SHA do binário** armazenado. Download confere tudo.

Resposta reserva própria nova/retry:
```text
upload_id, status:"reserved", bucket:"map-distributions-private",
package_id, package_version, sha256, bytes, index_sha256, index_bytes,
object_path:"packages/<id>/u-<uuid>", expires_at, release_sequence:null,
max_bytes:52428800, distribution_manifest,
objects:[
 {path:"distribution.json",object_path:"packages/<id>/u-<uuid>/distribution.json",
  bytes:<indexbytes>,sha256:<indexhash>,content_type:"application/json",received:false},
 {path:"part-00000.bin",object_path:"packages/<id>/u-<uuid>/part-00000.bin",
  bytes:<partbytes>,sha256:<parthash>,content_type:"application/octet-stream",received:false},...
]
```
Não escolher path/sequence. Reserva vence30min. `received` significa objeto com
tamanho/MIME/criação compatíveis, **não hash binário confirmado pelo SQL**.
Reserva idêntica retorna mesma identidade, inclusive após vencimento para
recuperar resultado; RLS impede novos INSERT após expiry. Incompleta expirada:
abandonar explicitamente antes de reservar novamente. Reserva alheia/diferente
conflita. Publicado idêntico retorna `status:"already_published"` e recibo
package_id/version/hash/release_sequence; nenhum novo envio.

## Envio e status

POST `/storage/v1/object/map-distributions-private/<object_path>` de cada objeto:
`apikey` publicável + `Authorization: Bearer <sessão>` **somente no Cloud fixo**,
`Content-Type` exato da resposta, `x-upsert:false`, corpo original.
Bucket privado, teto50MiB por objeto; partes40MiB, índice1MiB.
Sem UPDATE/DELETE/upsert. Só reserva própria, ativa, path exato e publicador vivo.
Objetos não finalizados são privados; leitor não lê nem assina esses paths.

POST `/rest/v1/rpc/distribution_upload_status_v2` `{ "p_upload_id":"uuid" }`
retorna mesma reserva/objects/received, somente dono publicador ativo.
Retomar pula apenas objetos received; se upload retornar erro/409/incerteza,
consulte status. Se ainda faltar objeto, preserve reserva para retry.
Sem tokens/senhas em disco/logs; renove sessão nativa em memória quando necessário.

## Finalização, cancelamento e incerteza

POST `/rest/v1/rpc/finalize_distribution_upload_v2` `{ "p_upload_id":"uuid" }`.
Só com **todos** os objetos, bytes/MIME exatos, criação <=expiry. Commit de
history/sequence/status é atômico. Resultado `status:"finalized"`, sequence,
finalized_at e objects. Retry retorna mesmo recibo. Mesmo após expiry aceita
objetos que chegaram antes do prazo. Download continua verificando hashes reais.

Erro definitivo4xx: publisher_not_authorized403, upload_not_found404,
object_missing/size_mismatch/mime_mismatch/version_conflict409,
reservation_expired/upload_abandoned410. Falha de rede/5xx na finalização:
**resultado incerto**, não abandonar; repetir finalize/status/reserve idêntica.
Pode ter ocorrido commit; nunca alegar "nada foi publicado" nesse caso.

Cancelar **antes** de iniciar finalize: POST
`/rest/v1/rpc/abandon_distribution_upload_v2` `{ "p_upload_id":"uuid" }`;
somente dono, idempotente, already_finalized409. Nunca finalize após cancelar.
Depois de iniciar finalize, UI não oferece cancelamento. Abandon não apaga
objetos físicos; permanecem órfãos privados e ilegíveis para leitores.

## Download retomável no app

Reconsulta autorização e catálogo antes do índice/retomada, fixa SHA+bytes
originais do índice, compara identidade e metadados declarados. Partes são
sequenciais; assina cada path exato por300s no Cloud fixo. GETsigned nunca leva
JWT/apikey, não segue redirects. Revalida SHA do cache, não uma flag.
Chave local inclui source/userId/package/version/sequence/bundlehash/indexhash.
Sem tokens/signedURLs no cache, transactions IDB encerradas antes de awaits rede/hash.
Cancelamento/rede mantém partes completas para Retomar; Descartar ou logout
limpa partes, nunca mapa ativo offline. Erro de quota bloqueia ativação parcial.
Remontagem/totalSHA/importer/identidade nome+status precedem consentimento e
commit local atômico com guard/epoch/owner/signal. Cache é limpo após commit.

## Estado e evidências desta etapa

Migrações aplicadas: 0006_multipart_canonical_tables,
0007_multipart_rpc_and_global_identity, 0008_legacy_global_sequence_compatibility.
Backfill preservou3 registros v1 e8 identidades históricas; zero reservas v2 reais.
Testes `scripts/test-multipart-rls.sql`: fixture em transação revertida verifica
reserva/retry/dono/caminho/ausência/tamanho/MIME/finalize/seqv1→v2→v1/revogação.
Teste inicial sob ROLE authenticated de reserva também executado e revertido.
Restrição da sessão psql não foi contornada com grants.
Ensaios concorrentes multiconexão, UI com sessão real e playback aprovado não
são substituídos por estas evidências; não houve login real nem publicação.
## Extensão opcional0.11.0

Veja [declaração de compatibilidade](EMPACOTADOR-UPLOAD-compatibility-v1.md) para as novas reservas opcionais e catálogo v3; os payloads/RPCs deste contrato permanecem inalterados. Mídia opcional local: [MAP-MEDIA-v1](MAP-MEDIA-v1.md), proposta para confirmação do produtor.
