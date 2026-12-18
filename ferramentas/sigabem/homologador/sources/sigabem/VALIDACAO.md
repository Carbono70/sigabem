# SigaBem — validação das correções

Nenhuma publicação, Cloud ou dado real. Pacote sintético exclusivamente em `src/test/navigation-fixture.ts`, usado em perfil separado do Chromium. Nenhuma fixture é importada pela aplicação.

## Próxima interface — 3 de novembro de 2026
## Protótipo aprovado — 4 de novembro de 2026

- **80/80 testes passaram**, incluindo 16 regressões de migração/compatibilidade, seleção válida, etapa física separada de consulta, consentimento antes da troca, cancelamento, trava concorrente e recuperação de sessão em falha de commit. `description:null` e pacote versão0.3 preservados. Teste Workbox real sobre saída sintética inclui quatro fontes, licença e ícones; geração de produção exige esses arquivos.
- **Chromium localhost, somente ZIP sintético de QA:** serviço → primeira escolha de áudio → importação → pontos → três rotas com alternativas progressivas → preparação → teste de rascunho com cinco seções. Confirmar avança/foca título; rever não oferece confirmação; reload preserva etapa. Importar com sessão ativa abre alertdialog somente depois da validação; cancelar mantém mapa/sessão, aceitar encerra e ativa; restaurar anterior funciona. Nenhum áudio inicial/seleção/preparação; um player durante percurso. Finalizar inicia/mantém WAV sintético, reload não toca. Modo leitor sem gravações.
- Segundo ensaio: modo detalhado confirma sequência/revisão; restaurar preferências cancela ou confirma por teclado sem apagar mapa/sessão; Iniciar outro exige consentimento. Alertdialog recebe foco inicial no cancelamento e permite Tab/Shift+Tab/Enter/Escape. Link de pular conteúdo acionado por teclado foca main.
- **320px +200% +alto contraste:** Início, Mapas, Preferências, pontos, rotas, preparação e percurso sem overflow (`clientWidth === scrollWidth === 320`); diálogo também sem overflow horizontal, rolagem interna quando necessário. **390px +200%:** Mapas, Preferências e percurso detalhado sem overflow. Capturas inspecionadas. Zero erros de página nos ensaios.
- Fonte local carregada: `Atkinson Hyperlegible Next`, corpo20px, sem CDN; quatro pesos e licença incluídos no projeto. Ícones derivados do SVG exato. Prévia: zero registros de service worker.
- Último sinal da **compilação automática: build OK**. Nenhum build/typecheck manual, conforme regras deste ambiente. Relatório PWA presente no checkout ainda é de compilação anterior; artefatos da nova compilação automática não ficam disponíveis aqui. Portanto **pré-cache completo do novo app e execução offline integral em produção não foram retestados neste sandbox**; não apresentar teste sintético como validação offline real. Arquitetura/resolução de diretórios preservadas; validar localmente com `npm run build` e `npm run preview:static`, sem publicar.
- Leitores reais, telefone/Safari/iOS, instalação e armazenamento sob quotas/evicção não verificados. Nenhum mapa/roteiro/áudio real usado ou enviado; sem serviços, backend ou publicação.

### Histórico anterior

- Contrato opcional retrocompatível: `Poi.description`, `Section.text`, `Section.audio_id`, `Route.farewell_text` e `Route.farewell_audio_id`; texto exige string, novos IDs exigem referência válida em `audio[]`. Sem mudanças em formato, armazenamento ou IDs.
- Escolha inicial Por trecho / Segmento a segmento passa pelo início protegido e fica persistida. Continuar sessão existente preserva inclusive modo completo. Narração importada da seção tem prioridade; fallback às instruções, sem inventar ou reescrever conteúdo. Nomes vêm dos POIs.
- Confirmações explícitas, consulta não altera progresso; chegada manual e `Session.finalized` opcional são independentes. A despedida fica montada para reprodução sob ação; sair sem finalizar é possível. Modo leitor não oferece gravações e não usa TTS.
- **62/62 testes passaram**: 14 casos novos para campos opcionais/tipos/referências, compatibilidade, modos/persistência/gates, checkpoints individuais e por seção, chegada/finalização separadas e despedida.
- **Chromium localhost com ZIP exclusivamente sintético:** preparação → seção narrada → WAV solicitado → parada na confirmação → foco no próximo título → reload preserva modo/progresso → chegada sem finalização → finalização/despedida solicitada → saída → início detalhado/confirmar segmento → modo leitor sem controles de gravação. Zero erros de página. Capturas inspecionadas.
- Percurso em modo leitor, fonte 200%, alto contraste: **320/320 e 390/390** (`clientWidth/scrollWidth`). Sem overflow horizontal; texto grande requer rolagem vertical. Isso não substitui testes de todos os aparelhos ou leitores reais.
- Último resultado da **compilação automática: build OK**. Build manual não executado, conforme regras do ambiente. Offline de produção não foi reexecutado para esta iteração; os resultados independentes anteriores continuam históricos, não uma nova validação. Nenhum mapa/áudio real foi usado ou enviado.

## Validação independente relatada — código 7e597a96

Resultados informados por Ricardo Campanha Carrano em 3 de novembro de 2026, às 05:23 UTC; não executados novamente neste sandbox:

- **Build local Windows/Node24: passou.** Workbox gerou **10 entradas** em `.output/public`, na cópia local sem os binários dos ícones.
- **Chromium de produção em localhost: passaram** a importação local, navegação com a rede offline, deep link nunca visitado e páginas internas.
- **Fechar o navegador e reabrir o mesmo perfil offline: passou.** Os **10 WAV foram preservados e decodificados**.
- Esses resultados validam o cenário local relatado, **não a hospedagem Lovable nem uso/instalação em telefone**. Ausência dos binários dos ícones na cópia não valida os ícones ou a instalação.
- Nenhum conteúdo de pacote ou áudio real foi incluído neste relatório ou na aplicação.

### Ajustes finais e reteste do agente

- `workbox-build` declarado explicitamente em `devDependencies` como `^7.4.1`; `bun.lock` atualizado. Isso elimina a dependência de resolução transitiva usada pelo teste. Instalação isolada com pnpm não foi executada neste sandbox.
- Na visão geral, o par origem → destino usa o rótulo **Trajeto**.
- Após os ajustes, `bunx vitest run`: **39/39 testes passaram**, incluindo as duas gerações Workbox sintéticas. Sem refatoração adicional ou publicação.

## Correção da saída PWA e reflow — 3 de novembro de 2026

- O caminho efetivo vem de `builder.environments['client'].config.build.outDir`, resolvido contra a raiz Vite. Não há seleção por existência de pastas nem `dist/client` fixo. O hook final posterior ao shell ajusta `outDir`, `globDirectory` e `swDest` antes de `generateSW`; o Workbox é emitido ao lado do worker.
- A geração recusa shell ausente/vazio, ausência de JS/CSS, referências locais inexistentes, pré-cache vazio ou qualquer shell/chunk excluído. Também verifica o worker e seu runtime Workbox no diretório público. Arquivos acima do limite de cache não são silenciosamente aceitos quando são chunks necessários.
- **39 testes passaram.** Os dez testes novos incluem geração Workbox real sobre saídas **sintéticas** `dist/client` e `.output/public`: ambos produziram **3 entradas** (shell, JS e CSS) e worker/runtime juntos. Isso testa os diretórios e as recusas, **não equivale a build integral local Windows/Node24 nem offline da aplicação real**.
- Chromium, ZIP sintético com IDs de até 210 caracteres e timestamp com fração longa, fonte raiz **40px**, alto contraste: Mapa **390/390 e 320/320**; Preferências **390/390 e 320/320** (`clientWidth/scrollWidth`). Navegação abaixo do conteúdo, sem sobreposição; link de pular conteúdo operado por Tab/Enter, seleção 200% por teclado; **zero registros de SW na prévia**. Capturas inspecionadas. Textos extremamente longos aumentam bastante a rolagem vertical, mas não são truncados.
- Compilação automática consultada: **build OK**. Nenhum build manual, publicação ou Cloud.
- **Validação estática local preparada:** depois de `npm run build` no seu ambiente, execute `npm run preview:static` e abra `http://localhost:4173`. O servidor lê `.lovable/pwa-output.json` emitido apenas após geração validada e serve o diretório efetivo, com fallback do shell nas rotas locais; não executa Nitro. Não escolha manualmente `dist/client` nem `.output/public`.
- No Chromium local, espere `navigator.serviceWorker.ready`, recarregue até existir controller; importe apenas fixture sintética; desligue a rede e abra uma rota nunca visitada; feche/reabra o mesmo perfil e verifique pacote e WAV. **Continua pendente neste sandbox:** os artefatos da compilação automática não estão disponíveis, portanto não foi possível executar a validação offline integral do app, nem confirmar a cadeia completa Windows/Node24. Os testes de geração sintética não substituem isso.

## Implementado

- **Por trecho:** prioriza `Section.text` e `Section.audio_id` importados, uma narração por seção; fallback independente às instruções quando texto/áudio não estão disponíveis; confirmação somente no último marco `confirmable:true` de cada seção, não na conclusão editorial. Retorno físico usa os marcos desse modo.
- **Detalhado:** mostra uma instrução por vez, com checkpoints físicos sequenciais.
- **Completo:** mostra o roteiro inteiro, sem controles de confirmação/retorno intermediários; chegada manual. Trocar de modo não muda a posição física anteriormente confirmada.
- Modo persistido na sessão. Sessões antigas sem modo usam Detalhado. Sem divisão completa e ordenada em seções, Por trecho fica indisponível e o motivo aparece; nenhum trecho é fabricado.
- Um único reprodutor de áudio importado. Toda mudança de instrução/modo/confirmação/retorno pausa imediatamente, remove a fonte e libera a URL anterior. Falhas tardias de gravações canceladas não aparecem como erros da instrução nova.
- `startability` e início/continuação recusam origem/destino `active:false` e destino `destination:false`; `null` continua desconhecido. O início centralizado protege sessão ativa inclusive de cliques rápidos e outro pacote/versão.
- Shell estático nativo do TanStack (`_shell.html`) configurado para pré-cache. A geração do worker ocorre depois da geração do shell e falha se o shell não existir. Navegações locais usam NetworkFirst com `PrecacheFallbackPlugin` para o shell. OAuth e outros caminhos não entram na regra; os guards da prévia são mantidos.

## Resultados concretos

- Testes Vitest: importação, integridade, compatibilidade, modos/checkpoints, flags de POI, pin de versão, proteção de sessão e cancelamento de áudio.
- Chromium na prévia local: importou ZIP sintético revisão 7 e WAV PCM silencioso de 30 segundos; comprovou reprodução ativa e parada em mudança de instrução, modo, confirmação e retorno. Não é validação de locução ou compreensão auditiva.
- Verificou seção agrupada, instrução individual, roteiro completo sem confirmação intermediária, modo preservado após reload e aviso/bloqueio sem seções.
- URL direta com origem/destino inativo não mostrou início; outra rota não substituiu sessão em andamento.
- Fechou todo Chromium e reabriu o mesmo perfil **online**: pacote, Blob WAV e modo Completo preservados; WAV reproduziu após reabertura.
- Cinco telas (`/`, `/mapa`, `/preferencias`, `/rota/no-sections`, `/percurso`) em 390px e 320px, fonte raiz 40px (200%) e alto contraste: `scrollWidth === clientWidth` em todos os dez casos. Sem rolagem horizontal. Textos longos quebram e ações se empilham; navegação em fluxo normal não cobre controles.
- Teclado: link de pular conteúdo focou o main; radios operáveis com foco + Espaço; percorreu controles com Tab; foco visível na seleção de arquivo e ações. Capturas inspecionadas. Com texto 200%, alguns rótulos se dividem em muitas linhas, mas não são cortados horizontalmente.
- Prévia local: **zero registros de service worker**. Último sinal automático de compilação consultado: `build OK`.

## Histórico da limitação do sandbox e limites atuais

O ambiente não disponibiliza os artefatos de produção do verificador automático. Assim, **não houve teste de produção offline neste sandbox**. A validação independente de produção local descrita acima foi posteriormente relatada pelo usuário e supera a pendência local anterior para o código 7e597a96; não deve ser confundida com uma execução do agente ou com validação da hospedagem Lovable/telefone. Não foi executado build manual pelo agente, nem publicada a aplicação para contornar essa limitação.

Quando a saída de produção estiver disponível, usar `npm run preview:static` (diretório efetivo do relatório) em localhost em aba principal; esperar instalação/controle do worker; importar fixture ZIP; desligar rede; abrir `/rota/never-visited.deep` sem visita anterior e demais rotas; fechar/reabrir o perfil e repetir, verificando texto, sessão e WAV do IndexedDB. Verificar também que `_shell.html` e todos chunks locais estão no pré-cache. A primeira visita da vida sem internet não pode instalar o aplicativo.

Leitores reais (NVDA/TalkBack/VoiceOver), Safari/iOS, instalação no telefone, quotas/evicção de armazenamento e certificação WCAG não foram validados. Alto contraste e teclado no Chromium não equivalem a auditoria completa de acessibilidade.


## Verificação local do fluxo aprovado

Commit `36938bbbdf1b2ef371047e8196ac361f61ad2dc0`: 90 testes passaram e 58 verificações com pacote real passaram em Edge/Chromium. Compilação com 37 arquivos de cache; fonte, ícones, novas páginas e WAV offline verificados. Relatório completo: `../build/prototype-flow/validacao.txt`. Leitores de tela reais e instalação em telefone ainda não ensaiados.

## Revisão visual — 03/11/2026
Commit Lovable e75d2c827ba1e983edb538db8a1ce443ebc03035 copiado localmente. Cabeçalho azul-claro, superfícies lilases e detalhes âmbar/coral. Serviço renomeado para Caminhos para mobilidade reduzida. Alto contraste sóbrio preservado. Build concluído, 90 testes de código, 58 verificações de navegador e 4 verificações visuais passaram. Reflow em 320px/200%, áudio e fontes offline conferidos. Evidências: campus_app/build/visual-refresh e campus_app/build/prototype-flow. Sem publicação e sem envio de mapa ao Lovable.

## Repositório — 03/11/2026
Commit a892ca56616bb5b48fcad00576a78a0741882447 sincronizado. Build passou com 38 entradas offline. 110 testes locais passaram, incluindo ZIP real com 20 áudios, comparação de versões, integridade, timeout e cancelamento. As 58 verificações de regressão no navegador passaram, com importação local, checkpoints e áudio offline. Não foi testado download público real: storage recusado por public_buckets_blocked; URL do catálogo vazia. Nenhum bucket público ou objeto permanente foi criado. Anexo de trabalho enviado ao Lovable com autorização explícita. Detalhes operacionais em DISTRIBUICAO.md. Dependências instaladas; pnpm informou scripts opcionais esbuild não autorizados, sem impedir build nem testes.

## Repositório privado nativo — 03/11/2026
Commit 3ce9c89b7f9b62f2f6e3229eb1de372c7690d6cc sincronizado e compilado; 38 entradas no precache. 127 testes locais passaram com ZIP real, 58 regressões de navegador passaram e 8 verificações específicas passaram (build/private-repository/results.json). Consulta real no navegador local sem sessão: catálogo REST401, autorização RPC401, objeto público400. Formulário acessível e reflow320px/200% conferidos. Bucket confirmado privado,1release e14 leitores ativos. Login real aprovado e download completo por usuário não testados: nenhuma conta criada, senha solicitada ou convite enviado. Artefatos privados e RLS documentados em DISTRIBUICAO.md. .env local contém somente URL e chave publishable públicas, sem service_role.

## Correção da escolha de rotas — 03/11/2026
Commit 43fb1ecc145153dcd120589a58e08bbb81cdd016 sincronizado; compilação OK, 134 testes locais passaram incluindo ZIP real. 66 verificações de navegador passaram. Seleção automática nas duas ordens, retorno preenchido sem loop, nomes canônicos, recomendação/critério importados e pergunta explícita antes de detalhes. Alternativas inicialmente ocultas, foco ao revelar e escolha sempre para preparação sem iniciar sessão. Contagem usa todas as rotas do par, sem corte arbitrário em três. Captura: build/prototype-flow/rotas-decisao.png. Pacote, áudio e autenticação não alterados.

## Comprimento como custo inicial — 03/11/2026
Commit 54a9141eb87108935235ecefa41d0c7293fa1472 sincronizado; build OK e38 entradas PWA. 142 testes locais passaram incluindo pacote real. 66 verificações de navegador passaram. Recomendação calculada por distância válida mínima, sem depender de recommendation_reason legado; empate por ID com explicação, desconhecidos explícitos, ausência total sem recomendação. Mesmo critério na preparação. TODO ROT-06 registrado nos dois roadmaps. Nenhuma alteração do ZIP, áudio ou distribuição.


## Nova versão — 04/11/2026
UI Lovable 7487def1 sincronizada localmente: serviços com 3 ícones táteis/2 de mobilidade, sem subtextos; menu de 3 colunas na mesma linha; map_info retrocompatível; áudio automático exclusivo na navegação, rótulos conforme reprodução efetiva, fallback manual e leitor silencioso. Compilação local passou,38 entradas PWA.
172 testes unitários passaram; a regressão específica do ZIP histórico 0.4 falhou inicialmente porque foi fornecido o novo ZIP0.5, e passou ao repetir somente esse teste com o arquivo0.4 correto (173 testes verificados no total). Sem alterações de teste para ocultar a divergência.
68 verificações do percurso real e10 de metadata/autoplay bloqueado/menu passaram (verification/prototype-vnext.mjs e next-version-details.mjs); WAV real e offline, checkpoints, leitores, recuperação/restauração, despedida, fonte200% em320px e ausência de requests externos em modo local. Capturas inspecionadas em build/prototype-vnext.
Bundle0.5.2237-1 com MAPA.txt UTF8 e map_info;53 segmentos,3POIs,3rotas,5trechos,14instruções,20WAV. Comparação binária confirmou áudio/rede/roteiro preservados; banco do editor não alterado. Ferramentas Python locais atualizadas para incluir MAPA.txt.
Distribuição privada seq2 concluída e confirmada; hash88dd00b737edd0dda6bcd2159924d9ffc3fd75054cc400eba933f564a3d859ef,5234099bytes. Commit515249fe contém apenas documentação, mesmo código UI. Login real aprovado/download ainda não verificado; bucket privado/allowlist14 preservados. Não publicado app.


## Bundles compatíveis e Dii — 04/11/2026
App0.6.0 UI6e5eb34c; documentação distribuição084f1a73. schema1 legado aceito; schema2 exige compatibility e voice_info. Campos opcionais extras não tornam bundle incompatível. Versão app mínima e recursos obrigatórios verificados antes de importação, consentimento, download, restauração, boot e início/retomada.
Bundle0.6.2237-1 schema2 Dii,20WAV locais,146.911s declarados,5897069bytes,hash130281ea8bea7b0b3f49fe804a9fd08732f06de65b4236a99247cd06b17f015d. Rede/POIs/roteiro preservados. Licença/atribuição em voice_info/MAPA.txt/VOZ-LICENCA.txt. Fonte/modelo local congelado verificado via dii-source.json. Não houve chamadas a APIs de voz.
Validação local: build passou com39 entradas offline;227 testes passaram e suíte IndexedDB inicialmente não carregou por dependência nova ausente. pnpm install --ignore-scripts instalou fake-indexeddb6.2.7 e retornou aviso/exit1 pelos scripts esbuild intencionalmente ignorados; não habilitamos scripts. Os2 testes IndexedDB passaram na repetição específica. Total229 testes verificados.
68 verificações reais de percurso/offline e24 de compatibilidade passaram; simulações versão futura, feature desconhecida, app errado, schema futuro, contrato/voz inválidos preservam bundle ativo e sessão, sem pedir consentimento. Reabertura IndexedDB incompatível recuperável, dados mantidos, sem erros de página. Antigo schema1 preservado em verification/legacy-schema-v1.ts: aceita bundle0.5 e recusa0.6(schema2) controladamente.
Cloud release3 confirmado por SELECT, privado/allowlist14 preservados; login real aprovado permanece não testado. Publicação app solicitada explicitamente pelo usuário e executada por deploy_project, deployment5e88db6d-b627-4f05-88b6-af89e041ebc0, URLhttps://sigabem-gragoata.lovable.app.

Publicação verificada:9checks HTTPS real passaram (home/menuBundles/app0.6/importDii/autoplay/checkpoint/offlineretomada/offlineaudio/sem erros). Teste de importação local no navegador publicado; não equivale a login/download privado autenticado. Evidência: build/prototype-v6/published-validation.json e published-home.png.
