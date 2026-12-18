NOVO EMPACOTADOR SIGABEM — DOCUMENTAÇÃO E MANUTENÇÃO

DOCUMENTAÇÃO TÉCNICA CONSOLIDADA — 28/11/2026
Abra dados/documentacao/sistema/06-novo-empacotador.html a partir da raiz instalada.
O índice geral está em dados/documentacao/sistema/index.html e inclui
explicações da implementação e referência integral do código com linhas.
As instruções e entregas históricas abaixo permanecem preservadas.


Entrada funcional atual:
  dados/documentacao/novo-empacotador/GUIA-ATUAL-DO-SISTEMA.txt
Consulta pela bancada:
  http://127.0.0.1:8785/documentacao

As notas de entrega detalham contratos e evidências. O guia atual reúne o estado
funcional e as pendências. ESTADO-E-CONCLUSAO-20261121.txt e TO-DO.txt são históricos
cumulativos e apontam para o guia; não substituem sua leitura.
O catálogo curado fica em documentation.py. Não publica logs de suporte nem
permite navegação arbitrária pelo sistema de arquivos. A consulta é de leitura.

Ao entregar uma versão:
1. Atualizar __version__, o cabeçalho do guia atual e o resumo funcional/pendências.
2. Atualizar o contrato afetado e registrar a entrega no histórico e no To-do.
3. Se houver novo documento público de sistema, incluí-lo no catálogo curado com
   escopo e categoria. Notas históricas precisam ser explicitamente identificadas.
4. Guardar resultados/evidências da validação em output/ e vincular a entrega.
5. Conferir documentação junto aos testes relevantes. O teste do catálogo acusa
   guia com versão desatualizada, documento ausente ou conteúdo inválido.

A biblioteca de mapas/configurações/candidatos é independente da documentação.
Consulta ou download documental não edita fontes, revisões ou preparações.

Publicador separado (não muda a homologação):
  runtime/node/node.exe ferramentas/sigabem/novo_empacotador/publisher/build.mjs
O build usa os módulos de importação/upload existentes e gera um inventário de
fontes. Ao mudar uma dependência, refaça o build; arquivos divergentes não são
servidos. Login e envio são ações explícitas na página /publicar, após aceite.
A referência local da versão de produção inicia por Iniciar-referencia.ps1 na
porta 8787. É estática e sem conexões Cloud; não é o publicador nem a produção.
