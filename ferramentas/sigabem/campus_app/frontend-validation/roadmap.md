# Iteração aprovada — novembro de 2026

## Entrega local 0.16.0 — fluxo tátil consolidado, 14/11/2026

- [x] Mapa → apoio tátil → preferência de áudio/texto → mesma lista de origem/destino → unidade e acesso → alternativas visíveis/confirmar trajeto único → descrição/preparação → Iniciar → confirmações manuais dos trechos → chegada e Siga Bem. Sem publicar. Ver docs/FLUXO-TATIL-016.md.
- [x] Pacote real de ensaio r2422 importado e conferido no consumidor e em Edge estático isolado/offline; RU/unidades, IACS/acessos, exclusões e consulta sem caminhada. Evidências em qa/real-package-validation-016.json e qa/real-browser-flow-016.json. Não confundir com validação de caminhada ou aprovação de novos textos.
- [ ] Evolução futura: informar origem de forma mais abrangente, localização atual/manual e assistência por sensores; revisar eventual separação/curadoria por papel. Não implementar agora listas distintas ou exceções para entradas do Campus.
- [ ] Conteúdo real: revisar 137 rascunhos, preparação/apresentações e trajetos atuais para RU e demais pares; reconciliar segmentos alterados antes de reutilizar trajetos antigos. Colmeia/Maia permanecem com curadoria por decidir, apesar dos atendimentos compartilhados cadastrados. Não fabricar aprovação, conexão ou áudio.
- [ ] Validar leitores de tela e dispositivos reais, orientação física dos acessos e caminhada supervisionada. Preferência de leitor em Edge não substitui ensaio com leitor real.

## Histórico anterior (não descreve novas execuções)
- [x] Fechamento UI0.11: identidade em grid por largura disponível, título em linha inteira em320px200%/ícone60px; aria-current único controlado pelo mounted gate sem activeProps do shell;396 testes passaram (1 opt-in pulado), build/typecheck OK; Chromium importou fixtures locais, confirmou fallback/reset/mídia, títulos256px/font40–48px sem overflow, reload /mapa e três /mapas/*, navegação Preferências e Back fallback/history sem pageerror. Plano decoder/media/store/migração já implementado e regressões reexecutadas; sem publicar/alterar contratos/backend/mapas reais.
- [x] Revisão pontual0.11: fallback decoder/reset, Mapas ativo em /mapas/* sem regressão de hidratação, mídia separada lazy por item visível, migração v1/v2→v3/atomicidade/créditos e bytes locais;391 testes passaram (1 opt-in pulado),12 regressões finais passaram, build/typecheck automático OK, Chromium com fixtures locais confirmou PNG rejeitado pelo decoder/ícone padrão, mídia própria/reload/320px200% sem overflow/pageerror. Sem publicar, contas/mapas reais ou contratos alterados; produção estática/Windows seguem pendentes abaixo.
- [x] 0.11.0: menu superior e início sem frase; biblioteca IDB aditiva e seleção/importação/repositório separados; Nome só anotado autorizado; mídia local opcional verificada; catálogo v3/declarações privadas e reservas wrappers preservam0.10; migrações0009/0010 aplicadas, SQL rollback retry/freeze/strictv1/seqv1→v2/revogação/grants, zero fixtures. 380 testes passaram (1 opt-in pulado); QA Chromium320px/200% dois mapas importados/troca/reload/offline sem pageerror; build/typecheck automático conferido após correções.
- [ ] QA0.11 complementar: produção estática/offline após reload sem rede bloqueada por ausência shell/chunks e UI publisher autenticada não ensaiada. Ricardo confirmou QAWindows multi-map/offline switch/repo order/compat/name e mídia UFF512/1600 decodificando/reabrindo; Chromium local usa apenas fixtures sintéticas. Contrato mídia proposto requer confirmação do produtor no outro chat.
- [x] Desempenho ZIP: orçamento12ms compartilhado para entrada/CRC/cópia, stored em chunks, sem timer por arquivo/chunk; áudio/reabertura também por orçamento, hashes Web Crypto preservados;364 testes passaram (1 opt-in pulado), muitas entradas sem timeout especial, build automático OK;benchmark sintético120MiB/1666arquivos828ms/69heartbeats no sandbox (não valida Windows), sem mudar limites/contrato/versão ou publicar.
- [x] Consumidor 0.10.0 etapa1: MP3 estrutural/MIME/hash/reabertura, capabilities e limites ZIP declarados/reais, inflate incremental com progress, multipart puro/hash original/identidade e docs/MULTIPART-v1.md;347 testes passaram (1 opt-in pulado), sem login/publicação/empacotador. Playback aprovado/campo não ensaiados; artefatos de produção indisponíveis no sandbox.
- [x] Multipart etapa2: catálogo global/v1 preservado, RPCs/reservas/RLS privadas, migrações0006/0007/0008 aplicadas; cache IDB por conta, retomada/descarte, sequência/download/guard e publicador split v2; docs EMPACOTADOR-UPLOAD-v2 e SQL rollback executado (dono/path/missing/size/MIME/retry/v1afterv2/v2afterv1/revogação), readback3legacy/8history/zerofixtures;356 testes passaram (1 opt-in pulado), build/typecheck automático OK; sem publicar/login/mapas reais/empacotador.
- [ ] QA complementar multipart: concorrência SQL multiconexão, RLS INSERT/SELECT sob todos os roles e UI integrada com sessão simulada/navegador; não substituídos pelos testes de funções SQL e módulos; produção estática indisponível neste sandbox.
- [x] Revisão 0.9.1: proporção física e vistas estáveis/pan, identificação/roteiro, categorias em lista, localização rotulada e Nome por conta;126 testes passaram, build automático OK;390px com componentes reais/fixture apenas no navegador confirmou CTM x=y, C4 preservada e disclosure;deep link/reload local sem conta sem pageerror. Dados/contrato/mapas intactos, sem publicação/acesso remoto. Ensaio autenticado e produção estática não substituídos pelo ensaio isolado; artefatos indisponíveis conforme pendência abaixo.
- [x] Cabeçalho anotador só após mount: primeira hidratação igual ao shell normal, sem suprimir erro;32 testes passaram (hidratação SSR→deep link/SPA, dirty, ownership/export/PWA), build automático OK; navegador com conta/mapa reais confirmou deep link/reload/Início/reabertura e cancelar saída dirty sem pageerror. Versão0.9.0, sem publicação.
- [ ] Ensaio no serve de produção estática desta correção: bloqueado porque dist/client/_shell.html e chunks da compilação automática não estão disponíveis neste sandbox; teste de hidratação e navegador8080 não substituem esse ensaio.
- [x] Melhorias anotador: editor compacto exclusivo, categorias/pontos legados preservados, vista/grade e prédios reais, salvar/enviar local com nome seguro; contrato atualizado;310 testes passaram (1 opt-in ignorado), compilação automática OK; conta real autorizada + mapa A-H1.0.4, captura/salvar/ZIP/readback/posição/C4/tap-drag e320px200% sem overflow verificados. Sem publicação; folha nativa de compartilhamento indisponível no Chromium de teste (download validado).
- [x] Distribuir bundle Dii0.6.2237-1/seq3: schema2/hash/5897069bytes/20WAV/atribuição/PCM e comparação seq2 conferidos; upload privado imutável/readback/RPC LAST e catálogo seq3; allowlist14/bucket privado preservados,89 testes/negativas anônimas; evidência DISTRIBUICAO, sem UI/deploy app.
- [x] Bundles0.6: contrato puro/schema1|2/voz, validação antes consentimento e proteções IDB/restauração/início; termos e detalhes/versão app;228 testes passaram (1 opt-in pulado), compilação automática OK e Chromium confirmou recusa/sessão/recuperação/reflow320px200%; README/VALIDACAO, sem nuvem/ZIP/publicação nesta etapa.
- [x] Atualização privada autorizada 0.5.2237-1/seq2: schema/hash/5234099bytes/20WAV e dados anteriores idênticos conferidos; upload imutável/readback/RPC por último e catálogo confirmado; bucket privado, allowlist14 preservada, negativas anônimas e72 testes; evidência em DISTRIBUICAO.md, sem UI/publicação/RLS/credenciais/contas.
- [x] Próxima versão: serviços só títulos/ícones, menu em uma linha, instruções automáticas seguras, map_info retrocompatível e detalhes calculados; 172 testes, Chromium instrumentado e WAV real sintético, reflow320px200% e foco; sem publicação/writes Cloud. Contrato/limites documentados em VALIDACAO.
- [x] Critério inicial por comprimento: menor distance_m válida, ressalvas de desconhecidos/empate, texto calculado em escolha/preparação; 141 testes passaram, Chromium com mapa real local confirmou critério/estimativa e preparação sem início, compilação automática OK; sem pesos ou mudança de dados.
- [x] Correção pontual da escolha de rotas: apresentação/critério/pergunta antes detalhes, todas alternativas por resposta, preparação sem início; 133 testes passaram e Chromium com ZIP real local, seleção nas duas ordens/retorno/reflow320px200% e foco conferidos; compilação automática OK.
- [x] Distribuição pública substituída por privada sem contornar política; bucket privado e ZIP/catálogos enviados, readback/hash/20WAV confirmados.
- [x] Allowlist admin-only, 14 registros existentes preservados; integração nativa Auth/REST/RPC/Storage e RLS, assinatura300s, scripts/documentação.
- [x] E2E com conta real do solicitante: catálogo privado, download validado do mapa A-H1.0.4 e autorização do anotador conferidos; sem criar contas nem alterar lista.
- [x] HTTPS nativo operacional sem servidor local: CORS real REST/RPC/Storage/Auth em127.0.0.1:4173 e preview; negativas anônimas e readback/hash conferidos.
- [x] RLS real com fixtures revertidas: verified/unverified, explicitID, revoked, path/bucket/anon/unlisted e grants; allowlist service-only.
- [x] Correção visual acolhedora em todas as telas; 44 testes preservados, fluxo ZIP sintético local, 320px/200% sem overflow, foco amarelo e rótulos desabilitados sem opacidade no alto contraste; sem alterações de comportamento.
- [x] Design azul, símbolo exato, fontes locais/licença e ícones; geração PWA exige esses arquivos no pré-cache.
- [x] Início → preferência inicial → mapa → pontos → rotas → preparação.
- [x] Substituição/restauração validada com confirmação de encerramento e proteção contra corridas.
- [x] Navegação compacta, revisão separada de progresso, chegada/despedida explícitas.
- [x] Migração de preferências/sessões e restauração confirmada sem apagar mapas.
- [x] 80 testes unitários; Chromium 320px/200%, 390px, teclado, diálogos e fluxo ZIP sintético; compilação automática OK.
- Validação offline integral do novo app em produção: depende do build/ensaio local separado; artefatos automáticos indisponíveis neste sandbox.

## Futuro (não implementado)
- [ ] BUN-01 — Definir política de versões do aplicativo/bundles e evolução de recursos obrigatórios antes de próximas releases.
- [ ] VOZ-01 — Revisar atribuição, distribuição/transformação e restrição CC-BY-NC-ND-4.0 antes de qualquer uso comercial.
- [ ] ROT-06 — Definir modelo de custos do caminho de menor custo com equipe/usuários: atributos, unidades e pesos (distância, tempo, rampas/inclinação, travessias, condições/acessibilidade); restrições obrigatórias separadas de penalidades; tratamento de dados desconhecidos; critérios de desempate e validação. Não implementar pesos agora: custo inicial é comprimento total de cada alternativa, sem reprocessar grafo.
- [x] Biblioteca de múltiplos mapas (0.11.0).
- [ ] Diferenças Lovable/GitHub (catálogo/download privados implementados, HTTPS nativo operacional).
- [ ] Velocidade de gravação; velocidade do leitor controlada pelo dispositivo.

# Histórico: alternativas, preferências de saída e teste da interface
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

# Identidade v1.1, pacote de campo e recepção de bundles (0.7.0)
- [x] Identidade visual v1.1 (marca inversa, paleta, TTF locais, ícones any/maskable, cartão sobreposto em pontos, alto contraste).
- [x] Pacote gragoata-1e0fb879273e4c63 1.0.0 no armazenamento privado e catálogo.
- [x] Publicadores separados, reservas/finalize/abandon, /repositorio/publicar, contrato do empacotador.
- [ ] E2E real do proprietário (aguarda cadastro/confirmação do e-mail autorizado).

# Modo anotado — etapa 2 (esquema/grade + exportação ZIP)
- [x] Extensão opcional manifest.review_resources + index/schemes validados (hash, grade, bounds, paths seguros); bytes originais no StoredPackage; revalidação na restauração; mapas antigos intactos.
- [x] Snapshot de anotação com esquema imutável + contexto da versão original; session_id só em novos registros.
- [x] Editor: SVG próprio do esquema, trecho destacado, célula C4 como área, pointer/keyboard approximate_point, zoom sem mudar célula, restaurar marcação.
- [x] Exportação sigabem-field-review v1: seleção própria, mesmo mapa/versão, Preparar→Baixar/Compartilhar, review.json/relatorio.txt/integridade.json/fotos, limites, sem credenciais.
- [x] docs/REVIEW-CONTRACT-v1.md + ajuda (WhatsApp manual) + testes + AGENTS.

# Correções da revisão — etapa 2
- [x] Validar/renderizar ramos, nós e direção reais.
- [x] Exportar paths seguros por hash/UUID, contexto por allowlist e fontes imutáveis.
- [x] Verificar assinaturas de fotos e incluir esquema contextual sem marcação.
- [x] Regressões e contrato atualizado, sem publicação.
