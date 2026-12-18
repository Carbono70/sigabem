# SigaBem

Aplicativo privado em pt-BR para orientação com trajetos importados localmente. O nome do mapa vem de `map_name`, `title` ou `campus_id`; nenhuma identificação de campus é adicionada a mapas desconhecidos.

Bundles (mapa, roteiros e áudios) importados pelos usuários, preferências e sessões permanecem no navegador. Cloud foi autorizado somente para distribuição privada dos pacotes fornecidos, com login exclusivo do repositório e aprovação administrativa de validadores. Cadastro nunca concede acesso automaticamente. A atualização preserva pacotes, IndexedDB `campus-acessivel`, chaves `ca.*`, identificadores e sessões existentes. Não publicar nesta etapa: teste local primeiro e deploy ao final já autorizado; não liberar buckets públicos. Operação HTTPS nativa: [DISTRIBUICAO.md](DISTRIBUICAO.md).

## Contrato local e instruções

Formato `campus-accessible-navigation`, `schema_version: 1 | 2`, sem migração de identificadores; `package_version: "0.3"` continua aceito. Campos opcionais: `Manifest.map_name/title: string | null`, `Poi.description: string | null`, `Section.text: string`, `Section.audio_id: string`, `Route.farewell_text: string` e `Route.farewell_audio_id: string`. IDs de gravação devem referenciar `audio[]`; tipo inválido ou referência ausente recusa a importação, preservando o pacote ativo. Nenhum arquivo externo é buscado. Campos extras continuam preservados.

### Schema2 e compatibilidade do aplicativo0.6.0

Schema2 exige `compatibility` e `voice_info` válidos. Apps antigos que aceitam apenas schema1 rejeitam schema2 com seu erro controlado, sem ignorar requisitos novos. Schema1 sem contrato continua aceito com as verificações existentes; contratos ou voz explicitados em schema1 também são verificados.

```json
{
  "schema_version": 2,
  "compatibility": {
    "app_id": "sigabem",
    "min_app_version": "0.6.0",
    "required_features": ["map-info-v1", "recorded-audio-v1", "voice-info-v1"]
  },
  "voice_info": {
    "id": "dii",
    "name": "Dii",
    "locale": "pt-BR",
    "engine": "piper-tts-1.3.0",
    "model_revision": "38281189bdbc6a0346041925b56da6d71d6fba3d",
    "model_sha256": "fb15a447ba7482b922e1d2fefea71c1031f760e72be24cce7794e26fe11d086b",
    "config_sha256": "306998295ac96a449d43a19c8aad65b31e040341e15decbdf4aa68d88670ec84",
    "license": "CC-BY-NC-ND-4.0",
    "attribution": "TigreGotico Lda; distribuição OpenVoiceOS",
    "source_url": "https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii",
    "use_restriction": "Uso não comercial; voz utilizada nesta fase de testes."
  }
}
```

Este fragmento complementa o manifest completo existente (formato, identidade, arrays, referências etc. permanecem obrigatórios); não é um manifest importável isolado. Novo bundle previsto: `gragoata-interface-test-ab`, versão `0.6.2237-1`, a ser gerado localmente pelo usuário. Nenhum WAV foi gerado, nenhum ZIP alterado ou enviado nesta implementação. A UI exibe somente voz importada, nunca presume Dii para bundles anteriores.

`APP_VERSION=0.6.0` e recursos conhecidos ficam no módulo puro `src/lib/package/compatibility.ts`. A versão mínima é estritamente `x.y.z`, com componentes inteiros numéricos, sem sufixos nem zeros iniciais; comparação usa inteiros, não ordem lexicográfica (`10 > 2`). Versão do bundle é independente da versão do app. Esquema futuro, app diferente, requisito desconhecido, versão mínima futura ou campos malformados são recusados; extras opcionais não constituem incompatibilidade por si só. Todos os campos de voz são textos não vazios; hashes modelo/configuração têm64hex; source_url deve ser HTTPS sem credenciais/fragmento. Não baixar modelo nem verificar sua licença remotamente; metadados declarados não comprovam identidade sonora ou direitos de uso.

Validação ocorre no parser ZIP/JSON e download do repositório antes de consentir encerramento/ativação; restauração verifica o bundle armazenado antes do consentimento. Reabertura valida schema/contrato/hashes locais antes de expor slots à UI; slot inválido fica guardado, mas não utilizável. Erro acessível oferece atualização/importação/restauração; preferências e sessão persistida não são apagadas. Início/retomada têm guard puro próprio. Escrita/restauração IndexedDB também revalida antes da transação; provider mantém trava de mutação. Não há migração destrutiva nem mudança de nome do banco/chaves.

**TODO BUN-01:** definir política de versões e evolução de recursos antes de releases posteriores. **TODO VOZ-01:** revisar atribuição, condições de distribuição/transformação e licença `CC-BY-NC-ND-4.0` antes de qualquer uso comercial; metadados não representam autorização jurídica. Publicação do app não amplia a licença da voz.

O gerador local fornece nomes canônicos, narração curta e termos “bifurcação em T”, “bifurcação em Y” e “cruzamento”; a aplicação não inventa nem reescreve conteúdo. A preparação pergunta “Como prefere receber as instruções?”: Por trecho / Segmento a segmento. A escolha passa pelo início protegido e fica na sessão; o modo completo continua disponível e preservado ao retomar.

Por trecho prioriza texto e áudio importados da seção; cada recurso ausente usa as instruções como fallback. Segmento a segmento mostra as instruções reais, confirmando apenas aquelas `confirmable:true`, sem fabricar checkpoints. Sem divisão utilizável em seções, usa segmento a segmento. “Me avise quando chegar lá” acompanha a confirmação explícita; “Cheguei. Próximo trecho” confirma o marco e consulta a seção seguinte. Revisão anterior nunca confirma posição e oferece retorno à etapa física atual. “Cheguei ao destino” exige ação manual separada da finalização opcional.

“Finalizar trajeto” exibe a despedida importada ou “Obrigado por caminhar com o SigaBem. Siga Bem.” e toca a gravação importada no clique explícito, se disponível no modo de áudios. Não toca ao recarregar. Repetição continua disponível. É possível sair sem finalizar. Meu leitor de tela nunca toca gravações nem usa TTS. Trocas de conteúdo, modo ou tela interrompem o áudio anterior. Os gates de `interface_test` permanecem independentes da aprovação de orientação.

## Fluxo aprovado

Início → escolha inicial de áudio (somente primeira vez) → mapa → origem/destino → rotas → preparação → início explícito. Caminhos acessíveis é uma opção indisponível, não um fluxo incompleto. Nenhum áudio do aplicativo toca nas telas iniciais, de seleção ou preparação. Visões gerais importadas continuam por texto. Critério inicial: menor comprimento total `distance_m` finito e não negativo entre alternativas do par, sem usar `recommendation_reason` legado ou reprocessar grafo. Texto calculado em escolha/preparação indica medição/estimativa, compara somente distâncias informadas quando há desconhecidas, e sinaliza empate exato (desempate por ID). Sem distâncias válidas não há recomendação. Comprimento não implica tempo, facilidade ou acessibilidade; outras alternativas continuam por resposta explícita. Modelo futuro de custos/penalidades/restrições: TODO ROT-06 em `roadmap.md`, sem pesos implementados.

Importar não inicia trajeto. Importação/restauração valida antes de perguntar pelo encerramento de sessão ativa; cancelar preserva mapa e sessão. Uma trava imediata bloqueia operações concorrentes. Commit ativo/anterior continua atômico; falha de escrita restaura a sessão encerrada. Verificar integridade relê dados locais e não comprova autoria ou segurança. Apenas um mapa ativo e um anterior são guardados.

Preferências em `ca.prefs` ganham `audioChoiceMade` e `detailMode`; preferências antigas de áudio são reconhecidas como escolha já feita. Sessões mantêm IDs, versão, modo, propósito e progresso; modo completo antigo continua utilizável. Restaurar preferências exige confirmação e não apaga mapas/sessão. Contraste inicial considera `prefers-contrast: more` quando não há preferências salvas.

## Design e offline

Design azul aprovado centralizado em `src/styles.css`, fonte Atkinson Hyperlegible Next local (400/600/700/800), Arial fallback e licença em `public/fonts`. Símbolo S exatamente aprovado, sem uso como instrução direcional; SVGs e PNGs em `public`. Fonte base relativa de 125% (20px com padrão 16px), ampliação100/125/150/200%, controles mínimos48px/56px e navegação em fluxo normal.

PWA mantém geração posterior ao shell no diretório cliente efetivo. Novas rotas locais têm fallback offline; geração exige fonte/licença/ícones no pré-cache. Nunca registrar worker na prévia. Validação offline do mapa real continua exclusivamente local; não publicar para validar.

Repositório usa APIs HTTPS nativas Auth/REST/RPC/Storage, sem servidor local ou URLdev. RLS protege metadados e objetos registrados. Os 14 validadores existentes foram preservados; cadastro não importa papéis do Field Notes. Pacote já enviado relido com hash correto; rede nativa/CORS e RLS real testados, sem alegar E2E de usuário aprovado. Futuro: biblioteca multimapas, diferenças Lovable versus GitHub, velocidade das gravações. Velocidade do leitor é controlada no dispositivo.

## Build with Lovable

Open your project in the [Lovable editor](https://lovable.dev) and keep building.

- **Ship faster**: describe what you want to build and Lovable handles the code.
- **Stay in sync**: connect the project to GitHub and every change made in Lovable is committed straight to your repository.
- **Full ownership**: this code is yours. Push to your repository and your changes sync back into Lovable, ready for your next prompt.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```

## Built with

- TanStack Start
- TypeScript
- React
- Tailwind CSS


## Homologação local 0.21.0 — comparação entre acessos

O contrato opcional `producer-access-choices-v1` exige aplicativo >= 0.21.0,
ranking e localidades das mesmas fontes. A escolha de localidades/unidades
precede a comparação entre suas portas. `offer_relevant_alternatives` oferece
as combinações compatíveis; `best_ranked_access` apresenta a primeira, mantendo
trajetos no manifesto e respeitando exigências/prioridades pessoais.
Importação, início e retomada rejeitam contratos incoerentes ou incompletos.
Mapas sem a extensão preservam a escolha manual de portas.
Detalhes: `dados/documentacao/novo-empacotador/ESCOLHA-ACESSOS-APLICATIVO-v1.txt`
na raiz do workspace. Produção online não foi alterada nesta entrega.

### Inspeção do manifesto para a bancada local

`inspectManifest` compartilha as verificações estruturais de `validateManifest`,
mas serve somente para diagnóstico. A aceitação de importação, início e retomada
continua usando `validateManifest`. A inspeção informa os problemas independentes
quando faltam metadados de voz, preservando a rejeição e sem criar descritores.
Compatibilidade malformada ou não suportada impede as verificações dependentes.
A ponte local do empacotador registra os hashes das fontes efetivamente usadas.
