# Alternativas, preferências de saída e teste da interface
- [x] Visão geral de alternativas com contagem, sugestão por recommendation_reason e escolha explícita.
- [x] Preferência Áudios do aplicativo / Meu leitor de tela persistida; sem gravação no modo leitor.
- [x] Teste da interface (publication_status + interface_test), modo trecho, checkpoints por trecho e conclusão final.
- [x] overview_audio_id validado e reproduzível sob demanda.
- [x] Testes (47/47) e ensaio no navegador com fixture sintética.

# Marca SigaBem
- [x] Atualizar cabeçalho, títulos/metadados, manifesto e documentos atuais.
- [x] Identificar o Campus do Gragoatá somente em Mapa, preservando dados e identificadores.
- [x] Cinco páginas e manifesto verificados no Chromium; compilação automática build OK. Nome do projeto no Lovable não alterado: ferramentas disponíveis não oferecem renomeação; usar nome do projeto → Rename.

# Próxima interface
- [x] Contrato opcional de seções, despedida e descrição de POIs; referências validadas.
- [x] Escolha inicial persistida, narração por seção e checkpoints explícitos; chegada separada da finalização.
- [x] Nomes importados; 62 testes passaram; fluxo no Chromium com fixture sintética, reflow 320/390 a 200%, sem erros; compilação automática build OK.

# Decisões e TODOs — fluxo inicial SigaBem (2026-11-03)
Registro local das decisões aprovadas; implementação do protótipo autorizada pelo usuário após aprovação do fluxo e da identidade azul real v2. Em 03/11/2026, o usuário autorizou explicitamente enviar o pacote de distribuição ao storage do Lovable e implementar repositório e atualização de mapas. Essa decisão substitui a restrição anterior de não ativar Cloud. A publicação do aplicativo inteiro permanece fora desta autorização; os arquivos importados pelos usuários, preferências e progresso continuam locais.

## Próxima interface: decisões aprovadas
- [x] INI-01 — Saudação “Bem-vindo ao SigaBem! Escolha o serviço”; dois botões grandes: “Orientação por caminho tátil” e “Caminhos para mobilidade reduzida — em breve”. Segundo serviço ainda não implementado.
- [x] INI-02 — Todas as telas amigáveis a leitores de tela desde a abertura, com botões/ícones grandes, rótulos acessíveis, foco e uso por teclado. Ícones não substituem nomes dos controles.
- [x] INI-03 — Após escolher orientação tátil, oferecer “Áudios do SigaBem” / “Meu leitor de tela”, salvar preferência e avisar “Você pode mudar isso depois, em Preferências”. A opção controla apenas os áudios da navegação dos mapas; não a leitura das telas. Ajustar o comportamento atual de gravações de visão geral às novas regras.
- [x] INI-04 — Identificar o mapa por nome e versão. Campus, quando aplicável, integra o nome; não exigir campo separado na apresentação.
- [x] INI-05 — Se houver mapa, oferecer permanecer nele ou carregar outro ZIP. Se não houver, oferecer importação de ZIP. Explicar como obter o arquivo enquanto não houver catálogo integrado.
- [x] INI-06 — Ao precisar encerrar uma sessão para trocar/ativar mapa, perguntar “Deseja encerrar o trajeto?”, com ações explícitas “Encerrar e continuar” / “Continuar no trajeto”. Não exigir que o usuário se lembre de encerrar previamente; cancelar preserva sessão/mapa. Preparar e validar o pacote antes da confirmação final quando possível; nunca trocar mapa durante sessão ativa.
- [x] INI-07 — Integrar ao fluxo as verificações existentes de integridade/compatibilidade, ativação atômica e preservação do mapa anterior. Falhas de rede/atualização não bloqueiam o mapa instalado. Oferecer retomada de trajeto quando houver sessão válida.
- [x] INI-08 — Escolha de áudio somente na primeira utilização; nas seguintes usar preferência salva. Confirmar mapa por nome/versão a cada início de escolha de percurso. Sessão existente oferece “Retomar trajeto” / “Iniciar outro”, solicitando encerramento somente quando necessário.
- [x] INI-09 — Após importação validada, apresentar nome/versão e “Usar este mapa”; nunca iniciar percurso automaticamente. Navegação consistente: Início, Mapas, Preferências e Voltar nas etapas.
- [x] PREF-01 — Preferências: saída de áudio da navegação, detalhamento padrão por trecho/segmento, tamanho do texto e contraste, respeitando inicialmente o dispositivo. Permitir mudar detalhamento durante percurso. Restaurar preferências com confirmação sem apagar mapas.
- [ ] PREF-02 — TODO futuro: velocidade das gravações. Velocidade do leitor de tela permanece controlada pelo dispositivo.
- [x] MAP-06 — Primeira versão: um mapa ativo e uma versão anterior para recuperação. Tela Mapas: nome/versão, importar ZIP, verificar integridade e restaurar anterior quando disponível. Não afirmar atualização sem consulta efetiva ao repositório.
- [ ] MAP-07 — TODO futuro explicitamente solicitado: manter vários mapas no dispositivo, com biblioteca local, escolha de mapa ativo e gestão de versões/espaço. Diferente de guardar apenas a versão anterior do mapa ativo.

## Navegação — aprovada para implementação no protótipo
- [x] ROT-01 — Decisão do usuário: após selecionar origem e destino válidos/distintos, abrir tela própria de escolha de rotas; não iniciar caminhada. Usar os nomes canônicos dos pontos no mapa.
- [x] ROT-02 — Se houver alternativas, informar que há mais de uma rota entre os pontos, apresentar recomendação identificável com descrição geral e critério explícito, e perguntar se deseja conhecer as outras opções. Oferecer aceitar recomendação ou conhecer alternativas; escolha leva à preparação/início, não inicia automaticamente o percurso.
- [x] ROT-03 — Critérios só podem usar dados disponíveis: menor distância estimada, tempo quando houver estimativa fundamentada e acessibilidade quando documentada. Não apresentar distância como tempo medido nem afirmar maior acessibilidade sem evidência. Sem critério suficiente, informar ausência de recomendação.
- [x] ROT-04 — Casos necessários para a tela: uma única rota (informar sem sugerir comparação), nenhuma rota (permitir trocar pontos), origem igual ao destino (solicitar correção). Rotas em preparação permanecem identificadas; disponibilidade de consulta não equivale a disponibilidade de orientação.
- [x] ROT-05 — Proposta de interação a detalhar: apresentação progressiva das alternativas, com nome/descrição/distância e condições relevantes; botão “Escolher esta rota”. Anunciar mudança de tela e posicionar foco no título, respeitando leitor de tela e preferência de áudio restrita à navegação.
- [x] NAV-01 — Proposta do usuário: uma tela por trecho, com avanço ao próximo e retorno ao anterior. Definir semântica dos botões: consulta de instruções versus confirmação de chegada física; preservar checkpoints sem confundir leitura com deslocamento. Compatibilizar com modo segmento a segmento.

## Versões futuras: distribuição e atualização
- [ ] MAP-01 — Repositório online de mapas e últimas versões. Lovable Cloud Storage é candidato inicial; GitHub é alternativa. Provedor ainda não escolhido/ativado.
- [ ] MAP-02 — Catálogo com identificador estável, nome, versão, URL do ZIP, tamanho, hash de integridade, compatibilidade e data de publicação. Desacoplar formato do catálogo do provedor de hospedagem.
- [ ] MAP-03 — Ao optar por manter o mapa, consultar atualização apenas com conexão e endpoint configurado; tratar erro/timeout sem bloquear. Não anunciar “atualizado” quando não foi possível verificar.
- [ ] MAP-04 — Mostrar nova versão disponível e permitir atualizar ou manter. Baixar, validar e só então ativar; confirmação de encerramento se houver sessão. Não depender de internet para navegação com mapa instalado.
- [ ] MAP-05 — Definir publicação administrativa, acesso aos arquivos, custos/limites de armazenamento e tráfego, compatibilidade entre versões e política de reversão. Nada de geração por IA durante consulta/download.

Manter IDs e caixas de seleção neste backlog ao acrescentar novos TODOs. A implementação atual permanece local/offline até a etapa de distribuição ser efetivamente implementada.



Implementação do protótipo validada: commit 36938bbbdf1b2ef371047e8196ac361f61ad2dc0; 90 testes e 58 verificações de navegador. Relatório: build/prototype-flow/validacao.txt. Itens marcados concluídos se referem ao protótipo local; publicação e serviços online continuam fora desta etapa.

## Distribuição autorizada — 03/11/2026
MAP-01 a MAP-05 passaram ao escopo atual. Código do catálogo, comparação de versões, download sob solicitação e validação implementado no Lovable (a892ca5), sincronizado localmente. Serviço Cloud habilitado. Criação do bucket público recusada pela política do workspace: public_buckets_blocked. Pacote enviado apenas como anexo de trabalho, sem objeto público permanente; URL do catálogo não configurada. Publicação administrativa e verificação remota pendentes de liberação por administrador. Manter vários mapas (MAP-07) continua TODO.

## Distribuição privada e leitores autorizados — 04/11/2026
Usuário escolheu armazenamento privado e autorizou reaproveitar e-mails de bolsistas e administradores do Gragoatá Field Notes. Consulta somente leitura no projeto d2dab816-3272-496c-9138-bfb9202524fe, tabelas lv_profile/lv_user_role, apenas papéis ativos (revoked_at nulo): 1 admin e 13 collector. Total de 14 e-mails distintos incluídos como leitores ativos em distribution_validators do SigaBem. Não foram copiados senhas, user IDs, permissões administrativas ou dados de coleta; não foram criados usuários nem enviados convites. Aprovação por e-mail exige confirmação da conta no SigaBem. Importação pontual, sem sincronização automática. Bucket map-distributions-private confirmado public=false, com ZIP e catálogo privados. Nenhuma liberação de bucket público solicitada.

Distribuição privada implementada e sincronizada (3ce9c89): API nativa Auth/REST/RPC/Storage acessível sem publicar app ou servidor local. MAP-01/MAP-02 implementados para repositório privado; MAP-03/MAP-04 implementados com validação/testes, aguardando primeiro ensaio com login real autorizado. MAP-05 documentado; confirmar uso/custos operacionais no rollout. MAP-07 (biblioteca de vários mapas) permanece TODO. 127 testes,58 regressões de navegador e8 verificações privadas passaram. Os14 leitores foram confirmados ativos; bucket público=false.

ROT-02 corrigido na apresentação (43fb1ec): resumo do par → contagem → recomendação e critério → visão geral → pergunta explícita → seguir recomendação ou revelar alternativas. Detalhes após decisão. Fluxo validado no navegador com o ZIP real e nos testes de comportamento.

## Critério inicial e modelo futuro de custos — 03/11/2026
Decisão do usuário: recomendar inicialmente pelo comprimento total do trajeto, usando as distâncias informadas no mapa. Distância estimada permanece identificada como estimativa; comprimento não comprova menor tempo nem melhor acessibilidade. Havendo distâncias ausentes, limitar a comparação às conhecidas e informar essa limitação; sem distâncias, não inventar recomendação.
- [ ] ROT-06 — Definir o modelo de custos para escolha do caminho de menor custo: atributos, unidades e pesos (distância, tempo, rampas/inclinação, travessias e condições de acessibilidade); distinguir restrições obrigatórias de penalidades; tratar dados desconhecidos, empates e validação com equipe/usuários. Até essa definição, custo inicial = comprimento total de cada alternativa. Não há novos pesos nem reprocessamento do grafo no aplicativo nesta etapa.


## Melhorias implementadas — 04/11/2026
- [x] MAP-08 — map_info e MAPA.txt, nome/local/versão/data/contagens reais; pacote0.5.2237-1 distribuído no repositório privado,seq2.
- [x] NAV-01 — reprodução automática por trecho/segmento na opção áudio do aplicativo; leitor silencioso; ouvir/repetir conforme início real, fallback ao bloqueio do navegador.
- [x] INI-10 — três ícones de caminho tátil, dois de mobilidade reduzida, sem subtextos; menu inferior em uma linha com alvos de toque preservados.
Verificação:173 testes unitários considerados com fixture correta,68 verificações de fluxo e10 específicas. MAP-07 manter vários mapas e ROT-06 custos continuam TODO.


## Bundles, compatibilidade e voz — 04/11/2026
- [x] BUN-01 — Terminologia Bundles para mapa+roteiro+áudio+informações; requisitos de app/schema/capacidades e recusa acessível antes da ativação, sem perder dados.
- [x] BUN-02 — Identificação Dii, motor/idioma/modelo/fonte/licença/atribuição;20WAV gerados localmente no bundle0.6.2237-1,releaseprivado3.
- [ ] BUN-03 — Formalizar política futura de suporte/migração/descontinuação dos contratos e versões do aplicativo.
- [ ] VOZ-01 — Rever licenciamento/voz antes de eventual uso comercial; Dii adotada somente nesta fase de testes não comerciais.
- [x] PUB-01 — Publicação inicial do app autorizada pelo usuário: https://sigabem-gragoata.lovable.app. Bundles permanecem privados.
MAP-07 múltiplos bundles e ROT-06 custos continuam pendentes.
