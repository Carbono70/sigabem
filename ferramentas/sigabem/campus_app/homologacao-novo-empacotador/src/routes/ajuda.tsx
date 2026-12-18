import { createFileRoute, Link } from "@tanstack/react-router";
import { Back, FlowTitle } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { HOMOLOGATION_MESSAGE } from "@/lib/homologation";

export const Route = createFileRoute("/ajuda")({
  head: () => pageHead("Ajuda", "Como carregar e usar mapas de arquivos locais na homologação do SigaBem, inclusive sem internet."),
  component: Help,
});

const SOURCES = [
  { href: "https://support.apple.com/pt-br/102440", label: "Apple: encontrar downloads no iPhone ou iPad", note: "Os arquivos baixados ficam no app Arquivos, normalmente na pasta Downloads, no iCloud Drive ou em No Meu iPhone/iPad, conforme os ajustes." },
  { href: "https://support.apple.com/en-lamr/guide/iphone/iphea86e5236/ios", label: "Apple: adicionar um site à Tela de Início (em inglês)", note: "No Safari, use o botão Compartilhar e a opção Adicionar à Tela de Início para criar um ícone do site." },
  { href: "https://support.google.com/chrome/answer/95759?hl=pt-BR&co=GENIE.Platform%3DAndroid", label: "Google: baixar arquivos no Chrome para Android", note: "No Android, os arquivos baixados podem ser vistos nos Downloads do Chrome ou no app de arquivos do aparelho." },
  { href: "https://webkit.org/blog/14403/updates-to-storage-policy/", label: "WebKit: política de armazenamento do Safari (em inglês)", note: "O Safari limita e pode remover dados guardados por sites, com regras diferentes para apps adicionados à Tela de Início." },
];

function Help() {
  return (
    <div className="help-page space-y-3">
      <Back />
      <FlowTitle>Ajuda</FlowTitle><p><Link to="/homologacao/candidatos">Inspecionar candidatos do novo empacotador</Link>: prévias locais com pendências, sem substituir mapas ou iniciar caminhada.</p>
      <p>O mapa inclui os caminhos e roteiros. Alguns mapas também incluem gravações de áudio. Os mapas para leitor de tela apresentam as instruções em texto. Nesta homologação, use somente uma cópia local: um arquivo ZIP entregue pela equipe, sem conta nem cadastro.</p>

      <section className="support-band space-y-3" aria-labelledby="repositorio">
        <h2 id="repositorio">Repositório, publicação e envio remoto</h2>
        <p role="status" className="font-semibold">{HOMOLOGATION_MESSAGE}</p>
        <p>Entrar, criar cadastro, consultar ou baixar do catálogo, publicar mapas e enviar anotações remotamente estão desativados. Nenhum arquivo ou dado do percurso é enviado a um backend.</p>
      </section>

      <h2 id="carregar">Carregar de uma cópia local (arquivo ZIP)</h2>
      <ol>
        <li>Peça o arquivo ZIP do mapa à equipe responsável.</li>
        <li>Guarde o ZIP no aparelho. Não descompacte.</li>
        <li>Abra <Link to="/mapa">Mapas</Link>, toque em <strong>Selecionar outro mapa</strong> e depois em <strong>Carregar outro mapa a partir de um arquivo local</strong>.</li>
        <li>Escolha o próprio arquivo ZIP.</li>
        <li>Aguarde a verificação e a ativação.</li>
        <li>Confira nome, local e versão do mapa.</li>
        <li>Toque em <strong>Usar este mapa</strong>.</li>
      </ol>
      <p>O arquivo fica só neste aparelho; ele não é enviado a nenhum servidor. Arquivos JSON antigos também são aceitos, mas podem não ter áudios gravados. Prefira o ZIP completo.</p>
      <p>Se houver um trajeto em andamento, o SigaBem pergunta se você quer encerrá-lo. Se cancelar, o mapa e o trajeto atuais continuam como estavam.</p>

      <h2>Mapas instalados</h2><p>Em Mapas, confira o Mapa em uso. Em Selecionar outro mapa, a lista mostra todos os mapas guardados e marca aquele em uso. Escolher um mapa verifica sua integridade antes da troca. Carregar outro mapa não apaga os demais. Se houver um trajeto em andamento, cancelar a troca preserva mapa e progresso.</p>
      <h2 id="offline">Sem internet e armazenamento</h2>
      <ol>
        <li>Importe o arquivo local do mapa por completo.</li>
        <li>Antes de desconectar, confira se o mapa e o trajeto abrem.</li>
      </ol>
      <p>Depois disso, o mapa guardado e seus áudios podem funcionar sem internet. O catálogo remoto não é consultado nesta homologação.</p>
      <ul>
        <li>Guarde uma cópia do ZIP como reserva.</li>
        <li>O mapa fica guardado por navegador, perfil e aparelho. O progresso não é sincronizado.</li>
        <li>Janelas privadas ou anônimas podem apagar tudo ao fechar.</li>
        <li>Limpar os dados do site ou do navegador, ou falta de espaço, pode remover o mapa.</li>
        <li>Reinstalar o app ou usar outro navegador pode exigir importar de novo.</li>
      </ul>

      <h2 id="aparelhos">Por aparelho</h2>
      <h3>iPhone e iPad</h3>
      <ul>
        <li>O ZIP costuma ficar no app Arquivos, em Downloads (no iCloud Drive ou em No Meu iPhone/iPad, conforme seus ajustes).</li>
        <li>Se o arquivo estiver só na nuvem, baixe-o para o aparelho antes de usar sem internet.</li>
        <li>No SigaBem, escolha o próprio ZIP, não uma pasta descompactada.</li>
        <li>Você pode adicionar o site à Tela de Início pelo Safari. É opcional: não baixa mapas sozinho nem garante armazenamento permanente.</li>
        <li>Confira o mapa dentro do app instalado. Não conte com os dados da aba do Safari.</li>
      </ul>
      <h3>Android</h3>
      <ul>
        <li>O ZIP costuma ficar em Downloads, pelo app Arquivos ou nos Downloads do Chrome.</li>
        <li>Escolha o arquivo no seletor do app. Se estiver num serviço de nuvem, baixe-o para o aparelho primeiro.</li>
        <li>Instalar um atalho pelo menu do navegador é opcional, o menu varia e isso não importa mapas.</li>
      </ul>
      <h3>Windows e macOS</h3>
      <ul>
        <li>O ZIP costuma ficar em Downloads ou na pasta que você escolheu. Selecione o ZIP sem descompactar.</li>
        <li>Cada navegador e perfil guarda seus próprios mapas.</li>
      </ul>

      <h2 id="som">Som e acessibilidade</h2>
      <ul>
        <li>Você pode usar a interface com leitores de tela como VoiceOver (iOS e macOS), TalkBack (Android), NVDA ou Narrador (Windows).</li>
        <li>As gravações tocam só durante a navegação, conforme suas <Link to="/preferencias">Preferências</Link>. Esta página de ajuda não toca áudio.</li>
        <li>Se o áudio não começar sozinho, use o botão de ouvir mostrado na tela do trajeto.</li>
        <li>Confira se o aparelho não está no silencioso e se o volume de mídia está alto.</li>
        <li>O SigaBem não usa GPS: você avança confirmando cada ponto.</li>
        <li>“Somente consulta” significa que aquele trajeto não foi liberado no mapa; não é erro do aparelho. Peça à equipe um mapa de teste adequado. Entrar de novo não resolve.</li>
      </ul>

      <h2 id="anotado">Modo normal e modo anotado</h2>
      <ul>
        <li>O modo normal é o padrão e serve para navegar com os mapas locais. Sempre que o app é reaberto, ele volta ao modo normal.</li>
        <li>O modo anotado depende de uma conta remota e, por isso, não está disponível nesta homologação.</li>
        <li>Envio remoto de anotações: {HOMOLOGATION_MESSAGE}</li>
      </ul>

      <h2 id="problemas">Se algo der errado</h2>
      <ul>
        <li><strong>Mapa incompatível:</strong> atualize o SigaBem ou peça uma versão do mapa compatível.</li>
        <li><strong>Arquivo local inválido:</strong> o mapa anterior continua guardado. Peça à equipe o ZIP original e tente de novo.</li>
        <li><strong>Repositório ou cadastro:</strong> {HOMOLOGATION_MESSAGE}</li>
      </ul>

      <details className="mt-4">
        <summary className="tap cursor-pointer font-bold">Fontes oficiais (abrem sites externos e exigem internet)</summary>
        <p className="text-sm">Consultadas em 05/11/2026.</p>
        <ul>
          {SOURCES.map(s => <li key={s.href}><a href={s.href} target="_blank" rel="noopener noreferrer">{s.label}<span className="sr-only"> (abre site externo)</span></a>. {s.note}</li>)}
        </ul>
      </details>
    </div>
  );
}

