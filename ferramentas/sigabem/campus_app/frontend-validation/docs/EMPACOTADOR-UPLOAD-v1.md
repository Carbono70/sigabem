# SigaBem — Protocolo de envio de bundles v1 (empacotador local)

Contrato para publicar um bundle ZIP no repositório **privado** do SigaBem usando somente Auth, REST/RPC e Storage nativos do Lovable Cloud. Não existe API do app nem Edge Function. Nenhuma chave privilegiada é usada no cliente ou no empacotador.

## 1. Quem pode publicar

- Apenas contas na lista de **publicadores** (`distribution_publishers`), separada da lista de **leitores** (`distribution_validators`). Ser leitor não dá direito de escrita.
- A autorização é decidida no servidor a cada chamada: `user_id` cadastrado **ou** e-mail confirmado no Auth (`auth.users.email_confirmed_at`), nunca `user_metadata`. Revogar (`active=false`) bloqueia na hora reservas, uploads e finalizações.
- Inicialmente: só o proprietário (e-mail institucional confirmado). Contas não são criadas nem e-mails enviados pelo sistema; o titular faz o cadastro/confirmação normalmente.
- Os publicadores são confiáveis quanto ao hash e ao manifest que declaram (ver §7).

## 2. Autenticação

Sessão Auth normal (e-mail e senha) em `POST {CLOUD}/auth/v1/token?grant_type=password`. Toda chamada abaixo envia:

```
apikey: <chave publicável do projeto>
Authorization: Bearer <access_token da sessão>
```

O empacotador **não deve** gravar senha ou tokens em arquivos do projeto, logs ou histórico do shell. Use a senha digitada interativamente e mantenha o token só em memória; renove com `grant_type=refresh_token` se necessário.

`{CLOUD}` = URL pública do Cloud configurada no app (`VITE_SUPABASE_URL`). Exemplos abaixo usam valores fictícios.

## 3. Fluxo

```
validar ZIP localmente (importer real) → reserve → upload exato → finalize
                                   └── falha no upload → abandon
```

1. **Validação local obrigatória** com o importador real do SigaBem (`parsePackageFile`: schema 1/2, compatibilidade, áudios com SHA-256). Calcular SHA-256 e tamanho em bytes do arquivo exato.
2. `can_publish_distribution` (opcional, para mensagem clara).
3. `reserve_distribution_upload` com os metadados.
4. `POST` do arquivo para o caminho reservado no Storage.
5. `finalize_distribution_upload`. **Só considere publicado quando esta chamada responder `status: "finalized"`.**
6. Se o upload falhar: tentar `finalize` (pode já ter chegado); se não, `abandon_distribution_upload`.

O app não importa automaticamente o ZIP enviado; o bundle ativo e a sessão do aparelho não mudam.

## 4. RPCs (`POST {CLOUD}/rest/v1/rpc/<nome>`, `Content-Type: application/json`)

Erros vêm como JSON PostgREST `{"code":"PTxxx","message":"<codigo>",...}` com o status HTTP indicado.

### 4.1 `can_publish_distribution`

Request `{}` → `200 true|false`. Sem sessão (anon): `401`.

### 4.2 `reserve_distribution_upload`

Request:
```json
{ "p_release": {
  "package_id": "gragoata-exemplo",
  "package_version": "1.0.1",
  "sha256": "0123…(64 hex minúsculos)",
  "bytes": 12851996,
  "publication_status": "interface_test",
  "map_name": "Nome igual ao do manifest",
  "description": "Opcional, até 1000 caracteres"
} }
```

Regras: somente esses campos (qualquer outro, ex. `role`, → `400 unknown_field`); `package_id` `^[a-z0-9][a-z0-9._-]{0,127}$`; `package_version` `^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$`; `sha256` 64 hex minúsculos; `bytes` inteiro 1…52428800 (50 MiB, igual ao limite real do bucket); `publication_status` ∈ `interface_test|draft|guidance`; `map_name` 1…200.

Resposta `200` (reserva nova ou a mesma reserva viva, idempotente):
```json
{ "upload_id": "uuid", "status": "reserved", "bucket": "map-distributions-private",
  "object_path": "packages/gragoata-exemplo/u-<uuid>.zip",
  "package_id": "…", "package_version": "…", "sha256": "…", "bytes": 12851996,
  "publication_status": "interface_test", "map_name": "…", "description": "…",
  "expires_at": "2026-11-05T03:00:00Z", "max_bytes": 52428800,
  "content_type": "application/zip", "release_sequence": null, "finalized_at": null }
```

Resposta `200` quando a mesma identidade+hash já está publicada (nada a enviar):
```json
{ "status": "already_published", "package_id": "…", "package_version": "…", "release_sequence": 4, "sha256": "…" }
```

Erros: `403 publisher_not_authorized`; `400 invalid_*|unknown_field|bytes_out_of_range`; `409 version_conflict` (mesma versão, hash diferente), `409 hash_already_published` (mesmo arquivo com outra versão), `409 version_already_published` (versão já usada anteriormente), `409 reservation_conflict` (outra reserva viva para a versão, de outra conta ou com metadados diferentes).

Metadados ficam **congelados** na reserva; o cliente não escolhe caminho nem sequência. Reserva expira em **30 minutos**. Nada aparece no catálogo antes da finalização.

### 4.3 Upload ao Storage

```
POST {CLOUD}/storage/v1/object/map-distributions-private/<object_path>
apikey: …
Authorization: Bearer <access_token>
Content-Type: application/zip
x-upsert: false
cache-control: 31536000
<corpo: bytes exatos do ZIP>
```

`200` em sucesso. Permitido apenas para publicador ativo, com reserva própria, viva, no caminho exato. Outro caminho, reserva alheia, expirada ou abandonada → negado (`400/403` com mensagem de RLS). Sobrescrever (`x-upsert: true`), atualizar, apagar ou listar/ler objetos não publicados → negado ao cliente. Objetos acima de 50 MiB são recusados pelo bucket.

### 4.4 `finalize_distribution_upload`

Request `{ "p_upload_id": "uuid" }` → `200` com o mesmo formato da reserva e `"status": "finalized"`, `"release_sequence": N`, `"finalized_at"`. Chamadas repetidas devolvem o mesmo resultado (idempotente). Concorrência serializada por pacote; `release_sequence` é calculada no servidor (atual + 1) e o registro no catálogo é atômico.

Revalida: publicador ativo, dono da reserva, objeto existente no caminho, criado antes da expiração, `metadata.size == bytes` reservados, MIME `application/zip` (ou `application/x-zip-compressed`), versão/hash ainda inéditos.

Erros: `403 publisher_not_authorized`; `404 upload_not_found` (inexistente ou de outra conta); `409 object_missing|object_size_mismatch|object_mime_mismatch|version_conflict`; `410 upload_abandoned|reservation_expired`.

### 4.5 `abandon_distribution_upload`

Request `{ "p_upload_id": "uuid" }` → `200` com `"status": "abandoned"` (idempotente). Só o dono. `409 already_finalized` — versões publicadas nunca são removidas por aqui. O objeto eventualmente enviado permanece privado, não registrado e ilegível para leitores.

## 5. Download pelos leitores

Inalterado: leitores aprovados consultam `distribution_releases` e assinam URL curta só para caminhos registrados. O app **revalida** ZIP, hash, tamanho, identidade e áudios antes de oferecer a troca.

## 6. Exemplo (curl, valores fictícios; não salve tokens em arquivos)

```bash
# TOKEN: access_token de uma sessão Auth normal obtida pelo próprio empacotador
# (ex.: login interativo que monta o corpo com um codificador JSON real, nunca
# por interpolação de strings). Mantenha-o só em memória; não grave em arquivos/logs.
R=$(curl -s "$CLOUD/rest/v1/rpc/reserve_distribution_upload" -H "apikey: $PUB" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d @reserva.json)
curl -s -X POST "$CLOUD/storage/v1/object/map-distributions-private/$(jq -r .object_path <<<"$R")" \
  -H "apikey: $PUB" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/zip' -H 'x-upsert: false' \
  --data-binary @bundle.zip
curl -s "$CLOUD/rest/v1/rpc/finalize_distribution_upload" -H "apikey: $PUB" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d "$(jq -c '{p_upload_id: .upload_id}' <<<"$R")"
```

Se a finalização falhar por rede/5xx (sem resposta 4xx definitiva), o resultado é **incerto**: o commit pode ter ocorrido. Repita o fluxo com o mesmo ZIP e versão; `reserve_distribution_upload` devolve `already_published` com a `release_sequence` como recibo idempotente. Cancelamento só é possível antes de chamar `finalize`; ao cancelar, chame `abandon_distribution_upload` e nunca `finalize`.

## 7. Limites honestos

- O SQL **não** lê nem calcula hash do conteúdo binário: confere somente metadados do objeto (tamanho e MIME) contra a reserva. O SHA-256 e o manifest declarados vêm do publicador autorizado, que deve validá-los com o importador real antes do envio. A integridade efetiva é garantida no download: o app recalcula o hash e valida o ZIP antes de qualquer troca.
- `map_name`/`publication_status` também são declarados pelo publicador; se divergirem do manifest, o app recusa o download.
- Objetos abandonados ficam órfãos no bucket privado (limpeza administrativa futura).

## Extensão opcional0.11.0

Veja [declaração de compatibilidade](EMPACOTADOR-UPLOAD-compatibility-v1.md) para as novas reservas opcionais e catálogo v3; os payloads/RPCs deste contrato permanecem inalterados. Mídia opcional local: [MAP-MEDIA-v1](MAP-MEDIA-v1.md), proposta para confirmação do produtor.
