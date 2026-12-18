# Localidade → unidade → acesso — contrato consumidor v2

Nota posterior D12: a regra histórica v2 que usa curadoria de destinos também nas origens não é uma política humana aprovada. O [contrato v3](LOCALITY-NAVIGATION-v3.md), suportado no app local 0.14.0, separa os papéis sem reinterpretar os pacotes v2 já existentes.

Entrega local SigaBem 0.13.0, 14/11/2026, em atendimento a D06. Complementa [v1](LOCALITY-NAVIGATION-v1.md), preservando suas regras de acessos, estados, identidade e integridade. Não é cadastro nativo do Editor nem comprovação de adoção pelo Empacotador. A implementação não publica o app ou mapas.

## Versionamento

O esquema do mapa continua 1 ou 2. A extensão `manifest.locality_navigation` passa a aceitar `schema_version: 2`, mantendo suporte a `schema_version: 1`. Para v2, exigir:

```json
{
  "app_id": "sigabem",
  "min_app_version": "0.13.0",
  "required_features": ["locality-navigation-v1", "locality-units-v1"]
}
```

Acrescentar essas declarações às outras exigidas pelo mapa. Não substituir seus recursos anteriores. Consumidores antigos recusam o recurso obrigatório. Versão/declarações incoerentes bloqueiam o mapa antes da ativação. `locality-units-v1` exige extensão v2, inclusive quando `unit_groups` estiver vazio.

Mapas sem extensão continuam no fluxo legado de POIs. A extensão v1 conserva a escolha localidade/acesso sem menu de unidades: o `parent_id` de v1 era informativo e **não é reinterpretado** como autorização de uma nova etapa. Migrar v1 para v2 exige adaptação explícita pelo produtor, revisão dos vínculos/estados e nova identidade de versão do mapa; não alterar declarações ou hashes de pacotes já distribuídos.

## Dados adicionais

As coleções `localities`, `accesses` e `services` continuam com a semântica de v1. `localities` aceita metadados opcionais não vazios `short_name`, `descriptive_name`, `description`, e `alternate_names` (lista de textos não vazios). Ausência é preservada. Não preencher nomes por inferência nem converter automaticamente `full_name`/`display_name` legados. O produtor resolve conflitos a partir das decisões revisadas.

Na v2, `unit_groups` é uma coleção obrigatória:

```json
{
  "locality_id": "<ID estável da localidade escolhida primeiro>",
  "unit_ids": ["<ID estável da unidade 1>", "<ID estável da unidade 2>"],
  "allow_parent_access": false
}
```

`locality_id` é único entre os grupos; referências devem existir. Cada membro deve ser `unit_establishment`. Membros repetidos, autoassociação e conflitos com `parent_id` explícito são recusados. O produtor declara o atendimento de **cada unidade** em `services`; portas do pai, da unidade vizinha ou da edificação não são herdadas. `building_id` sozinho não cria grupo. O `building_id` deste contrato é uma referência de localidade explicitamente revisada; não copiar o campo homônimo legado do Editor como relação automaticamente.

Este recorte admite uma etapa de unidade. Grupos aninhados são recusados, evitando ignorar silenciosamente uma etapa adicional. Uma mesma unidade pode pertencer a grupos explícitos distintos; o pai escolhido fica registrado no contexto da sessão. Hierarquias mais profundas exigirão extensão versionada futura.

O grupo pode preservar membros excluídos ou ainda sem acesso: cadastro e curadoria são distintos. Uma unidade é oferecida somente se `destination_selection=included`, `operational_status!=inactive` e existir acesso habilitado para aquela ponta do trajeto, respeitando disponibilidade física, flags legados e serviços explícitos. Disponibilidade ou operação `unknown` não vira confirmação positiva; permanece acompanhada de ressalva. Ter porta habilitada não garante rota/conectividade: as rotas existentes são conferidas na etapa seguinte.

`direct_selection`, booleano opcional **somente em v2**, controla exposição inicial:

- Unidade pertencente a um grupo não aparece diretamente por padrão; o usuário a escolhe depois do pai.
- `direct_selection=true` permite também exposição direta quando a própria localidade estiver incluída e não inativa. Não publica unidades excluídas.
- `direct_selection=false` oculta a localidade da lista inicial, preservando eventual seleção como unidade elegível.
- Localidade sem grupo pai aparece na lista inicial por padrão, desde que incluída e não inativa.

Na v2 a lista inicial de ambas as pontas usa curadoria `included`; a regra anterior de origem de v1 permanece intacta. Associação física, membro no grupo ou existência de POI não substituem curadoria.

## Escolha e retorno

1. O usuário escolhe a localidade pelo nome, nome curto e identificação descritiva exibidos na opção; a descrição declarada é apresentada após a seleção.
2. Havendo grupo, o app pergunta **qual unidade**, com opção inicial vazia. Mesmo uma única unidade elegível exige escolha consciente. Não ordenar/escolher por proximidade nem preencher pela porta mais próxima.
3. Depois da unidade, o app pede o acesso atendente; principal/secundário continuam alternativas de acesso da unidade, nunca unidades novas. Não selecionar acesso automaticamente.
4. Mudar a unidade limpa o acesso anterior. Voltar à escolha da unidade limpa unidade/acesso e move o foco para o seletor; o pai e a outra ponta do trajeto permanecem. Cancelar a escolha da localidade limpa apenas aquela ponta e devolve o foco ao seletor de localidade, sem iniciar percurso ou substituir sessão ativa.
5. Sem unidades elegíveis não há seletor vazio de unidade. Exibe-se a pendência. Se não houver acesso habilitado, também não há seletor vazio de acesso.

`allow_parent_access=false` impede chegada genérica ao pai e exige unidade. `true` só autoriza um botão explícito para escolher acesso do pai sem unidade; ainda são necessários um serviço real do pai, um acesso habilitado e rota existente. Nenhuma opção é escolhida automaticamente, mesmo quando só houver uma. **Para o RU, declarar false**: não há autorização de chegada genérica ao RU.

Os seletores nativos têm labels distintos por ponta, orientação textual associada ao seletor de unidade, controles acionáveis por teclado e botões de retorno/cancelamento. Não há narração extra automática nem alteração da preferência de leitor de tela. A validação física com leitor de tela permanece necessária.

## Contexto e guardas

As consultas de planejamento e a sessão local preservam `originLocality`/`destinationLocality` como unidade efetiva quando escolhida, mais `originParentLocality`/`destinationParentLocality` como pai escolhido. Os IDs `origin`/`destination` das rotas continuam os POIs de acesso. No retorno ao planejamento, esses dados só restauram seleções quando os vínculos e estados ainda forem válidos. As telas seguintes mostram pai → unidade → acesso e as condições conhecidas.

V2 exige contexto explícito das duas localidades para iniciar/retomar. Unidade oculta da lista inicial exige contexto de pai coerente. URLs sem contexto, pares forjados, pai sem chegada genérica autorizada ou acesso de outra unidade não liberam orientação; a tela de preparação pode continuar como consulta. Nenhuma destas regras altera o texto/áudio aprovado do roteiro ou garante orientação interna.

O contexto é preso à identidade/versão do mapa. Mudar pai/unidade usando a mesma porta não equivale à sessão em andamento: a substituição continua exigindo encerrar a sessão anterior, conforme o fluxo existente.

## Adaptação D01–D06

Usar os nomes aprovados, sem nomes de teste ou IDs inventados em mapas de produção:

| Localidade | Nome curto | Nome descritivo |
|---|---|---|
| Restaurante Universitário | RU | Restaurante Universitário do Gragoatá |
| Refeitório 1 | Ref1 | Restaurante Universitário — Refeitório 1 |
| Refeitório 2 | Ref2 | Restaurante Universitário — Refeitório 2 |

RU terá grupo com os dois refeitórios e `allow_parent_access=false`. Usar identidades de localidades revisadas pelo produtor; o contorno `final/GRG-FINAL-REF-GRG-PMN-492985` é referência documental, não ID de entidade nova já criada. Resolver explicitamente os POIs reais do manifesto para as origens Ref1 `final/GRG-FINAL-POI-GRA-NO-026` e Ref2 `final/GRG-FINAL-POI-GRA-NO-027`. Preservar nomes alternativos como Bandejão, se declarados; não usar R1/R2 como nomes curtos. Carteirinha continua adiada.

IACS permanece uma localidade com dois acessos, sem grupo de unidades fabricado. Colmeia/Maia/EdUFF só usam serviços explicitamente confirmados: EdUFF permanece excluída e não pode reaparecer apenas por fazer parte de grupo/associação. SAI/CASQ conservam acessos próprios; não convertê-los em setores servidos pela entrada geral do Bloco A. Setores internos adiados não são criados. Galeria, Centro de Vivências e auditório M continuam sujeitos à exclusão/inatividade e aos estados específicos, sem inferir fechamento da unidade pelas portas. BCG continua uma localidade, com suas pendências de acesso preservadas.

Os documentos D01–D06 não foram transformados em regras por nomes/IDs fixos no consumidor. Sem adaptação revisada e pacote novo, a instalação não adquire automaticamente relações nativas. Não foram alterados mapa, banco, geometrias, fotos, estados operacionais ou arquivos do Empacotador. Dimensões 224/226/228 permanecem pendentes.
