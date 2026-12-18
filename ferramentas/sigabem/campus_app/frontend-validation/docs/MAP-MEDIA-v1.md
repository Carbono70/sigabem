# MAP-MEDIA v1 — proposta de mídia opcional (app 0.11.0)

Contrato consumidor implementado; o produtor deve confirmar a adoção no chat EMPACOTADOR. Nenhum mapa existente foi alterado. Não exige nova feature nem schema: manifest schemas 1 e 2 mantidos.

```json
{"map_media":{"schema_version":1,"icon":{"path":"assets/map-icon.png","mime_type":"image/png","bytes":12345,"sha256":"<64 caracteres hexadecimais minúsculos dos bytes originais>","width":512,"height":512,"alt":"Descrição real do ícone","credit":"Crédito fornecido pelo responsável","license":"Licença fornecida pelo responsável"},"photo":{"path":"assets/map-photo.jpg","mime_type":"image/jpeg","bytes":123456,"sha256":"<64 caracteres hexadecimais minúsculos dos bytes originais>","width":1600,"height":900,"alt":"Descrição real da foto"}}}
```

Exemplo esquemático, não é pacote válido nem foto/logo institucional. `icon` e `photo` são independentes e opcionais; os tamanhos/hashes do exemplo devem ser substituídos pelos valores reais. `source_url`, `credit`, `license` são textos opcionais. `source_url` deve ser HTTPS seguro e aparece como texto nos detalhes: não é fonte automática de imagem.

- Ícone: caminho exato `assets/map-icon.png`, PNG, 512×512, entre 1 e 1.048.576 bytes.
- Foto: caminho exato `assets/map-photo.jpg`, JPEG, 1600×900, entre 1 e 2.097.152 bytes.
- `alt`: texto real não vazio, até 2000 caracteres; créditos/licença/fonte, quando presentes, até 2000 caracteres.
- SHA-256 minúsculo dos bytes originais, tamanho exato, assinatura binária e dimensões obrigatórios. PNG valida limites dos chunks e CRC; JPEG valida segmentos até SOF/SOS e marcador final. Isto não promete decodificação completa: renderização é responsabilidade do navegador.
- Nenhum SVG/HTML, caminho remoto, caminho alternativo ou URL automática é aceito. ZIP continua sujeito a CRC, paths e limites globais anteriores.
- Bytes verificados preservados localmente, sem recodificação. Reabertura revalida mídia. Ausência = ícone MapIcon e nenhuma foto. Mídia opcional inválida é isolada por item com aviso; não impede o mapa íntegro nem afeta áudio/geometria/anotações.
- Ícone `contain`, foto proporcional abaixo do nome, créditos em Informações do mapa. Nenhuma arte/foto UFF foi fabricada.
