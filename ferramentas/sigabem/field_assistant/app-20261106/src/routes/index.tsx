import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { FileUp, Loader2, ChevronRight, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { useApp } from "@/lib/store";
import { parseMissionPackage, PackageError } from "@/lib/contract";
import { importPackage } from "@/lib/db";
import { validationProgress, photoProgress } from "@/lib/progress";
import { detectEnvelope, parsePackage } from "@/lib/tactile/contract";
import { importParsed, all, type Snapshot } from "@/lib/tactile/db";
import { parseWalking, type WalkingPackage } from "@/lib/walking/contract";
import { importWalking } from "@/lib/walking/store";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Missões — Gragoatá Campo" },
      { name: "description", content: "Suas missões de campo de acessibilidade da UFF, com progresso de validação e de fotos." },
      { property: "og:title", content: "Missões — Gragoatá Campo" },
      { property: "og:description", content: "Suas missões de campo de acessibilidade da UFF." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: MissionsPage,
});

const MODE_LABEL = { validate: "Validar segmentos", photos: "Fotografar", both: "Validar e fotografar" } as const;

function MissionsPage() {
  const app = useApp();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [tactile, setTactile] = useState<Snapshot[]>([]);
  const [walkingPreview,setWalkingPreview]=useState<WalkingPackage>();
  const cancel = useRef<AbortController | null>(null);
  useEffect(() => { void all<Snapshot>("snapshots").then(setTactile).catch(() => {}); }, []);

  async function onFile(f: File) {
    setBusy(true);
    setErr(null);
    try {
      const bytes = new Uint8Array(await f.arrayBuffer());
      cancel.current?.signal.throwIfAborted();
      if(detectEnvelope(bytes).manifest['module_id']==="walking"){
        const parsed=await parseWalking(bytes);cancel.current?.signal.throwIfAborted();setWalkingPreview(parsed);return;
      }
      if (detectEnvelope(bytes).manifest['schema_version'] === 2) {
        const parsed = await parsePackage(bytes, cancel.current?.signal);
        const count = await importParsed(parsed, "local", cancel.current?.signal);
        setTactile(await all<Snapshot>("snapshots"));
        toast.success(`${count} missões táteis importadas. Abra Vistoria de caminho tátil.`);
        return;
      }
      const parsed = await parseMissionPackage(bytes);
      const r = await importPackage(parsed);
      await navigator.storage?.persist?.().catch(() => false);
      await app.refresh();
      toast.success(`Pacote importado: ${r.added} nova(s), ${r.unchanged} já existente(s) idêntica(s). Coletas existentes preservadas.`);
    } catch (e) {
      setErr(e instanceof PackageError || e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  const importer = (
    <>
      <input ref={input} multiple type="file" accept=".zip,application/zip" className="sr-only" aria-label="Arquivo do pacote de missões" onChange={(e) => { const files = Array.from(e.target.files ?? []); cancel.current = new AbortController(); void (async () => { for (const f of files) { if (cancel.current?.signal.aborted) break; await onFile(f); } })(); }} />
      <Button variant="field" size="xl" className="w-full" disabled={busy} onClick={() => input.current?.click()}>
        {busy ? <Loader2 className="animate-spin" /> : <FileUp />}
        {busy ? "Verificando pacote…" : app.missions.length ? "Importar outro pacote" : "Importar pacote de missões"}
      </Button>
      {busy && <Button variant="outline" size="tap" className="mt-2 w-full" onClick={() => cancel.current?.abort()}>Cancelar importação</Button>}
      {walkingPreview && <section className="mt-3 space-y-3 border border-border p-3 rounded-lg" aria-label="Prévia Caminhada"><h2 className="font-bold">Conferir pacote Caminhada</h2><p>{walkingPreview.manifest.kind==="missions" ? "Missões":"Retornos"} · {walkingPreview.missions.length} missão(ões) · {walkingPreview.executions.length} execução(ões)</p><ul>{walkingPreview.missions.map(m=><li key={m.id}>{m.title} · {m.submode==="accessible_path" ? "Caminho acessível":"Circulação geral"} · {m.planned.waypoints.length} objetivos</li>)}</ul><p>Prévia verificada; nada gravado ainda.</p><Button variant="field" size="tap" disabled={busy} onClick={()=>{setBusy(true);void importWalking(walkingPreview).then(()=>{toast.success("Pacote Caminhada guardado localmente.");setWalkingPreview(undefined);}).catch(e=>setErr(String(e))).finally(()=>setBusy(false));}}>Confirmar importação Caminhada</Button><Button variant="outline" size="tap" disabled={busy} onClick={()=>setWalkingPreview(undefined)}>Cancelar prévia</Button></section>}
      <Button asChild variant="outline" size="tap" className="mt-3 w-full"><Link to="/caminhada">Caminhada</Link></Button>
      <div className="mt-3 grid gap-2"><Button asChild variant="outline" size="tap" className="whitespace-normal"><Link to="/vistoria">Vistoria de caminho tátil{tactile.length ? ` (${tactile.length})` : ""}</Link></Button><Button asChild variant="outline" size="tap"><Link to="/repositorio">Baixar do repositório</Link></Button></div>
      {err && (
        <div role="alert" className="mt-3 rounded-lg border-2 border-destructive bg-card p-3 text-sm">
          <p className="font-semibold text-destructive">Pacote não importado — nada foi alterado.</p>
          <p className="mt-1">{err}</p>
        </div>
      )}
    </>
  );

  if (!app.loaded) return <p className="p-6 text-muted-foreground">Abrindo dados locais…</p>;

  if (!app.missions.length)
    return (
      <div className="mx-auto max-w-md px-6 py-10">
        <div className="rounded-2xl bg-hero p-6 text-primary-foreground shadow-card">
          <h1 className="text-2xl font-bold">Assistente de Campo</h1>
          <p className="mt-2 opacity-90">
            Para começar, importe o pacote de missões (.zip) preparado para você. Tudo fica guardado só neste celular, sem internet.
          </p>
        </div>
        <div className="mt-6">{importer}</div>
        <p className="mt-4 flex items-start gap-2 text-sm text-muted-foreground">
          <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />O pacote é conferido (formato, hashes SHA-256 e referências) antes de qualquer gravação.
        </p>
        {app.error && <p role="alert" className="mt-4 text-destructive">Erro no armazenamento local: {app.error}</p>}
      </div>
    );

  return (
    <div className="mx-auto max-w-xl px-4 py-5">
      <h1 className="text-2xl font-bold">Minhas missões</h1>
      <p className="text-sm text-muted-foreground">Projeto {app.projectId} · {app.missions.length} missão(ões)</p>
      <ul className="mt-4 space-y-3">
        {app.missions.map((m) => {
          const v = validationProgress(m, app.observations);
          const p = photoProgress(m, app.photos, app.reviews);
          const showV = m.mode !== "photos";
          const showP = m.mode !== "validate";
          const sel = app.missionId === m.id;
          return (
            <li key={m.id} className={`rounded-xl border-2 bg-card p-4 shadow-card ${sel ? "border-primary" : "border-transparent"}`}>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{m.campaign_name}</p>
              <h2 className="text-lg font-bold leading-snug">{m.title}</h2>
              <p className="mt-1 inline-block rounded-full bg-secondary px-2.5 py-0.5 text-xs font-semibold">{MODE_LABEL[m.mode]}</p>
              {m.instructions && <p className="mt-2 whitespace-pre-line text-sm">{m.instructions}</p>}
              {showV && (
                <div className="mt-3">
                  <div className="flex justify-between text-sm"><span>Segmentos totalmente verificados</span><span className="font-semibold">{v.verified}/{v.total}</span></div>
                  <Progress value={v.total ? (v.verified / v.total) * 100 : 0} aria-label="Segmentos totalmente verificados" />
                  <p className="mt-1 text-xs text-muted-foreground">
                    {v.recorded} com coleta registrada{v.recorded > v.verified ? ` · ${v.recorded - v.verified} parcial(is) ou com “não sei”` : ""}
                  </p>
                </div>
              )}
              {showP && (
                <div className="mt-3">
                  <div className="flex justify-between text-sm">
                    <span>Cobertura de fotos (rumos)</span>
                    <span className="font-semibold">{p.done}/{p.total}{p.review ? ` · ${p.review} p/ revisar` : ""}</span>
                  </div>
                  <Progress value={p.total ? (p.done / p.total) * 100 : 0} aria-label="Cobertura de fotos" />
                </div>
              )}
              <Button asChild variant="field" size="tap" className="mt-4 w-full" onClick={() => app.setMissionId(m.id)}>
                <Link to="/coleta">
                  {sel ? "Continuar coleta" : "Abrir missão"} <ChevronRight />
                </Link>
              </Button>
            </li>
          );
        })}
      </ul>
      <div className="mt-8">{importer}</div>
    </div>
  );
}

