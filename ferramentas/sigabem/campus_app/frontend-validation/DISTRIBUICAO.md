# Distribuição privada nativa — SigaBem

## Arquitetura operacional

Distribuição privada via APIs nativas HTTPS de Lovable Cloud: Auth, REST/RPC e Storage. Não depende de servidor TanStack local, URLdev, proxy anônimo, Edge Function ou publicação do app. Os handlers próprios e middleware de bearer desnecessário foram removidos. Bucket continua privado; nenhum arquivo/progresso de usuários é enviado.

Configuração pública copiável: `src/lib/repository-config.ts`, com defaults reais para `VITE_SUPABASE_URL` e `VITE_SUPABASE_PUBLISHABLE_KEY`. `.env` gerado existente fornece os mesmos valores públicos ao cliente de Auth; não foi alterado. Não usar chave de serviço no frontend. `VITE_DISTRIBUTION_API_URL` foi eliminado. O recibo mantém fonte estável `sigabem-private-distribution-v1`, nunca assinatura temporária.

Endpoints relativos à base HTTPS pública configurada (não publicar URLs internas administrativas):
- `GET /rest/v1/distribution_releases?select=package_id,package_version,release_sequence,sha256,bytes,publication_status,map_name,description,object_path`
- `POST /rest/v1/rpc/can_read_distribution` com `{}`
- `POST /storage/v1/object/sign/map-distributions-private/{object_path}` com `{"expiresIn":300}`
- Auth nativo via cliente gerado: signUp/signInWithPassword/signOut.

Catálogo e assinatura enviam apikey pública e JWT somente para a base Cloud fixa, com no-store, credentials:omit e redirect:error. GET do ZIP assinado não envia JWT, apikey ou cookies. A assinatura deve apontar para a mesma origem HTTPS confiável de Storage e prefixo do bucket; assinatura externa/HTTP/fragmento recusada. Assinaturas somente em memória, sem logs/recibos/cache. Native Storage pode devolver `/object/sign/...`; o cliente normaliza para `/storage/v1/object/sign/...`.

## Tabela e autorização

`public.distribution_releases` contém uma publicação corrente por package_id:
- package_id text PK; package_version text; release_sequence bigint positiva;
- sha256 text64; bytes bigint de1 até52428800;
- publication_status text, map_name text, description text default vazio;
- object_path text único registrado; created_at timestamptz.

SELECT authenticated somente quando `can_read_distribution()` verdadeiro. Anon não tem GRANT; authenticated não pode inserir/alterar/excluir metadados. `distribution_validators` é service-only, RLS, sem GRANT de leitura/escrita a clientes. Os **14 registros existentes foram preservados**, sem truncar, expor e-mails ou copiar papéis admin/collector do Field Notes. O acesso é exclusivamente leitor de mapas. Não criamos usuários/convites nem enviamos e-mails. Não é necessário fornecer a lista novamente.

`can_read_distribution()` é security definer com search_path vazio, caller-only e grant EXECUTE authenticated/service. Usa `auth.uid()` e e-mail/confirmado de `auth.users`, nunca claims de e-mail enviados pelo cliente. Aprovação por user_id explícito funciona independentemente de e-mail; aprovação por e-mail exige confirmação real. Matcher interno `distribution_validator_matches(uuid,text,boolean)` não pode ser chamado por authenticated/anon, impedindo forjar o argumento de confirmação. Revogação consulta estado ativo vivo.

Storage SELECT permite SOMENTE bucket `map-distributions-private`, can_read_distribution verdadeiro e nome igual a object_path da tabela visível. Objetos catalog/* continuam proibidos para leitores. Paths não são segredos, mas saber um path não concede acesso. Paths não registrados/outro bucket são negados por RLS. Sem políticas de INSERT/UPDATE/DELETE para clientes. Assinatura nativa obedece SELECT RLS; nova emissão após revogação é negada. Link já emitido pode continuar válido até expirar; duração solicitada pelo app300s, API nativa pode permitir ao validador escolher prazo diferente — RLS não impõe o prazo do corpo nativo. Sem alegar revogação instantânea de links existentes.

## Release corrente — bundle Dii, sequência3 (4 de novembro de 2026)

**Somente distribuição privada do bundle concluída; UI e app não publicados nem alterados nesta etapa.**

- Arquivo autorizado: `SigaBem-Gragoata-Dii-0.6.2237-1.zip`.
- package_id `gragoata-interface-test-ab`, versão **`0.6.2237-1`**, release_sequence **3**, schema_version **2**, status **`interface_test`**, nome geográfico `Gragoatá — UFF`.
- **5897069 bytes**, SHA256 **`130281ea8bea7b0b3f49fe804a9fd08732f06de65b4236a99247cd06b17f015d`**.
- ZIP imutável privado: `packages/gragoata-interface-test-ab/3-0.6.2237-1-130281ea8bea7b0b3f49fe804a9fd08732f06de65b4236a99247cd06b17f015d.zip`.
- Catálogo histórico imutável: `catalog/releases/gragoata-interface-test-ab-3.json`; catálogo operacional `public.distribution_releases` confirmado na versão0.6.2237-1/seq3.
- Descrição registrada exatamente: “Campus do Gragoatá, Niterói — RJ. Bundle de teste A → B com voz Dii (uso não comercial). Requer SigaBem 0.6.0 ou posterior.”

### Validação antes do envio

Hash/tamanho esperados e CRC de todas as **23 entradas** confirmados. Parser atual aceitou schema2, referências, contrato exato `app_id:sigabem`, `min_app_version:0.6.0` e os três recursos `map-info-v1`, `recorded-audio-v1`, `voice-info-v1`. **20 WAV** tiveram cabeçalho/hash conferidos pelo importer e foram lidos integralmente como PCM,22050Hz, sem truncamento. Soma de `duration_seconds` declarada: **146.911s**; soma calculada de frames/taxa: **146.9126530612245s** (**146.913s** arredondada). Diferença de cerca de1.653ms por arredondamento individual das durações declaradas, não alteração do arquivo.

`voice_info` corresponde integralmente ao contrato autorizado: **Dii**, id `dii`, locale `pt-BR`, motor `piper-tts-1.3.0`, modelo revisão `38281189bdbc6a0346041925b56da6d71d6fba3d`, SHA256 modelo `fb15a447ba7482b922e1d2fefea71c1031f760e72be24cce7794e26fe11d086b`, SHA256 configuração `306998295ac96a449d43a19c8aad65b31e040341e15decbdf4aa68d88670ec84`, licença `CC-BY-NC-ND-4.0`, atribuição **“TigreGotico Lda; distribuição OpenVoiceOS”**, fonte `https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii`, restrição **“Uso não comercial; voz utilizada nesta fase de testes.”** `VOZ-LICENCA.txt` presente na raiz, UTF-8 estrito, inclui licença/atribuição/fonte/revisão. Modelo não foi baixado, modificado nem gerado aqui; identidade sonora e direitos são declarações do gerador, não comprovação jurídica pelo hash do ZIP.

ZIP seq2 foi relido do bucket privado e seu hash/tamanho confirmados antes de comparar: POIs, rotas, seções, instruções, segmentos e dados de grafo permanecem idênticos. Alterações de manifest limitadas a `schema_version`, `package_version`, `generated_at`, `audio`, `map_info`, `compatibility`, `voice_info`. Rotas continuam draft/eligible=false, somente uma apta ao teste da interface; sem promoção para orientação.

### Publicação e readback reais

Publicador administrativo existente executado por equivalente temporário em `/tmp` (imports para o código atual e headers compatíveis com chave opaca, sem alterar `scripts/publish-map.ts`). Usou credenciais gerenciadas existentes sem impressão nem alteração. Ordem: validar → confirmar catálogo seq2 → POST privado ZIP **sem upsert** → GET privado/hash/bytes → POST catálogo histórico **sem upsert** → **RPC existente `register_distribution_release` LAST**, transacional → leitura dos metadados. Somente leituras ocorreram após a RPC; nenhuma migração, mudança de RLS ou política.

- Objeto ZIP criado: **2026-11-04T03:51:06.925876Z**.
- Catálogo histórico criado: **2026-11-04T03:51:07.876099Z**.
- Confirmação independente: **2026-11-04T03:51:28.145Z**; catálogo exato, novo GET privado do ZIP com SHA256/tamanho, schema2/Dii/20WAV confirmados.
- Linha operacional conserva seu created_at original `2026-11-04T02:15:26.769092+00:00`, que não representa o horário desta atualização.
- Bucket antes/depois **`public=false`**, limite52428800bytes; **14 validadores/14ativos** antes/depois, sem expor identidades ou alterar registros. Objetos/catálogos seq1 e seq2 preservados.
- Negativas HTTPS reais após registro: GET público ZIP **400**, catálogo anônimo **401**, assinatura anônima **400**. Nenhum ZIP em public/nenhum link público. RLS, allowlist, contas e credenciais intactos.
- **89 testes existentes passaram** (bundle-compatibility, bundle-idb, private-distribution, repository). Validação do ZIP real acima executada separadamente, não como fixture embutida.

Usuário informou que seu ensaio local do bundle Dii real/schema2/áudio/offline passou; isso é evidência relatada pelo usuário, distinta das verificações administrativas desta etapa. **Teste de login real aprovado continua pendente; nenhum login/conta/convite criado ou teste de login alegado.** Publicação final do app já autorizada, mas o usuário acionará deploy depois; nenhuma chamada de publicação ou alteração de hosting foi feita nesta etapa.

## Release anterior preservado — sequência2

Publicação administrativa do pacote concluída, sem publicar o aplicativo ou alterar sua interface (código recebido na revisão `7487def1`).

- Arquivo fornecido: `SigaBem-Gragoata-0.5.2237-1.zip`.
- Bucket **privado** `map-distributions-private`, `public=false`, limite **52428800 bytes** confirmado antes e depois.
- package_id `gragoata-interface-test-ab`, package_version **`0.5.2237-1`**, release_sequence **2**, map_name `Gragoatá — UFF`, publication_status **`interface_test`**.
- Tamanho **5234099 bytes**; SHA256 **`88dd00b737edd0dda6bcd2159924d9ffc3fd75054cc400eba933f564a3d859ef`**.
- ZIP imutável: `packages/gragoata-interface-test-ab/2-0.5.2237-1-88dd00b737edd0dda6bcd2159924d9ffc3fd75054cc400eba933f564a3d859ef.zip`.
- Catálogo histórico imutável: `catalog/releases/gragoata-interface-test-ab-2.json`; catálogo operacional confirmado em `public.distribution_releases`, versão `0.5.2237-1`/sequência2.
- Descrição registrada exatamente: “Campus do Gragoatá, Niterói — RJ. Informações do mapa e roteiro de teste A → B; 3 alternativas, roteiro e áudios disponíveis para A-B-1.”

### Validação e evidência real

Antes do envio: tamanho/hash esperado, CRC de todas as **22 entradas**, parser/schema atual, referências e hashes dos textos/áudios aceitos; **20 WAV** com cabeçalhos RIFF/WAVE e SHA256 conferidos. `MAPA.txt` existe na raiz e decodifica como UTF-8 estrito, sem servir de fonte de decisões.

`map_info` validado contém:
- location: `Campus do Gragoatá, Niterói — RJ, Brasil`;
- institution: `Universidade Federal Fluminense (UFF)`;
- created_at: `2026-11-04T03:23:11.426979+00:00`;
- description: `Pacote de teste da interface entre as entradas dos Blocos A e B. Três alternativas para consulta; a rota A-B-1 contém roteiro e áudios para o teste. Base cartográfica preservada na revisão 2237.`

O ZIP anterior foi relido administrativamente do bucket privado e seu tamanho/hash confirmados. Comparação estrutural dos manifests encontrou mudanças **somente em `package_version`, `generated_at` e `map_info`**; grafos, roteiros e demais campos são idênticos. Todas as entradas anteriores, exceto manifest/documentação humana, são idênticas byte a byte, incluindo os20WAV. Rotas continuam `draft`, `eligible=false`, sem orientação autorizada; somente uma rota permanece apta ao teste da interface. Não houve alteração do pacote local ativo de nenhum usuário.

Execução equivalente confiável de `scripts/publish-map.ts` em `/tmp`, mantendo o script do projeto intacto: imports apontados para o código existente e headers administrativos compatíveis com chaves opacas (sem Bearer de chave `sb_secret_`). Credenciais existentes usadas apenas no processo, sem impressão, cópia para o app ou alteração. Ordem executada: validar → ler catálogo seq1 → POST do ZIP sem upsert → GET privado com tamanho/hash → POST do catálogo histórico sem upsert → **RPC `register_distribution_release` por último** → leitura de confirmação. A RPC existente realizou o registro transacional; nenhuma migração foi criada.

- Criação do objeto ZIP: **2026-11-04T03:35:43.346428Z**.
- Criação do catálogo histórico seq2: **2026-11-04T03:35:44.111679Z**.
- Confirmação final independente: **2026-11-04T03:36:05.681Z**, com novo GET privado, schema,20WAV, tamanho/hash e todos os metadados do catálogo corretos.
- O `created_at` da linha operacional continua `2026-11-04T02:15:26.769092+00:00`: a RPC atualiza a mesma linha e não redefine esse campo; ele **não** é o horário desta atualização.
- HTTPS após registro: GET público do ZIP **400**, catálogo anônimo **401**, assinatura anônima do novo path **400**. Bucket continua privado; não foi emitido link público.
- Allowlist antes/depois: **14 registros,14 ativos**, sem alterações ou exposição de identidades. RLS, credenciais, contas e convites não foram modificados; objetos seq1 e catálogo anterior preservados.
- **72 testes existentes passaram**: package, map-info, repository, private-distribution e regressão opt-in do ZIP anterior relido. O ZIP novo passou também na validação administrativa com valores concretos acima.

**Login real ainda não realizado.** Readback administrativo e negativas anônimas não substituem o ensaio login aprovado → catálogo → download → leitura local → logout → offline. Nenhum login foi feito nesta etapa; sem alteração da UI e sem publicação do app.

## Release anterior preservado — sequência1

Nenhum segundo upload de sequência1:
- Bucket privado `map-distributions-private`, limite50MiB.
- ZIP: `packages/gragoata-interface-test-ab/1-0.4.2237-1-0562e23815fdf6e98fa47856ebff8b5ddf44dee7967e273e738862ae8b74ab3c.zip`
- Artefatos privados anteriores preservados: `catalog/releases/gragoata-interface-test-ab-1.json`, `catalog/v1.json`.
- package_id `gragoata-interface-test-ab`, version `0.4.2237-1`, sequência1, nome `Gragoatá — UFF`, status `interface_test`.
- Bytes **5233133**, SHA256 **0562e23815fdf6e98fa47856ebff8b5ddf44dee7967e273e738862ae8b74ab3c**, **20 WAV** conferidos; readback do ZIP repetido sem upload.
- Metadados inseridos com ON CONFLICT DO NOTHING, sem sobrescrever publicação/allowlist existente.

## Administração

Credenciais gerenciadas somente no ambiente administrativo, nunca copiadas para cliente/chat/querystring. Operador já autorizado pode executar:

```sh
bun scripts/manage-validators.ts list
bun scripts/manage-validators.ts approve email EMAIL_AUTORIZADO
bun scripts/manage-validators.ts revoke email EMAIL_AUTORIZADO
bun scripts/manage-validators.ts approve user_id UUID_AUTORIZADO
bun scripts/publish-map.ts /CAMINHO/ZIP_AUTORIZADO.zip SEQUENCIA descricao
```

Não são contas criadas de exemplo; substituir apenas por identidades autorizadas. Usuário mantém/inserirá a lista diretamente, sem necessidade de nos enviar e-mails. Cadastro no app é ação do usuário, exige confirmação de e-mail e não insere aprovação. Sem perfil/papéis importados.

Script publicação: lê metadados correntes da tabela, valida pacote/áudios, exige sequência crescente e versão/hash diferentes, escreve ZIP imutável sem upsert, relê bytes/hash, cria artefato de catálogo imutável, e **registra metadados DB por último** através da RPC service-only `register_distribution_release(jsonb)`. A RPC usa advisory lock por package_id e transação; verifica objeto existe e rejeita rollback/reutilização, fazendo insert/update atômico. Se falhar, objeto órfão continua privado sem release; não sobrescrever ZIP. Um operador por vez. Catalog/v1.json anterior é histórico, não fonte operacional. Migrações novas são idempotentes; nenhuma reescreve ou trunca allowlist.

## Interface/offline

Login/cadastro acessível na seção Repositório, sem exigir login para ZIP local ou percurso. Consulta autorização via RPC para estado claro semacesso/expirado; RLS protege tabela/Storage independentemente da UI. Download consulta novamente release atual, rejeita metadados mudados e assinatura externa. Sem download automático. Catálogo no-store/timeout10s/throttle, ZIP50MiB enquanto stream/timeout/cancel, hash e tamanho antes do parser, identidade/status/nome preservados, guard/consent/commit ativo-anterior atômico existentes. Logout cancela e limpa metadados privados, conserva mapas/áudios/sessão locais. Pacote baixado permanece offline após logout/expiração. Worker não cacheia endpoints externos nem ZIP/assinaturas; fontes/ícones continuam no precache. Não há browserTTS.

## Evidência de testes

HTTPS nativo real: preflight REST/RPC/Storage/Auth respondeu200/204 e CORS para127.0.0.1:4173,localhost5173/8080 e preview exato. REST anon401, RPC anon401, assinatura arbitrária anon400, publicGET400 e escritaanon400. Hash readback/admin e metadados conferidos.

RLS real via SQL administrativo em BEGIN/ROLLBACK, sem criar auth.users: matcher verificado/unverified, ID explícito, outra identidade, roleauthenticated aprovado/revogado/nãoallowlisted, tentativa de claims de e-mail forjadas, objeto registrado, negação catalog/outro bucket/path e grants. Assertions executadas com sucesso; fixture sintética revertida. Ao testar foi detectado GRANT SELECT indevido na allowlist e removido por migração idempotente, preservando todos os14 registros. `scripts/test-distribution-rls.ts` conserva ensaio equivalente com rollback; a conexão administrativa direta deste sandbox retornou EAUTHQUERY, portanto a execução real foi pela ferramenta de SQL gerenciada, não por essa conexão. Não ocultar essa diferença.

Não afirmar E2Eapproved: nenhum login real/conta tester foi usado. Positivo de RLS com role simulado é teste de autorização DB, não login. Após validador cadastrado e confirmado, testar login real→catálogo→baixar→ler do IndexedDB→logout→offline no cliente estático, sem pedir senha no chat.

## Pacote gragoata-1e0fb879273e4c63 1.0.0 (2026-11-05)

Publicação administrativa privada (script `scripts/publish-map.ts` adaptado em /tmp para chave opaca), ZIP exato sem reempacotar:
- bucket `map-distributions-private` (public=false, limite 52428800), caminho `packages/gragoata-1e0fb879273e4c63/1-1.0.0-67e41593513ff1f86ecb49ff1d37ece22e7b4ea38fd28e68a85b7f50f99f0e58.zip`
- 12851996 bytes, SHA-256 `67e41593513ff1f86ecb49ff1d37ece22e7b4ea38fd28e68a85b7f50f99f0e58` conferidos antes e no readback privado; importador real: schema2, min_app 0.6.0, 18 rotas (todas eligible=false), 18 áudios verificados (voz Ana), interface_test.
- Catálogo: release_sequence 1 do novo package_id, registrado 2026-11-05T02:07:38Z; release `gragoata-interface-test-ab` seq3 intacta.
- Negativas anônimas: public GET 400, authenticated GET 400, REST 401.

## Recepção por publicadores (v1)

Ver `docs/EMPACOTADOR-UPLOAD-v1.md`. Migração `drizzle/migrations/0004_publisher_upload_reservations.sql`: `distribution_publishers` (separada dos leitores), `distribution_uploads`, RPCs `can_publish_distribution`, `reserve/finalize/abandon_distribution_upload` e política Storage INSERT só para reserva própria viva. Publicador inicial: e-mail do proprietário (sem conta criada; ainda não existe conta com esse e-mail, então a autorização vale após cadastro e confirmação). Allowlist de leitores (14) preservada.

Testes de autorização EXECUTADOS em transação revertida (roles anon/authenticated simulados via claims, sem login real): anon negado (RPC e Storage); leitor sem publicar/sem INSERT/sem ler tabelas; publicador revogado e revogado no meio negados; campos inválidos/extra `role`/>50MiB/status inválido 400; reserva idempotente; conflito de hash 409; catálogo vazio antes de finalizar; finalize antes do upload 409; caminho livre e reserva alheia negados; UPDATE 0 linhas, DELETE negado, leitura de não publicado 0; finalize seq1 e idempotente; abandon de finalizado 409; mesma versão já publicada → already_published; conflito de versão 409; abandon idempotente, upload/finalize após abandon negados; reutilização de versão antiga 0.5.2237-1 409.
SIMULADOS (vitest, servidor falso): sucesso só após finalize, abandon em falha, 403/409 sem upload, arquivo inválido barrado pelo importador. NÃO executado: upload HTTPS real pelo Storage com login do proprietário (E2E pendente).

## Pontos dinâmicos (app 0.8.0, 2026-11-06)

- `pois[].id` é qualquer texto não vazio (não só espaços) e único no manifesto; não há mais lista fixa A/B/C nem limite A–H. Exemplos aceitos: `D`, `H`, `Z9`, UUIDs, `biblioteca-central`.
- Continuam obrigatórios: `name`; `routes[].origin`/`destination` existentes em `pois`; `active`/`destination` booleano ou null (ausente/null = desconhecido, nunca false). A interface só combina origem ≠ destino, ambos ativos e destino não marcado `destination:false`, sempre a partir dos pontos do mapa corrente; trocar de mapa descarta seleções que o novo mapa não declara.
- Produtores que usem ids fora de A/B/C devem declarar `compatibility.min_app_version: "0.8.0"` (schema 2). Versões 0.7.x recusam esses ids. Mapas antigos com A/B/C seguem válidos sem mudança.
