import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { Download, LogOut, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { importParsed } from "@/lib/tactile/db";
import type { Parsed } from "@/lib/tactile/contract";
import { Repository, repositoryConfig, type Release } from "@/lib/tactile/repository";
export const Route = createFileRoute("/repositorio")({
  head: () => ({
    meta: [
      { title: "Repositório de missões — Assistente de Campo" },
      {
        name: "description",
        content: "Distribuição autorizada de missões, separada das evidências locais.",
      },
      { property: "og:title", content: "Repositório de missões — Assistente de Campo" },
      {
        property: "og:description",
        content: "Disponibilidade e download de pacotes de missões por projeto e equipe.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: RepositoryPage,
});
function RepositoryPage() {
  const repo = useRef(new Repository()),
    abort = useRef<AbortController | null>(null);
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [signed, setSigned] = useState(false),
    [releases, setReleases] = useState<Release[]>([]),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false),
    [progress, setProgress] = useState(0),
    [preview, setPreview] = useState<Parsed | null>(null);
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    } finally {
      setSigned(!!repo.current.session);
      setBusy(false);
      setPassword("");
    }
  }
  useEffect(() => {
    if (repositoryConfig.enabled)
      void run(async () => {
        await repo.current.restore();
        setSigned(!!repo.current.session);
        if (repo.current.session) setReleases(await repo.current.list());
      });
    return () => abort.current?.abort();
  }, []);
  return (
    <div className="mx-auto max-w-xl space-y-4 px-4 py-5">
      <h1 className="text-2xl font-bold">Repositório de missões</h1>
      {!repositoryConfig.enabled ? (
        <>
          <p role="status" className="rounded-lg border border-border bg-secondary p-4">
            Indisponível: a infraestrutura de distribuição de missões ainda não foi instalada.
            Nenhuma conexão ou envio de coleta está ativo.
          </p>
          <Button asChild variant="field" size="xl" className="w-full">
            <Link to="/">Importar pacote de missões local</Link>
          </Button>
        </>
      ) : (
        <>
          {!signed ? (
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  await repo.current.signIn(email, password);
                  setSigned(true);
                  setReleases(await repo.current.list());
                });
              }}
            >
              <label className="block">
                E-mail confirmado
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-input bg-card px-3"
                />
              </label>
              <label className="block">
                Senha
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-input bg-card px-3"
                />
              </label>
              <Button variant="field" size="tap" disabled={busy}>
                Entrar no repositório
              </Button>
            </form>
          ) : (
            <>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="tap"
                  disabled={busy}
                  onClick={() => void run(async () => setReleases(await repo.current.list()))}
                >
                  <RefreshCw />
                  Atualizar
                </Button>
                <Button
                  variant="outline"
                  size="tap"
                  onClick={() =>
                    void run(async () => {
                      await repo.current.logout();
                      setSigned(false);
                      setReleases([]);
                      setMessage("Sessão encerrada. Missões e resultados offline preservados.");
                    })
                  }
                >
                  <LogOut />
                  Sair
                </Button>
              </div>
              {!releases.length && <p>Nenhuma missão publicada para este projeto/equipe.</p>}
              <ul className="space-y-3">
                {releases.map((r) => (
                  <li key={r.package_id} className="rounded-lg border border-border p-4">
                    <h2 className="font-bold">{r.title}</h2>
                    <p className="text-sm">
                      {r.mission_count} missões · {(r.bytes / 1048576).toFixed(1)} MiB
                    </p>
                    <Button
                      variant="field"
                      size="tap"
                      disabled={busy}
                      onClick={() => {
                        abort.current = new AbortController();
                        void run(async () => {
                          const parsed = await repo.current.download(
                            r,
                            abort.current?.signal ?? new AbortController().signal,
                            (n, t) => setProgress((n / t) * 100),
                          );
                          setPreview(parsed);
                          setMessage("Pacote verificado; confirme a importação local.");
                        });
                      }}
                    >
                      <Download />
                      Baixar pacote de missões
                    </Button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
      {preview && (
        <section className="space-y-3 border-y border-border py-4">
          <h2 className="font-bold">Confirmar importação</h2>
          <p>
            {preview.missions.length} missões · {preview.manifest.project_id}
          </p>
          <p>{preview.missions[0]?.operator.name}</p>
          <Button
            variant="field"
            size="tap"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                const count = await importParsed(preview, "repository");
                setPreview(null);
                setMessage(`${count} missões importadas e disponíveis offline.`);
              })
            }
          >
            Confirmar importação local
          </Button>
          <Button variant="outline" size="tap" onClick={() => setPreview(null)}>
            Cancelar
          </Button>
        </section>
      )}
      {busy && (
        <>
          <progress
            aria-label="Progresso de download"
            value={progress}
            max="100"
            className="w-full"
          />
          <Button variant="outline" size="tap" onClick={() => abort.current?.abort()}>
            Cancelar download
          </Button>
        </>
      )}
      {message && <p role="status">{message}</p>}
      <p className="text-sm text-muted-foreground">
        A conta autoriza somente distribuição. Agentes, IDs e revisões são os da missão; coleta,
        vídeo e GPS ficam no aparelho.
      </p>
    </div>
  );
}

