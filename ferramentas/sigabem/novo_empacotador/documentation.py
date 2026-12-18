"""Curated, read-only local system documentation; no directory browsing."""
import hashlib
from pathlib import Path
from .config import ConfigurationError,digest
from . import __version__

ROOT=Path(__file__).resolve().parents[3]/'dados/documentacao/novo-empacotador'
# Explicit identifiers avoid exposing private support logs or arbitrary paths.
DOCUMENTS=(
 ('recorded-rehearsal','Seleção e ensaio com áudio','operation','SELECAO-E-ENSAIO-COM-AUDIO-v1.txt','Distribuição explícita, reuso exato de narrações e ensaio gravado no consumidor >=0.25.0, sem aprovação de caminhada.'),
 ('metric-continuity','Retas métricas e entrada no piso tátil','architecture','CONTINUIDADE-METRICA-v1.txt','Composição /7, limites das junções técnicas e giros explícitos na entrada do tátil.'),
 ('field-commands','Comandos de campo nos roteiros','architecture','ROTEIROS-DE-CAMPO-v1.txt','Narrativa e adaptação /8 preservam comandos explícitos em intervalos com cobertura integral das ações, sem converter passos ou conceder aprovação.'),
 ('departure-prose','Prosa e orientação na saída','architecture','PREPARACAO-SAIDA-PROSA-v1.txt','Adaptação /9 preserva o texto nativo e mantém a orientação inicial como pendência estruturada; reconciliação dos textos N/O.'),
 ('generation-sources','Fontes da geração em mapas completos','architecture','FONTES-GERACAO-v1.txt','Carregamento por operação, integridade, revisões e recomposição exata da narrativa.'),
 ('arrival-approach','Aproximação e interrupções do piso tátil','operation','AVISOS-APROXIMACAO-E-PISO-TATIL-v1.txt','Avisos anteriores à confirmação, veículos, mudanças de piso, configurações e referências ainda pendentes.'),
 ('system-guide','Guia atual do sistema','current','GUIA-ATUAL-DO-SISTEMA.txt','Entrada principal: fluxo disponível, responsabilidades, limites e pendências.'),
 ('approved-decisions','Decisões aprovadas','reference','DECISOES-APROVADAS.txt','Registro de decisões; a disponibilidade atual de cada função está no guia.'),
 ('configuration-example','Exemplo de configuração v5','reference','Exemplo-configuracao-apoio-visual-v5.toml','Arquivo comentado aprovado; preservar campos não significa implementação integral.'),
 ('graph-sections','Segmentos e trechos','architecture','ARQUITETURA-SEGMENTOS-E-TRECHOS.txt','Modelo de segmentos físicos, percursos e divisão em trechos.'),
 ('editor-library','Biblioteca do Editor','architecture','INTEGRACAO-BIBLIOTECA-EDITOR-v1.txt','Importação de revisões nativas e preservação de suas fontes.'),
 ('persistent-rules','Configuração e ajustes persistentes','operation','CONFIGURACAO-WEB-E-AJUSTES.txt','Edição web, revisões e inclusão dos ajustes.'),
 ('batch-generation','Geração em lote','operation','GERACAO-LOTE-v1.txt','Seleção e geração de pares dirigidos.'),
 ('manual-cuts','Edição de cortes','operation','EDICAO-CORTES-v1.txt','Ajustes da divisão em trechos e recomposição das dependências.'),
 ('editorial-composition','Composição editorial','architecture','COMPOSITOR-EDITORIAL-v1.txt','Catálogo e composição dos textos com rastreabilidade.'),
 ('departure-handoff','Preparação e início do percurso','architecture','PARTIDA-CONVERGENTE-v1.txt','Cobertura explícita do deslocamento inicial pela preparação, sem duplicação ou aprovação implícita.'),
 ('narrative','Narrativa sequencial','architecture','NARRATIVA-SEQUENCIAL-v1.txt','Ordem das ações, confirmação e fases do roteiro.'),
 ('feature-checkpoints','Fechamentos com referências do mapa','operation','FECHAMENTOS-REFERENCIAS-MAPA-v1.txt','Sugestões de início/final de rampa ou escadaria, com revisão e preservação dos ajustes manuais.'),
 ('reviews','Revisão manual','operation','REVISAO-MANUAL-v1.txt','Edição e histórico das instruções sem presumir aprovação.'),
 ('inspection-disposition','Efeito das avaliações de inspeção','operation','EFEITO-AVALIACOES-v1.txt','Atendimento à revisão, exceções justificadas e correções ainda exigidas, sem aprovar o pacote.'),
 ('review-reapplication','Reaplicação de ajustes','operation','REAPLICACAO-AJUSTES-v1.txt','Conferência explícita de fontes para outra geração.'),
 ('missing-information','Políticas de informações ausentes','reference','POLITICAS-AUSENCIAS-029.txt','Tratamento das ausências; não completa fatos do mapa.'),
 ('access-suitability','Adequação dos acessos','architecture','ADEQUACAO-ACESSOS-v1.txt','Avaliação nativa das portas, separada da acessibilidade motora.'),
 ('access-workbench','Comparação de acessos na bancada','operation','ESCOLHA-ACESSOS-v1.txt','Entrega 0.33: comparação. A integração posterior está no documento do aplicativo.'),
 ('access-app','Escolha de acessos no aplicativo','architecture','ESCOLHA-ACESSOS-APLICATIVO-v1.txt','Contrato de preparação /7 e consumidor de homologação >= 0.21.0.'),
 ('transitions','Transições e procedência','architecture','TRANSICOES-PROCEDENCIA-v1.txt','Vínculos orientados e evidências de transição.'),
 ('preparation','Identidade e manifesto','architecture','IDENTIDADE-MANIFESTO-v1.txt','Base da identidade; extensões posteriores estão nos documentos específicos.'),
 ('assets','Ativos congelados','architecture','ATIVOS-CONGELADOS-v1.txt','Capa original, captura e vinculação às fontes da preparação.'),
 ('manifest-validation','Conferência do manifesto','operation','CONFERENCIA-MANIFESTO-v1.txt','Entrega 0.35: diagnóstico pelo validador real, sem liberação operacional.'),
 ('file-assembly','Arquivos e montagem','operation','ARQUIVOS-E-MONTAGEM-v1.txt','Entrega 0.36: inventário e núcleo manifesto/capa; gravações e ZIP final pendentes.'),
 ('distribution-projection','Manifesto para distribuição','architecture','DISTRIBUICAO-PROJECAO-v1.txt','Projeção enxuta e rastreável; não substitui o pacote completo com gravações.'),
 ('inspection-dossier','Dossiê de homologação','operation','DOSSIE-HOMOLOGACAO-v1.txt','ZIP de revisão; não confundir com o pacote operacional.'),
 ('consumer-tests','Testes do consumidor local','operation','TESTES-CONSUMIDOR-LOCAL-v1.txt','Testes da inspeção local, evidências e limites da cobertura.'),
 ('real-map-testing','Ensaios com o mapa real','current','HOMOLOGACAO-REAL-20261122.txt','Seleção explícita dos Refeitórios, textos e resultados de escala com limitações registradas.'),
 ('non-audio-finalization','Fechamento, ZIP final e aceite','operation','FECHAMENTO-SEM-AUDIO-v1.txt','Gates efetivos, consumidores locais, aceite revogável e envio separado ao repositório.'),
 ('recording-identity','Identidade das gravações','architecture','IDENTIDADE-GRAVACOES-v1.txt','Contrato de metadados e compatibilidade da gravação original; primeiro incremento de áudio, sem síntese.'),
 ('model-inventory','Conferência dos arquivos do modelo','architecture','INVENTARIO-MODELO-v1.txt','Hashes por leitura em blocos, comparação explícita e detecção de divergências nos arquivos selecionados.'),
 ('recording-library','Biblioteca de gravações','architecture','BIBLIOTECA-GRAVACOES-v1.txt','Armazenamento imutável de WAV, integridade dos bytes, duração e seleção explícita de versões.'),
 ('pronunciation-dictionary','Dicionário de pronúncia','architecture','DICIONARIO-PRONUNCIA-v1.txt','Substituições aprovadas somente no texto de síntese, com rastreabilidade e preservação do texto exibido.'),
 ('speech-text','Texto de síntese sem conversão automática','architecture','TEXTO-SINTESE-SEM-CONVERSAO-v1.txt','Dicionário aprovado, algarismos preservados e opção de conversão explicitamente desativada na configuração r5.'),
 ('speech-renderer','Adaptador local de síntese','architecture','ADAPTADOR-SINTESE-v1.txt','Supertonic-2 explícito com Ana/F3, parâmetros efetivos, inventário e geração local de WAV original.'),
 ('speech-jobs','Lotes e reuso de gravações','architecture','FILA-GRAVACOES-v1.txt','Lotes sequenciais com decisão de reuso, políticas de regeneração, recibos e falhas explícitas.'),
 ('mp3-encoding','Codificação MP3 e cache','architecture','CODIFICACAO-MP3-v1.txt','Perfis A2/A3/high-96, identidade do codificador, cópia verificada e conferência do MP3 real.'),
 ('speech-composition','Composição de frases e playlists','architecture','COMPOSICAO-FRASES-v1.txt','Divisão conservadora, texto exato, clipes reutilizáveis e playlists compatíveis com o SigaBem.'),
 ('speech-binding','Vínculo de áudio ao candidato','architecture','VINCULO-AUDIO-CANDIDATO-v1.txt','Fontes congeladas, referências por instrução/trecho/fase e preservação dos bloqueios de revisão.'),
 ('voice-metadata','Metadados da voz e licença','architecture','METADADOS-VOZ-v1.txt','Inventário e registros originais conferidos, hashes explícitos e licença integral preparada para distribuição.'),
 ('recorded-candidate-archive','ZIP candidato com áudios','architecture','ZIP-CANDIDATO-COM-AUDIOS-v1.txt','Montagem por blocos com manifesto, MP3, licença e capa congelada; importador real sem aprovação de uso.'),
 ('audio-builds','Gerar áudios e ZIP pela bancada','operation','GERACAO-AUDIOS-BANCADA-v1.txt','Geração local em segundo plano, fontes congeladas, diagnóstico e download do candidato conferido.'),
 ('screen-reader-package','Pacote sem áudio para leitor de tela','operation','PACOTE-LEITOR-TELA-v1.txt','ZIP textual para ensaio na homologação, instruções acessíveis, lacunas explícitas e recibo das fontes sem aprovação de caminhada.'),
 ('approved-native-texts','Seleção de textos nativos aprovados','architecture','SELECAO-TEXTOS-APROVADOS-v2.txt','Preferência versionada pela aprovação confirmada, sem descartar rascunhos ou alterar artefatos históricos.'),
 ('saved-dossiers','Retomar dossiês e testes arquivados','operation','RETOMADA-DOSSIES-v1.txt','Fontes exatas e recuperação dos resultados já salvos sem gerar arquivo ou executar teste.'),
 ('saved-inspections','Retomar inspeções salvas','operation','RETOMADA-INSPECOES-v1.txt','Reabrir evidências e históricos da narrativa exata sem criar ou transferir decisões.'),
 ('saved-narratives','Retomar narrativas salvas','operation','RETOMADA-NARRATIVAS-v1.txt','Reabrir a versão exata do roteiro com seus vínculos, fontes e proteções de edição.'),
 ('narrative-review-queue','Fila agrupada de revisão dos roteiros','operation','FILA-REVISAO-ROTEIROS-v1.txt','Contextos e ocorrências sem texto, fontes fixadas e localização no mapa sem aprovação coletiva.'),
 ('distance-checkpoints','Fechamentos por distância','architecture','FECHAMENTOS-DISTANCIA-v1.txt','Ajustes explícitos sem marco perceptível, fontes fixadas e revisão preservada.'),
 ('distance-narration','Movimentos e direções por distância','architecture','NARRACAO-DISTANCIAS-v1.txt','Composição calculada versionada, arredondamento configurável e âncoras explícitas, sem marcos físicos inventados.'),
 ('distance-scope','Distâncias somente fora do piso tátil','operation','ESCOPO-DISTANCIAS-v1.txt','Configuração das instruções sem metragem sobre piso tátil, preservando deslocamentos sem tátil e a reprodução histórica.'),
 ('landmark-narration','Roteiros por referências reconhecíveis','operation','ROTEIROS-POR-REFERENCIAS-v1.txt','Frases contínuas, bifurcações nativas do tátil, curvas implícitas e confirmações em marcos; comparação com Gragoatá 0.1.0.'),
 ('audio-remaining','Pendência operacional de áudio','current','PENDENCIA-AUDIO-v1.txt','Estado da identidade e pendências de síntese, biblioteca, composição, qualidade e ZIP completo.'),
 ('delivery-history','Histórico das entregas','history','ESTADO-E-CONCLUSAO-20261121.txt','Registro cumulativo; cabeçalhos e estados antigos são históricos.'),
 ('todo-history','Pendências e seu histórico','history','TO-DO.txt','Registro cumulativo; o resumo atual das pendências está no guia.'),
)
MAX_DOCUMENT=1024*1024
GROUPS={'current':'Guia atual','architecture':'Arquitetura e contratos','operation':'Uso da bancada','reference':'Referências','history':'Histórico'}


def _entry(identifier):
    return next((row for row in DOCUMENTS if row[0]==identifier),None)


def _read(row,root):
    folder=Path(root).resolve();path=(folder/row[3]).resolve()
    if not path.is_relative_to(folder):raise ConfigurationError('Documento fora da pasta de documentação')
    with path.open('rb') as stream:data=stream.read(MAX_DOCUMENT+1)
    if len(data)>MAX_DOCUMENT:raise ConfigurationError('Documento acima do limite local de 1 MiB')
    try:text=data.decode('utf-8')
    except UnicodeError as error:raise ConfigurationError('Documento não está em UTF-8') from error
    return data,text


def document(identifier,root=ROOT):
    row=_entry(identifier)
    if row is None:raise ConfigurationError('Documento não está no catálogo publicado da bancada')
    try:data,text=_read(row,root)
    except OSError as error:raise ConfigurationError('Documento local indisponível') from error
    return {'id':row[0],'title':row[1],'group':row[2],'filename':row[3],'description':row[4],
        'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'text':text,
        'content_type':'application/toml; charset=utf-8' if row[3].endswith('.toml') else 'text/plain; charset=utf-8',
        'read_only':True}


def catalogue(root=ROOT):
    entries=[];issues=[]
    for row in DOCUMENTS:
        info={'id':row[0],'title':row[1],'group':row[2],'filename':row[3],'description':row[4]}
        try:
            value=document(row[0],root);info.update(available=True,sha256=value['sha256'],bytes=value['bytes'])
        except ConfigurationError as error:
            info.update(available=False,sha256=None,bytes=None);issues.append({'id':row[0],'message':str(error)})
        entries.append(info)
    body={'format':'sigabem.system-documentation/1','packager_version':__version__,'groups':GROUPS,
        'documents':entries,'issues':issues,'default_document':'system-guide','read_only':True,
        'meaning':'Catálogo curado de documentos locais. Notas históricas não substituem o guia atual; a consulta não modifica versões ou dados.'}
    return {'key':digest(body),**body}
