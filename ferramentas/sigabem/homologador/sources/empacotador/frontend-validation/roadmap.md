# Iteração aprovada — novembro de 2026
- [x] Distribuir bundle Dii0.6.2237-1/seq3: schema2/hash/5897069bytes/20WAV/atribuição/PCM e comparação seq2 conferidos; upload privado imutável/readback/RPC LAST e catálogo seq3; allowlist14/bucket privado preservados,89 testes/negativas anônimas; evidência DISTRIBUICAO, sem UI/deploy app.
- [x] Bundles0.6: contrato puro/schema1|2/voz, validação antes consentimento e proteções IDB/restauração/início; termos e detalhes/versão app;228 testes passaram (1 opt-in pulado), compilação automática OK e Chromium confirmou recusa/sessão/recuperação/reflow320px200%; README/VALIDACAO, sem nuvem/ZIP/publicação nesta etapa.
- [x] Atualização privada autorizada 0.5.2237-1/seq2: schema/hash/5234099bytes/20WAV e dados anteriores idênticos conferidos; upload imutável/readback/RPC por último e catálogo confirmado; bucket privado, allowlist14 preservada, negativas anônimas e72 testes; evidência em DISTRIBUICAO.md, sem UI/publicação/RLS/credenciais/contas.
- [x] Próxima versão: serviços só títulos/ícones, menu em uma linha, instruções automáticas seguras, map_info retrocompatível e detalhes calculados; 172 testes, Chromium instrumentado e WAV real sintético, reflow320px200% e foco; sem publicação/writes Cloud. Contrato/limites documentados em VALIDACAO.
- [x] Critério inicial por comprimento: menor distance_m válida, ressalvas de desconhecidos/empate, texto calculado em escolha/preparação; 141 testes passaram, Chromium com mapa real local confirmou critério/estimativa e preparação sem início, compilação automática OK; sem pesos ou mudança de dados.
- [x] Correção pontual da escolha de rotas: apresentação/critério/pergunta antes detalhes, todas alternativas por resposta, preparação sem início; 133 testes passaram e Chromium com ZIP real local, seleção nas duas ordens/retorno/reflow320px200% e foco conferidos; compilação automática OK.
- [x] Distribuição pública substituída por privada sem contornar política; bucket privado e ZIP/catálogos enviados, readback/hash/20WAV confirmados.
- [x] Allowlist admin-only, 14 registros existentes preservados; integração nativa Auth/REST/RPC/Storage e RLS, assinatura300s, scripts/documentação.
- [ ] E2E com login real aprovado: depende de sessão de validador cadastrado/confirmado; lista existente preservada, não pedir e-mails nem criar contas.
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
- [ ] Biblioteca de múltiplos mapas.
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
