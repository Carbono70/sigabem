# Papéis independentes de origem e destino — contrato consumidor v3

**Atualização posterior:** a decisão humana de lista compartilhada e a entrega local 0.16.0 em [FLUXO-TATIL-016.md](FLUXO-TATIL-016.md) superam o comportamento de listas independentes descrito neste registro histórico. A estrutura v3 permanece reconhecida, mas não cria exceções de origem na versão atual. Evolução por papel/sensores fica no TO-DO.

Entrega local do SigaBem 0.14.0 em 14/11/2026, conciliada com D01–D12. A política humana de origem **continua aberta**. Este contrato só permite representá-la separadamente quando for definida; não declara Campus, Moradia ou qualquer outro lugar como origem selecionável.

## Versionamento e adaptação

O esquema geral do mapa continua 1/2. A extensão `manifest.locality_navigation` aceita agora `schema_version: 3`, com as coleções de v2, incluindo `unit_groups`. Requer, além dos recursos já necessários ao mapa:

```json
{
  "app_id": "sigabem",
  "min_app_version": "0.14.0",
  "required_features": [
    "locality-navigation-v1",
    "locality-units-v1",
    "locality-roles-v1"
  ]
}
```

Declarações incoerentes, papel inválido e campo de papel novo em uma extensão antiga são recusados. Não colocar `origin_selection` em v1/v2 como se versões anteriores o reconhecessem. Mapas já distribuídos não são reescritos, reversionados ou reexportados pelo consumidor.

Suporte anterior permanece: sem extensão, os POIs seguem a semântica legada (o flag `destination=false` restringe chegada, não partida); v1 conserva sua semântica de origem; v2 conserva o comportamento histórico da entrega 0.13.0, que usava curadoria de destino nas opções de origem/unidades. Esse acoplamento de v2 **não é a política confirmada por D12** nem serve para transportar as novas decisões de papéis independentes. Não reinterpretar automaticamente um pacote v2 como v3. A adaptação precisa de novo pacote revisado pelo produtor, com decisões de origem explícitas ou preservadas como pendentes.

## Campo independente

Em cada `localities[]` da v3:

- `destination_selection`: campo existente obrigatório `included | excluded | undecided`, somente para destinos.
- `origin_selection`: campo novo opcional `included | excluded | undecided`, somente para origens.
- Ausência de `origin_selection` é preservada como ausência/pêndencia. Não preencher `true`, copiar destino, inverter uma exclusão nem inferir de operação, tipo, proximidade, nó ou atividade do POI.
- `null`, booleanos e valores de outros vocabulários não são aceitos para `origin_selection`. Para estado ainda não definido, omitir ou declarar `undecided`, sem afirmar exclusão humana definitiva.

O app oferece origem somente com `origin_selection=included` e localidade não inativa; oferece destino somente com `destination_selection=included` e localidade não inativa. Não oferecer um item pendente é um limite da interface para iniciar orientação, **não uma decisão de exclusão do cadastro**. Se não houver origem publicada, a interface informa a ausência e, quando pertinente, as definições pendentes. Não escolhe uma entrada do Campus automaticamente.

Uma futura origem explicitamente incluída pode continuar com destino excluído. `poi.destination=false` do acesso não bloqueia partida. As barreiras de acesso continuam independentes: POI inativo, `navigation_enabled=false` ou disponibilidade física `unavailable` impedem o uso; desconhecido permanece desconhecido, acompanhado de ressalva. A curadoria da localidade não certifica abertura da porta, conectividade nem acessibilidade.

## Unidades, acessos e sessão

Mantém-se a escolha consciente localidade → unidade → acesso, inclusive unidade única, retorno/cancelamento e os vínculos explícitos da v2. Na v3, unidades de origem são filtradas pelo **próprio** `origin_selection`; unidades de destino pelo **próprio** `destination_selection`. O pai também precisa ser oferecido para aquele papel. Não herdar curadoria, acesso ou estado de um membro para outro.

`direct_selection` continua tratando só exposição inicial, não autorização de papel. `allow_parent_access` continua tratando só chegada/partida genérica pelo pai; não publica um papel nem inventa acesso/rota. RU exige refeitório conforme D06. IACS continua uma localidade com dois serviços de acesso, sem grupo de unidades fabricado.

Planejamento, URL, início e retomada mantêm pai/unidade/POI presos à identidade e versão do mapa. Os guardas conferem o papel de cada ponta. Nenhum destes campos cria uma rota reversa ou permite usar uma rota fora da elegibilidade/aprovação anteriores.

## Conciliação com D01–D12

- Campus e três entradas fora dos destinos. Origem não foi aprovada: `origin_selection` ausente ou `undecided`, até decisão humana. Tipar Campus como área não cria limite geométrico novo nem muda a máscara territorial.
- Moradia: ativa, nome curto Moradia, fora dos destinos; origem não definida. Declarar serviço apenas da portaria NO-024 quando adaptado explicitamente. NO-025 é referência, não uma segunda entrada. `landmark_reference` não é `access_service` e não entra automaticamente em `accesses`/`services`.
- Direita do Campus mantém vínculo ao 187. Esquerda vinculada ao terminal A do 314, nó `92e4b7ac-2ae1-40b5-b271-23d735046f69`: são dados do Editor, não instruções para o app mover o POI, criar conector ou estimar distância final. Educação Física permanece pendente.
- Biblioteca/auditório F e Centro de Línguas fora dos destinos. Línguas associado à Colmeia com porta própria; não herdar entrada Maia sem confirmação. Não inferir porta fechada ou unidade inativa pela exclusão.
- Colmeia/Maia/EdUFF: atendimento compartilhado declarado explicitamente; EdUFF temporariamente excluída como destino. SAI/CASQ ativos com acessos próprios. CV/lanchonete inativos e excluídos; auditório M excluído com portas inativas. Não reativar por associação.
- PICS/autorregulação: estruturas ativas incluídas como destinos. Point e cantinas: estruturas excluídas. Ruínas são condição/referência; não gerar destinos, acessos ou narração nova apenas a partir desse metadado.
- Estacionamentos: áreas excluídas como destinos, sem concluir inatividade ou exclusão de origem. Esportes/Bosque/Orla: áreas, com operação, curadoria e chegadas ainda pendentes. Referências e regiões derivadas não viram acessos/perímetros físicos.
- BCG segue uma localidade com pendências próprias de contorno/acesso. Carteirinha, setores internos adiados, pilotis N/O e dimensões 224/226/228 continuam pendentes nos respectivos escopos.

Essa lista orienta a adaptação pelo produtor; não é tabela de exceções por nome/ID instalada no consumidor. O banco usa metadados/relações aditivos, sem cadastro nativo completo. O app não lê SQLite nem traduz esses objetos automaticamente. Exige identidade/referências/curadoria revisadas no contrato de distribuição. IDs de origem não equivalem necessariamente aos POIs no manifesto.

## Estado documental e limites

D12 registra a consolidação 2386 → 2387. O recibo D11 posterior já registra a regeneração derivada 2387 → 2388 com oito pilotis. São evidências históricas lidas; não nova leitura do banco, confirmação da revisão atual ou regeneração feita por este chat. Regiões próximas ao Campus/Moradia não os tornam destinos e não comprovam caminhos físicos.

Não alterados banco/mapa, geometrias, vínculos, critérios ou arquivos do Empacotador. Não houve exportação de pacote, geração de áudio, publicação ou reinício do Editor. A política de origem continua dependendo do usuário. Compilar o app local e testar fixtures sintéticas não valida o mapa real nem o cadastro nativo. Integração com pacote v3 revisado e testes físicos permanecem necessários.
