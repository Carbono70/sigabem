# SigaBem — transporte multipart v1 (consumidor 0.10.0, etapa 1)

Transporte do **único mapa Gragoatá Completo**, não uma divisão lógica em mapas.
O produtor é o empacotador, não este app. Os manifests existentes continuam nos
schemas 1 e 2, com identidades e bytes originais preservados. Nenhuma publicação
ou mudança no catálogo/RPC/Storage está incluída nesta etapa.

## Compatibilidade e limites

- `mp3-audio-v1` em `compatibility.required_features`, com
  `min_app_version >= "0.10.0"`, é obrigatório para qualquer `.mp3`.
- Acima de **50 MiB de ZIP**, **200 MiB expandidos** ou **2000 entradas**,
  é obrigatório `large-package-v1` e mínimo `0.10.0` (igualdade ainda é legado).
- Limites absolutos: **268435456 bytes ZIP (256 MiB)**,
  **536870912 bytes expandidos (512 MiB)** e **5000 entradas**, incluindo diretórios.
- WAV e mapas pequenos legados continuam aceitos. Exportação de anotações
  permanece com limite independente de **50 MiB**; não herda estes limites.
- A validação ZIP preflight confere diretório/cabeçalhos, entradas duplicadas,
  caminhos relativos seguros, limites declarados e sobreposição antes de expandir.
  A expansão incremental verifica bytes reais, tamanho exato e CRC por entrada;
  não aceita exceder declarado (ZIP bomb), truncamento, criptografia, ZIP64,
  múltiplos volumes ZIP ou métodos além de stored/deflate.

## Áudio

`audio[].path` pode terminar `.wav` ou `.mp3`, sob `audio/`.
WAV legado permite ausência de `mime_type`; se presente, `audio/wav`.
MP3 exige `mime_type: "audio/mpeg"`. Blob local conserva o MIME real de formato.
Importação e reabertura conferem formato, SHA-256 dos bytes e `text_hash`
do texto UTF-8 quando `text` existe, sem reescrever os dados.

MP3 é validado estruturalmente: MPEG 1/2/2.5 Layer III, bitrate/sample rate válidos,
comprimento de cada frame, sequência completa de pelo menos dois frames com
versão/sample rate constantes, CRC/side-info com espaço mínimo, ID3v2 2/3/4 com
flags/bounds/synchsafe e footer v2.4 quando indicado, trailer ID3v1 opcional.
`ID3` isolado, sync isolado, truncamento e lixo entre/depois dos frames rejeitam.
Free-format não é suportado. A verificação **não decodifica** conteúdo, CRC MPEG,
reservatório ou qualidade sonora: playback no navegador é teste separado.
O hook existente usa URLs dos Blobs sem converter MP3 para WAV.

Referência aprovada do produtor: Ana/F3/1.15, libsndfile MP3 CBR ~56 kbps mono,
20 s ~138 KiB. Isso não é uma exigência de duração/tamanho nem validação de campo;
o app não sintetiza nem altera áudio/voz.

## `distribution.json` (bytes UTF-8 originais)

Máximo **1048576 bytes (1 MiB)**. O hash dos bytes **originais**, e não JSON
resserializado, é retornado por `parseDistributionIndex` para pinagem futura
no catálogo. Exemplo ilustrativo de estrutura, não um mapa/arquivo real:

```json
{
  "format": "sigabem-multipart",
  "schema_version": 1,
  "package_id": "identidade-do-manifest",
  "package_version": "versao-do-manifest",
  "bundle": {
    "filename": "gragoata-completo.zip",
    "bytes": 41943041,
    "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  },
  "part_size": 41943040,
  "parts": [
    { "index": 0, "path": "part-00000.bin", "offset": 0, "bytes": 41943040, "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" },
    { "index": 1, "path": "part-00001.bin", "offset": 41943040, "bytes": 1, "sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc" }
  ]
}
```

Regras obrigatórias:
- `bundle.filename`: basename ASCII seguro `[A-Za-z0-9][A-Za-z0-9._-]*.zip`,
  até 255 caracteres, sem `..`, barra, backslash, URL ou controles.
- Hashes: exatamente 64 caracteres hexadecimais **minúsculos**.
- Inteiros: seguros, sem sinal negativo/frações; total positivo <=256 MiB.
- `part_size` exatamente **41943040 (40 MiB)**; de 1 a **7 partes**.
- Índices exatos 0-based na ordem da lista; caminhos exatamente
  `part-00000.bin`, `part-00001.bin`, etc., nunca URLs.
- Offset inicial 0 e offsets contíguos; cada parte 40 MiB, exceto última
  positiva <=40 MiB; contagem = ceil(total/40 MiB), soma = total.
- Duplicatas, gaps, desordem, extras de partes e nomes perigosos rejeitam.

## API consumidora e memória

`validateDistributionIndex(raw)` valida forma; `parseDistributionIndex(bytes)`
valida limite/UTF-8/JSON e retorna índice validado + SHA original.
`reassemblePackage(indexBytes, iterable, options)` aceita iterable/async iterable
de `{index,path,bytes}` na ordem exata. Confere tamanho e hash de cada parte
**sequencialmente**, copia no ZIP, confere hash total antes de `parsePackageFile`,
e compara `package_id/package_version` após validação. Nunca ativa mapa, encerra
sessão, faz rede ou obtém consentimento.

Não usar `Promise.all` de partes grandes. Async iterable permite liberar cada
parte após copiar; arrays continuam retidos pelo chamador. Pico inclui ZIP
montado (até256 MiB), parte atual (até40 MiB), cópias temporárias de SHA,
conteúdo expandido/Blobs (até512 MiB) e buffers transitórios de inflate/cópia.
**512 MiB não é teto de RAM**; dispositivos podem ficar sem memória antes dos
limites. O leitor cede ao event loop entre chunks de 4 KiB comprimidos/entradas,
com expansão limitada e callback `onProgress` por fase; não promete worker,
zero pausas ou importação viável em todo celular. Hash Web Crypto é assíncrono;
scan estrutural MP3 é limitado a256 MiB por arquivo e cede entre áudios.

## Etapa 2 pendente

Catálogo pinando SHA dos bytes originais do índice, RPCs/reservas e assinatura
privada das partes, recuperação/download e UI de progresso, integrados ao
guard de mutação/consentimento/commit atômico existente. Autorizações continuam
ao vivo no servidor; não ampliar acesso, bucket público ou enviar dados locais.
Playback real de MP3 aprovado e validação de campo permanecem ensaios separados.