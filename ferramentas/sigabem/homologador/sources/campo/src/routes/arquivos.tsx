import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import { Download, Share2, Loader2, HardDrive, Trash2, RefreshCw, Info } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { EmptyImport } from "@/components/AppShell";
import { useApp } from "@/lib/store";
import { buildExport, canShareFile, downloadBlob, selectForExport, type ExportScope } from "@/lib/exportResults";
import * as db from "@/lib/db";

export const Route = createFileRoute("/arquivos")({
  head: () => ({
    meta: [
      { title: "Arquivos — Gragoatá Campo" },
      { name: "description", content: "Salvar o arquivo de resultados (.zip) e ver o estado offline e o armazenamento." },
      { property: "og:title", content: "Arquivos — Gragoatá Campo" },
      { property: "og:description", content: "Salvar o arquivo de resultados e ver o armazenamento local." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: FilesPage,
});

const fmt = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} kB`);

function FilesPage() {
  const app = useApp();
  const [scopeKey, setScopeKey] = useState("all");
  const [busy, setBusy] = useState(false);
  const [last, setLast] = useState<{ blob: Blob; filename: string } | null>(null);
  const [est, setEst] = useState<{ usage?: number; quota?: number; persisted?: boolean } | null>(null);

  useEffect(() => {
    void (async () => {
      const e = await navigator.storage?.estimate?.().catch(() => undefined);
      const p = await navigator.storage?.persisted?.().catch(() => undefined);
      setEst({ ...(e?.usage !== undefined ? { usage: e.usage } : {}), ...(e?.quota !== undefined ? { quota: e.quota } : {}), ...(p !== undefined ? { persisted: p } : {}) });
    })();
    void app.recheckOffline();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [app.photos.length]);

  const scope: ExportScope = scopeKey === "all" ? { kind: "all" } : { kind: "mission", mission_id: scopeKey };
  const sel = useMemo(() => selectForExport(scope, app.observations, app.photos), [scopeKey, app.observations, app.photos]); // eslint-disable-line react-hooks/exhaustive-deps
  const approx = sel.photos.reduce((s, p) => s + p.size, 0) + JSON.stringify(sel).length;

  async function generate() {
    if (!app.projectId) return;
    setBusy(true);
    try {
      const r = await buildExport(app.projectId, scope, app.observations, app.photos);
      downloadBlob(r.blob, r.filename);
      setLast({ blob: r.blob, filename: r.filename });
      await db.logExport({ package_id: r.manifest.package_id, created_at: r.manifest.created_at, scope: scopeKey, observations: r.counts.observations, photos: r.counts.photos, bytes: r.blob.size });
      await app.refresh();
      toast.success(`Arquivo gerado (${fmt(r.blob.size)}). Leve-o ao computador e confirme a importação lá.`);
    } catch (e) {
      toast.error(`Não foi possível gerar o arquivo: ${e instanceof Error ? e.message : e}`);
    } finally {
      setBusy(false);
    }
  }

  async function share() {
    if (!last) return;
    const f = canShareFile(last.blob, last.filename);
    if (!f) {
      toast.error("Este aparelho não permite compartilhar arquivos ZIP. Use o arquivo baixado.");
      return;
    }
    try {
      await navigator.share({ files: [f], title: "Resultados Gragoatá Campo" });
    } catch {
      /* cancelado */
    }
  }

  async function wipe() {
    if (!confirm("Apagar TODOS os dados deste aparelho (missões, respostas e fotos)? Faça isso só depois de confirmar a importação dos resultados no computador.")) return;
    if (!confirm("Tem certeza? Esta ação não pode ser desfeita.")) return;
    await db.wipeAll();
    app.setMissionId(null);
    await app.refresh();
    toast.success("Dados locais apagados.");
  }

  const off = app.offline;

  return (
    <div className="mx-auto max-w-xl space-y-6 px-4 py-5">
      <section>
        <h1 className="text-2xl font-bold">Arquivos</h1>
        {!app.missions.length ? (
          <EmptyImport title="Nada para exportar ainda" />
        ) : (
          <div className="mt-3 rounded-xl bg-card p-4 shadow-card">
            <label className="block">
              <span className="mb-1 block text-sm font-semibold">O que incluir</span>
              <select value={scopeKey} onChange={(e) => setScopeKey(e.target.value)} className="min-h-12 w-full rounded-lg border-2 border-input bg-card px-3 text-base">
                <option value="all">Todas as missões do operador</option>
                {app.missions.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
              </select>
            </label>
            <p className="mt-3 text-sm">
              <b>{sel.observations.length}</b> registro(s) de validação · <b>{sel.photos.length}</b> foto(s) · cerca de <b>{fmt(approx)}</b>
            </p>
            <Button variant="field" size="xl" className="mt-3 w-full" disabled={busy || (!sel.observations.length && !sel.photos.length)} onClick={generate}>
              {busy ? <Loader2 className="animate-spin" /> : <Download />} Salvar arquivo de resultados
            </Button>
            {last && (
              <Button variant="outline" size="tap" className="mt-2 w-full" onClick={share}><Share2 /> Compartilhar o último arquivo</Button>
            )}
            <p className="mt-3 flex gap-2 text-xs text-muted-foreground">
              <Info className="size-4 shrink-0" aria-hidden />
              O arquivo é gerado neste celular e nada é enviado pela internet. Baixar não significa que o computador recebeu: os dados continuam aqui até você apagá-los. Pode exportar de novo quando quiser — os identificadores dos registros se mantêm. Limites: 32 MB por foto (exigência do computador) e até 200 MB por arquivo ZIP no celular; para muitas fotos, exporte por missão.
            </p>
            {app.exports.length > 0 && (
              <details className="mt-3 text-sm">
                <summary className="cursor-pointer font-semibold">Arquivos gerados ({app.exports.length})</summary>
                <ul className="mt-2 space-y-1">
                  {[...app.exports].sort((a, b) => b.created_at.localeCompare(a.created_at)).map((e) => (
                    <li key={e.package_id} className="text-muted-foreground">{new Date(e.created_at).toLocaleString("pt-BR")} · {e.observations} reg. · {e.photos} fotos · {fmt(e.bytes)}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        )}
      </section>

      <section className="rounded-xl bg-card p-4 shadow-card">
        <h2 className="flex items-center gap-2 text-lg font-bold"><HardDrive className="size-5" aria-hidden /> Aparelho e modo offline</h2>
        <p className="mt-2 text-sm">
          {off.status === "ready" && "Pronto para uso offline: o app e todos os arquivos necessários estão guardados."}
          {off.status === "installing" && "Ainda preparando o uso offline. Mantenha a internet até aparecer “Pronto offline”."}
          {off.status === "disabled" && "Uso offline desativado nesta janela de pré-visualização/edição. Funciona no app publicado e instalado."}
          {off.status === "unsupported" && "Este navegador não suporta uso offline."}
          {off.status === "error" && `Erro ao preparar uso offline: ${off.message}`}
        </p>
        {(off.status === "installing" || off.status === "error") && (
          <Button variant="outline" size="tap" className="mt-2" onClick={() => void app.recheckOffline()}><RefreshCw /> Verificar de novo</Button>
        )}
        {est && (
          <p className="mt-2 text-sm text-muted-foreground">
            Uso: {est.usage !== undefined ? fmt(est.usage) : "?"} de {est.quota !== undefined ? fmt(est.quota) : "?"} ·{" "}
            {est.persisted ? "armazenamento protegido contra limpeza automática" : "armazenamento NÃO protegido — o navegador pode limpar se faltar espaço; exporte com frequência"}
          </p>
        )}
        <h3 className="mt-4 font-semibold">Limitações dos sensores</h3>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          <li>A bússola do celular indica norte magnético e sofre interferência de metal, carros e estruturas; calibre movendo o aparelho em “8”.</li>
          <li>O rumo é calculado pelo eixo da câmera traseira, considerando a inclinação; com a câmera apontando para o chão ou o céu a leitura é descartada.</li>
          <li>Alguns aparelhos/navegadores não fornecem rumo absoluto; nesses casos o rumo é definido no mapa (norte verdadeiro) ou fica “desconhecido”.</li>
          <li>O GPS em áreas com prédios ou árvores pode errar dezenas de metros; o círculo azul mostra a precisão informada.</li>
        </ul>
        {app.packages.length > 0 && (
          <p className="mt-4 text-xs text-muted-foreground">Pacotes importados: {app.packages.map((p) => `${p.package_id.slice(0, 8)} (${new Date(p.imported_at).toLocaleDateString("pt-BR")})`).join(", ")}</p>
        )}
        <Button variant="destructive" size="tap" className="mt-4 w-full" onClick={wipe}><Trash2 /> Apagar dados deste aparelho</Button>
      </section>
    </div>
  );
}
