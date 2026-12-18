# Hub Central do Sigabem

Documentação técnica atual de toda a instalação:
`dados/documentacao/sistema/index.html` (caminho relativo à raiz instalada).
O catálogo do Hub inclui os guias e a referência integral de código. A descrição
atual de processos e portas está no capítulo Hub; a inicialização conjunta inclui
também a Galeria, que compartilha os dados do Editor. O Novo Empacotador tem
iniciador próprio e não corresponde ao botão Empacotador deste Hub.

Abra `Iniciar-Hub.cmd` na raiz do projeto. No Windows, o atalho usa um Python
local e abre `http://127.0.0.1:8790/`. O Hub usa apenas a biblioteca padrão
do Python (3.11 ou superior). As ferramentas usam os ambientes já preparados
para cada uma. Se um ambiente estiver ausente, consulte o manual da ferramenta
na área Documentação.

## Operação

O Hub mantém o endereço fixo `http://127.0.0.1:8790/`, com vínculo exclusivo
no Windows e inicialização serializada para evitar instâncias duplicadas.
O supervisor da instalação o verifica a cada 30 segundos após o login.
Isso não impede outro programa de ocupar explicitamente a porta antes do Hub.

As portas das ferramentas são preferências: quando ocupadas por outro serviço
ou por uma base diferente, **Iniciar** escolhe uma porta livre. Use o botão
**Abrir** do Hub para acessar o endereço efetivo. As escolhas ficam em
`dados/hub/logs/service-ports.json` e são revalidadas após reiniciar o Hub.
Uma ferramenta reconhecida com os dados corretos é reutilizada.
Não se encerra o processo que está ocupando a porta preferida.
Como a porta faz parte da origem do navegador, rascunhos em localStorage da
porta anterior devem ser recuperados nessa origem; não são migrados automaticamente.

- **Iniciar todas as ferramentas** sobe Editor, Empacotador, Revisor, Vistoria
  e Artista. Use **Abrir** ou os atalhos no menu. Cada aplicativo abre em aba
  própria e preserva seu endereço e seu armazenamento no navegador.
- O **Homologador** roda sob demanda. O relatório e as evidências de teste
  ficam na pasta de execuções. O Hub apresenta o resultado registrado pelo
  próprio Homologador, inclusive falhas e execuções incompletas.
- **Vistoria** reúne missões, contador de placas, piso do entorno e caminhada.
  A localização das etapas faz parte das missões. Registre a dimensão física
  da placa antes de calcular comprimentos a partir da contagem.
- As ferramentas continuam ativas ao fechar a aba do Hub. Salve as edições e
  aguarde as tarefas ativas antes de usar **Parar**. Esse controle aparece nas
  ferramentas iniciadas pela sessão atual do Hub. Para ferramentas abertas
  diretamente, use seus procedimentos originais de encerramento.
- O Artista é um aplicativo separado. Mantenha sua pasta de ferramentas
  completa, incluindo `web`, `assets` e o modelo `data/initial.json`.

## Dados e portabilidade

Para usar os dados existentes, abra o Hub sem criar configuração. Para mudar
caminhos, copie `config.exemplo.json` para `config.json`, edite e reinicie
o Hub e as ferramentas que estiverem abertas. Os caminhos relativos partem
da pasta do arquivo de configuração. O Hub não move dados automaticamente.

`data_root` define uma raiz comum. Se preenchida, use as seguintes subpastas
ou escolha um caminho diferente em `paths` para qualquer chave:

| Chave | Subpasta em data_root | Caminho atual sem configuração |
| --- | --- | --- |
| editor | editor | data |
| empacotador | empacotador | campus_app/preparador/workspace |
| revisor | revisor | revisor/workspace |
| vistoria | vistoria | data/video-tatil |
| campo | medidas-campo | medidas-campo |
| artista | artista | pasta do Artista/data |
| homologador | homologador | homologador/runs |
| logs | hub/logs | data/hub/logs |
| gemeo | gemeo | gemeo-digital-demo/dist |
| documentacao | documentacao | output |

`artista_tools` seleciona a pasta do aplicativo. `python` aceita uma
substituição por ferramenta, usando as chaves da tabela. Ao usar caminhos
Windows com barras invertidas no JSON, escreva cada barra como duas barras.
Exemplo com barras normais:

```json
{
  "data_root": "D:/Sigabem/dados",
  "artista_tools": "D:/Sigabem/ferramentas/Atelie",
  "paths": {"campo": "D:/Sigabem/recebidos"},
  "python": {"empacotador": "D:/Sigabem/runtime/voz/Scripts/python.exe"}
}
```

Antes de copiar, salve o trabalho em todas as abas e encerre as ferramentas.
Copie o conteúdo de cada pasta para o destino correspondente, incluindo mídias
e backups. No Editor, o ZIP completo também serve para recuperar os dados.
Se copiar a pasta histórica `data` do Editor, separe `video-tatil` e os
logs do Hub nos destinos da tabela. Para manter acesso ao último relatório
histórico do Homologador ao mover seus dados, copie também `homologador/latest.json`
para a nova pasta de execuções. As fontes de ensaio ficam na pasta de ferramentas
do Homologador. O pacote portátil em output/portatil-sigabem-20261113 inclui
os runtimes e scripts de instalação para Windows x64. Use Instalar.cmd no
computador de destino e Iniciar-Sigabem.cmd na instalação resultante.

Para reiniciar somente o Hub após editar a configuração, finalize seu processo
Python pela linha de comando original ou pelo Gerenciador de Tarefas (o
processo cujo comando termina em `hub\server.py`). Em seguida, abra o
atalho de novo. O Hub registra os logs por ferramenta na pasta configurada.
