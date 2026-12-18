# Localidades e acessos — contrato consumidor v1

Atualização posterior D06: o app local 0.13.0 também aceita [o contrato v2 de escolha de unidades](LOCALITY-NAVIGATION-v2.md). A semântica v1 registrada abaixo foi preservada; seu `parent_id` informativo não cria automaticamente o novo fluxo.

Implementado no espelho local do SigaBem 0.12.0 em 14/11/2026. Não é migração do Editor, confirmação de implementação no Empacotador nem publicação no Lovable. O contrato lógico de cadastro continua mais amplo; este é seu recorte de distribuição para navegação. Exige adaptação explícita pelo produtor e revisão das correspondências legadas.

## Envelope e compatibilidade

Campo aditivo `manifest.locality_navigation`, com `schema_version: 1`. Funciona nos esquemas de mapa 1 e 2 sem mudar IDs de POIs, rotas, instruções ou áudios. Exigir `compatibility.app_id: "sigabem"`, `min_app_version: "0.12.0"` ou posterior e `required_features` contendo `"locality-navigation-v1"`. Consumidores anteriores recusam esse recurso obrigatório em vez de interpretar portas como localidades. Preservar também os outros recursos exigidos pelo pacote.

Sem extensão, o app conserva a lista legada de POIs e as regras anteriores. Com extensão, ela define integralmente as localidades selecionáveis: não misturar POIs não associados como destinos adicionais. Extensão malformada, versão desconhecida ou recurso declarado sem conteúdo bloqueiam importação/ativação; não há fallback silencioso. Mapas antigos não recebem agrupamento automático.

## Coleções

Todos os campos abaixo são obrigatórios, salvo indicação contrária. Estados `unknown` são informação ausente, nunca certificação positiva ou negativa.

`localities[]`:

- `id`, `name`: textos não vazios, ID único estável da localidade.
- `type`: `building | structure | area | unit_establishment`.
- `operational_status`: `active | inactive | unknown`.
- `destination_selection`: `included | excluded | undecided`.
- `building_id` opcional: localidade do tipo `building` explicitamente associada.
- `parent_id` opcional: hierarquia explícita, por exemplo refeitório/RU; não transmite portas, disponibilidade ou seleção. Ciclos entre associações são recusados.

`accesses[]`:

- `poi_id`: ID exato de um POI do manifesto, único nesta coleção. O produtor resolve correspondências explícitas com os IDs de origem, sem renomear identidades ou usar aproximação espacial.
- `availability`: `available | unavailable | unknown`, disponibilidade **física**.
- `navigation_enabled`: booleano, habilitação para orientação independente de abertura física.
- `conditions`: lista de textos com condições conhecidas; vazia é ausência de informação. Não substituir as condições das rotas nem transformar conectividade em acessibilidade.

`services[]`:

- `locality_id`, `poi_id`: referências existentes; par único. Um acesso pode atender várias localidades, cada localidade pode ter vários acessos.
- `priority`: `primary | secondary | unknown`; ordena apresentação, não é pontuação de acessibilidade nem escolhe automaticamente uma porta.
- `mode`: `direct | own_external_access | building_access`.
- `via_building_id`: obrigatório somente para `building_access`. Deve coincidir com `building_id` da unidade; o mesmo acesso precisa atender explicitamente essa edificação por um serviço direto/externo próprio. A associação ao prédio não herda todas as portas.

Cada acesso declarado deve atender ao menos uma localidade. Localidade sem acesso pode ser preservada: a interface informa que não há acesso habilitado. Geometria, nós e evidências continuam no produtor; o app não conecta pontos ao grafo nem cria trechos finais.

## Comportamento

A interface pede localidade e acesso separadamente, tanto na origem quanto no destino. Destinos são localidades `included` e não `inactive`; localidades inativas não aparecem em nenhuma das duas listas. Acessos aparecem com prioridade e ficam indisponíveis para seleção se `navigation_enabled=false`, `availability=unavailable` ou POI legado `active=false`. Para chegada, respeita-se também `destination=false` do POI legado. Esses flags são barreiras conservadoras, não novas afirmações sobre abertura física.

`unknown` permite escolha explícita acompanhada de ressalva. Condições conhecidas são mostradas; condições ausentes não certificam acessibilidade. O acesso principal aparece primeiro, sem garantia de rota existente. A etapa seguinte continua consultando rotas reais para o par exato de POIs, aplicando elegibilidade e aprovação anteriores. Não cria rotas entre localidades, não muda narrativas/áudios aprovados e não infere distâncias.

`originLocality` e `destinationLocality` acompanham os IDs de acesso na consulta das telas de planejamento e são preservados na sessão local presa à identidade/versão do mapa. A associação é conferida no início e na retomada. As telas mostram localidade, acesso e ressalva de chegada pela edificação; a confirmação de chegada é ao acesso, sem comprovar deslocamento interno até uma sala. Links antigos sem esses campos continuam referindo-se ao POI, sem adivinhar uma localidade atendida.

## Aplicação das decisões D01 pelo produtor

- **IACS**: uma localidade com dois serviços; principal `final/GRG-FINAL-POI-GRA-NO-015` (Entrada Principal do IACS), secundário `final/GRG-FINAL-POI-GRA-NO-016` (Entrada da Orla do IACS). Esses são identificadores de origem informados pelo Editor: `poi_id` deve ser o ID efetivo correspondente no manifesto. Não assumir que `id` e `source_id` sejam intercambiáveis. Usar a identidade real/revisada da localidade, sem inventar ID definitivo neste documento. Ambos os acessos preservam seus estados individuais; disponibilidade física deve vir de evidência, ou ser `unknown`.
- **Setor interno**: pode ser destino `included` e ter serviço `building_access` para o acesso específico que efetivamente o atende. Não substituir o setor pela seleção obrigatória do prédio.
- **RU**: pode representar RU e Refeitórios 1/2 com `parent_id`; cada refeitório terá atendimento explícito. A curadoria de quais deles entram na lista continua aberta. O app não fornece lista pronta nem cria correspondências com contornos.
- **Galeria/Centro de Vivências**: localidades `inactive`/`excluded`; não afirmar fechamento de todas as portas.
- **N/O**: acessos dos pilotis com `navigation_enabled=false`; abertura física conforme evidência própria. Usar os pontos revisados Entrada do Bloco N/O. Não fabricar a secundária O sem ponto/posição aprovado.
- Não converter contagem de pisos em metros: 224/226/228 continuam com dimensão pendente.

Nenhum adaptador por nomes/proximidade ou correção por ID fixo foi instalado no consumidor. Sem pacote novo e correspondências revisadas, o mapa legado mantém sua representação anterior. A revisão r2368 do Editor e seu recibo não equivalem a um mapa novo importado no aplicativo.
