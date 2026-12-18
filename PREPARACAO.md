> Registro histórico da preparação anterior ao primeiro commit. Posteriormente, o usuário confirmou autorização para todos os conteúdos e aprovou o envio privado. O escopo atual está em RELEASE_SCOPE.md; as fontes operacionais permanecem intactas.

# Preparação local — 17/12/2026

Fontes copiadas da instalação existente; originais e dados preservados. Cada fonte incluída foi conferida contra a origem por SHA-256. O inventário detalhado e os achados ficam fora desta árvore, na pasta de preparação local.

As exclusões são conservadoras: vínculos/junctions nunca são seguidos; bancos, mídias, perfis, evidências de execução, configurações locais e dependências não são material de publicação. Migrações SQL de código são preservadas; dumps de banco não são incluídos.

A triagem verifica padrões de tokens GitHub/AWS/API, chaves privadas, credenciais em URLs, JWT e atribuições sensíveis, além de e-mails e caminhos pessoais. Achados em mocks e testes não devem ser considerados credenciais reais automaticamente. Nenhum valor secreto aparece no relatório. A análise por padrões não garante ausência de segredos.

Pendências antes de publicação:

- Rever contatos, caminhos pessoais, endpoints e identificadores de serviços no código e na documentação.
- Confirmar proveniência e ausência de dados reais nas fixtures mantidas em `src/test/fixtures`.
- Confirmar direitos institucionais, autoria e termos dos componentes de terceiros.
- Decidir quais versões de referência e aplicações constituem a versão principal.
- Documentar instalação independente, dependências e dados sintéticos; verificar testes e recursos visuais.

Não existe histórico original Git conhecido para auditar. O repositório preparado começa sem commits; não há remoto configurado. Arquivos ignorados precisam continuar fora de qualquer futuro commit, inclusive por adição forçada.
