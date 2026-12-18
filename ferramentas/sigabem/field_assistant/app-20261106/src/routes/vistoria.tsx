import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { ExecutionPanel } from "@/components/tactile/ExecutionPanel";
import { Execution3Panel } from "@/components/tactile/Execution3Panel";
import * as db from "@/lib/tactile/db";
import { AppVersion } from "@/components/AppVersion";
import { ExecutionList } from "@/components/tactile/ExecutionList";
import { newestExecutions } from "@/lib/tactile/execution-presentation";
import { useScreenTop } from "@/lib/screen-top";
export const Route = createFileRoute("/vistoria")({
  head: () => ({
    meta: [
      { title: "Vistoria de caminho tátil — Assistente de Campo" },
      {
        name: "description",
        content: "Missões táteis offline por segmento, câmera local e retorno por execução.",
      },
      { property: "og:title", content: "Vistoria de caminho tátil — Assistente de Campo" },
      {
        property: "og:description",
        content: "Coleta tátil local com missões independentes e evidências preservadas.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Vistoria,
});
function Vistoria() {
  const [snapshots, setSnapshots] = useState<db.Snapshot[]>([]),
    [works, setWorks] = useState<db.Work[]>([]),
    [selected, setSelected] = useState<string | null>(null),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  async function refresh() {
    setSnapshots(await db.all("snapshots"));
    setWorks(await db.all("executions"));
  }
  useEffect(() => {
    void refresh().catch((e) => setErr(String(e)));
  }, []);
  const work = works.find((w) => w.id === selected),
    snapshot = snapshots.find((s) => s.key === work?.snapshot_key);
  useScreenTop(work && snapshot ? `execution:${work.id}` : "execution-list");
  async function start(s: db.Snapshot, id: string, supersedes_id?: string) {
    setBusy(true);
    try {
      const w = await db.start(s, id, supersedes_id);
      await refresh();
      setSelected(w.id);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  if (work && snapshot) return snapshot.manifest.module_version === 3 ? <Execution3Panel key={work.id} snapshot={snapshot} initial={work} onChange={refresh} onBack={() => setSelected(null)} /> : <ExecutionPanel key={work.id} snapshot={snapshot} initial={work} onChange={refresh} onBack={() => setSelected(null)} />;
  return (
    <div className="mx-auto max-w-xl px-4 py-5">
      <Button asChild variant="ghost" size="tap"><Link to="/">Voltar às missões</Link></Button>
      <h1 className="text-2xl font-bold">Vistoria de caminho tátil</h1>
      {err && (
        <p role="alert" className="mt-3 text-destructive">
          {err}
        </p>
      )}
      {!snapshots.length ? (
        <div className="mt-4 space-y-3">
          <p>Nenhum pacote tátil importado.</p>
          <Button asChild variant="field" size="xl">
            <Link to="/">Importar pacote de missões</Link>
          </Button>
        </div>
      ) : (
        <>
          <p className="mt-1 text-sm text-muted-foreground">
            {snapshots.length} versões de missão · {works.length} execuções locais
          </p>
          {work && snapshot ? (
            <>
              <Button
                variant="outline"
                size="tap"
                className="mt-3"
                onClick={() => setSelected(null)}
              >
                Todas as missões
              </Button>
              <ExecutionPanel key={work.id} snapshot={snapshot} initial={work} onChange={refresh} />
            </>
          ) : (
            <ul className="mt-4 space-y-3">
              {snapshots.map((s) => (
                <li key={s.key} className="rounded-lg border border-border bg-card p-4">
                  <h2 className="font-bold">{s.mission.title}</h2>
                  <p className="text-sm">
                    Agente de campo: {s.mission.operator.name} · revisão{" "}
                    {String(s.mission.revision)}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {s.source === "repository" ? "Repositório" : "Arquivo local"} · perfil tátil{" "}
                    {s.manifest.module_version} · {new Date(s.imported_at).toLocaleString("pt-BR")}
                  </p>
                  {s.mission.campaign && (
                    <p className="text-sm">Grupo de missões (opcional): {s.mission.campaign}</p>
                  )}
                  {s.manifest.module_version === 2 && (
                    <p className="mt-2 text-xs text-warning-foreground">
                      Perfil 2: integração no Vistoria Tátil depende da atualização coordenada do
                      módulo local.
                    </p>
                  )}
                  {(s.manifest.module_version === 3 ? s.mission.segments.slice(0, 1) : s.mission.segments).map((seg) => {
                    const ws = newestExecutions(works.filter(
                      (w) => w.snapshot_key === s.key && w.execution.segment_id === seg.id,
                    ));
                    return (
                      <div key={seg.id} className="mt-3 border-t border-border pt-3">
                        <p className="text-sm font-semibold">
                          {s.manifest.module_version === 3 ? `${s.mission["capture_mode"] === "express" ? "Expresso" : "Completo"} · ${s.mission.segments.length} segmento(s) ordenados` : `Segmento ${seg.number} · ${s.mission.contexts[seg.id]?.direction ?? "A-B"}`}
                        </p>
                        <ExecutionList works={ws} segment={seg.number} disabled={busy} onOpen={setSelected} onDelete={async id => {
                          setBusy(true);
                          try { await db.deleteExecution(id); await refresh(); }
                          finally { setBusy(false); }
                        }} />
                        <Button
                          variant="field"
                          size="tap"
                          className="mt-2 w-full"
                          disabled={busy}
                          onClick={() =>
                            void start(s, seg.id, ws[0]?.id)
                          }
                        >
                          {ws.length ? "Nova coleta (preserva anterior)" : "Iniciar missão"}
                        </Button>
                      </div>
                    );
                  })}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <footer className="mt-8 text-center text-muted-foreground"><AppVersion /></footer>
    </div>
  );
}

