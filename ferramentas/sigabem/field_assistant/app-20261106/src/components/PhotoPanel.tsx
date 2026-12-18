import { useEffect, useMemo, useRef, useState } from "react";
import { Camera, Check, Compass, Crosshair, ImageUp, Navigation, RotateCcw, X, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LazyMap } from "@/components/LazyMap";
import type { DirectionSource, NorthReference, PhotoTarget } from "@/lib/contract";
import { extForMime, LIMITS } from "@/lib/contract";
import * as db from "@/lib/db";
import type { MapAssets, StoredMission, StoredPhoto } from "@/lib/db";
import { useApp } from "@/lib/store";
import { useCompass, useGps } from "@/lib/sensors";
import { bearing, dirLabel, dirShort, angDiff, DIRECTION_TOLERANCE_DEG } from "@/lib/geo";
import { directionStatus } from "@/lib/progress";
import { cn } from "@/lib/utils";

type Shot = {
  blob: Blob;
  gps: { lon: number; lat: number; accuracy: number | null } | null;
  heading: { deg: number; north: NorthReference } | null;
  headingIssue: string | null;
  /** Hora do disparo (câmera). Arquivo importado: null — o usuário informa. */
  at: string | null;
  kind: "camera" | "file";
};

export function PhotoPanel({ mission, assets }: { mission: StoredMission; assets: MapAssets | null }) {
  const app = useApp();
  const [targetId, setTargetId] = useState<string | null>(mission.photo_targets[0]?.id ?? null);
  const [reqDir, setReqDir] = useState<number | null>(null);
  const [shot, setShot] = useState<Shot | null>(null);
  const target = mission.photo_targets.find((t) => t.id === targetId) ?? null;
  const photos = app.photos.filter((p) => p.mission_id === mission.id);

  if (!mission.photo_targets.length) return <p className="p-4">Esta missão não define alvos de foto.</p>;

  if (target && reqDir !== null && shot)
    return (
      <ReviewShot
        mission={mission}
        assets={assets}
        target={target}
        reqDir={reqDir}
        shot={shot}
        onCancel={() => setShot(null)}
        onSaved={() => {
          setShot(null);
          setReqDir(null);
        }}
      />
    );

  if (target && reqDir !== null)
    return <CaptureView target={target} reqDir={reqDir} onShot={setShot} onCancel={() => setReqDir(null)} />;

  return (
    <div>
      <div className="h-56 overflow-hidden rounded-xl border border-border">
        <LazyMap assets={assets} mission={mission} selectedTargetId={targetId} onTargetClick={setTargetId}
          photoPoints={photos.filter((p) => p.target_id === targetId).map((p) => ({ lon: p.longitude, lat: p.latitude, dir: p.direction_deg }))} />
      </div>
      <label className="mt-3 block">
        <span className="mb-1 block text-sm font-semibold">Alvo de foto</span>
        <select value={targetId ?? ""} onChange={(e) => setTargetId(e.target.value)} className="min-h-12 w-full rounded-lg border-2 border-input bg-card px-3 text-base">
          {mission.photo_targets.map((t) => {
            const covered = t.directions.filter((d) => directionStatus(t, d, photos, app.reviews) === "covered").length;
            return <option key={t.id} value={t.id}>{t.label || t.id} — {covered}/{t.directions.length} rumos</option>;
          })}
        </select>
      </label>
      {target && (
        <>
          <p className="mt-4 text-base font-bold">Escolha o rumo a fotografar</p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {target.directions.map((d) => {
              const s = directionStatus(target, d, photos, app.reviews);
              return (
                <Button key={d} variant={s === "covered" ? "success" : "choice"} size="xl" className="justify-center" onClick={() => setReqDir(d)}>
                  <Navigation style={{ transform: `rotate(${d}deg)` }} aria-hidden />
                  <span>{dirLabel(d)}</span>
                  <span className="text-xs font-normal">{s === "covered" ? "feita" : s === "review" ? "revisar" : "falta"}</span>
                </Button>
              );
            })}
          </div>
          <TargetPhotos target={target} photos={photos.filter((p) => p.target_id === target.id)} />
        </>
      )}
    </div>
  );
}

function TargetPhotos({ target, photos }: { target: PhotoTarget; photos: StoredPhoto[] }) {
  const app = useApp();
  if (!photos.length) return null;
  return (
    <div className="mt-5">
      <p className="text-base font-bold">Fotos deste alvo ({photos.length})</p>
      <ul className="mt-2 space-y-2">
        {photos.map((p) => {
          const rv = app.reviews.get(p.id);
          const within = p.north_reference === "true" && p.direction_deg !== null && p.requested_direction !== null && angDiff(p.direction_deg, p.requested_direction) <= DIRECTION_TOLERANCE_DEG;
          return (
            <li key={p.id} className="flex items-center gap-3 rounded-lg bg-card p-2 text-sm shadow-card">
              <Thumb id={p.id} />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">Pedido: {p.requested_direction !== null ? dirLabel(p.requested_direction) : "—"}</p>
                <p className="text-muted-foreground">
                  Rumo: {p.direction_deg !== null ? `${Math.round(p.direction_deg)}° (${p.direction_source === "sensor" ? "sensor" : "manual"})` : "desconhecido"} · {p.position_source === "gps" ? `GPS ±${Math.round(p.accuracy_m ?? 0)} m` : "posição manual"}
                </p>
                <p className={cn("text-xs font-semibold", rv === "rejected" ? "text-destructive" : rv === "accepted" || within ? "text-success" : "text-warning-foreground")}>
                  {rv === "rejected" ? "Descartada da cobertura" : rv === "accepted" ? "Aceita na revisão" : within ? "Dentro da tolerância (norte verdadeiro)" : p.north_reference === "magnetic" ? "Rumo magnético — revise ou ajuste" : "Precisa de revisão humana"}
                </p>
              </div>
              <div className="flex flex-col gap-1">
                <Button size="sm" variant="outline" aria-label="Aceitar para cobertura" onClick={async () => { await db.setReview({ photo_id: p.id, status: "accepted", at: new Date().toISOString() }); await app.refresh(); }}><Check /></Button>
                <Button size="sm" variant="outline" aria-label="Não contar na cobertura" onClick={async () => { await db.setReview({ photo_id: p.id, status: "rejected", at: new Date().toISOString() }); await app.refresh(); }}><X /></Button>
              </div>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-muted-foreground">Revisão local: só muda a contagem de cobertura deste aparelho. Todas as fotos continuam no arquivo de resultados.</p>
    </div>
  );
}

function Thumb({ id }: { id: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let u: string | null = null;
    void db.getPhotoBlob(id).then((b) => b && setUrl((u = URL.createObjectURL(b))));
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [id]);
  return url ? <img src={url} alt="" className="size-16 rounded object-cover" /> : <div className="size-16 rounded bg-muted" />;
}

function CaptureView({ target, reqDir, onShot, onCancel }: { target: PhotoTarget; reqDir: number; onShot: (s: Shot) => void; onCancel: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const fileIn = useRef<HTMLInputElement>(null);
  const [camErr, setCamErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const gps = useGps(true);
  const compass = useCompass(true);

  useEffect(() => {
    let stream: MediaStream | null = null;
    (async () => {
      try {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error("Câmera indisponível no navegador.");
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1440 } }, audio: false });
        if (video.current) {
          video.current.srcObject = stream;
          await video.current.play();
        }
      } catch (e) {
        setCamErr(e instanceof Error && e.name === "NotAllowedError" ? "Permissão de câmera negada." : "Não foi possível abrir a câmera.");
      }
    })();
    return () => stream?.getTracks().forEach((t) => t.stop());
  }, []);

  function sample(): Pick<Shot, "gps" | "heading" | "headingIssue"> {
    const now = Date.now();
    const g = gps.latest.current;
    const h = compass.latest.current;
    const gpsOk = g && now - g.at < 15000;
    let heading: Shot["heading"] = null;
    let issue: string | null = null;
    if (!h) issue = compass.status === "denied" ? "Permissão da bússola negada." : compass.needsPermission ? "Bússola não autorizada." : "Sem leitura de bússola absoluta neste aparelho.";
    else if (now - h.at > 1500) issue = "Leitura da bússola desatualizada.";
    else if (!h.reliable) issue = h.reason ?? "Rumo não confiável.";
    else heading = { deg: h.heading, north: h.north };
    return { gps: gpsOk ? { lon: g.lon, lat: g.lat, accuracy: g.accuracy } : null, heading, headingIssue: issue };
  }

  async function shoot() {
    const v = video.current;
    if (!v || !v.videoWidth) return;
    const s = sample(); // amostra no instante do disparo
    const at = new Date().toISOString();
    setBusy(true);
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d")!.drawImage(v, 0, 0);
    c.toBlob((b) => {
      setBusy(false);
      if (!b) {
        toast.error("Falha ao capturar a imagem.");
        return;
      }
      onShot({ blob: b, at, kind: "camera", ...s });
    }, "image/jpeg", 0.9);
  }

  function onFile(f: File) {
    // Foto existente: GPS, bússola e hora atuais NÃO descrevem o momento da foto. Nada é atribuído automaticamente.
    if (f.size > LIMITS.maxPhotoBytes) {
      toast.error(`Foto com ${(f.size / 1e6).toFixed(1)} MB: o limite é 32 MB por foto.`);
      return;
    }
    onShot({ blob: f, at: null, kind: "file", gps: null, heading: null, headingIssue: "Foto importada: informe no mapa o rumo (ou deixe desconhecido)." });
  }

  const h = compass.reading;
  const diff = h ? angDiff(h.heading, reqDir) : null;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-lg font-bold">{target.label || target.id} · {dirLabel(reqDir)}</p>
        <Button variant="ghost" size="tap" onClick={onCancel}><X /> Voltar</Button>
      </div>
      <div className="relative overflow-hidden rounded-xl bg-nav">
        <video ref={video} playsInline muted className="aspect-[3/4] w-full object-cover" />
        {camErr && <p className="absolute inset-0 flex items-center justify-center p-6 text-center text-nav-foreground">{camErr} Use “Importar foto”.</p>}
        <div className="absolute inset-x-2 top-2 rounded-lg bg-card/90 p-2 text-sm">
          <p>
            <Compass className="mr-1 inline size-4" aria-hidden />
            {h ? `Câmera: ${Math.round(h.heading)}° (${dirShort(Math.round(h.heading / 90) * 90 % 360)})` : "Bússola: sem leitura"}
            {diff !== null && <b className={cn("ml-2", diff <= DIRECTION_TOLERANCE_DEG ? "text-success" : "text-destructive")}>{diff <= DIRECTION_TOLERANCE_DEG ? "na direção" : `gire ${Math.round(diff)}°`}</b>}
          </p>
          {h && !h.reliable && <p className="text-xs text-destructive">{h.reason}</p>}
          <p className="text-xs">{gps.fix ? `GPS ±${Math.round(gps.fix.accuracy ?? 0)} m` : gps.error ?? "Aguardando GPS…"}</p>
        </div>
      </div>
      {compass.needsPermission && (
        <Button variant="outline" size="tap" className="w-full" onClick={compass.requestPermission}><Compass /> Permitir bússola</Button>
      )}
      {compass.status === "no-absolute" && <p className="text-sm text-muted-foreground">Este aparelho não fornece rumo absoluto. Você definirá o rumo no mapa após a foto.</p>}
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <Button variant="field" size="xl" disabled={!!camErr || busy} onClick={shoot}><Camera /> Fotografar</Button>
        <Button variant="outline" size="xl" onClick={() => fileIn.current?.click()} aria-label="Importar foto da câmera do sistema"><ImageUp /></Button>
      </div>
      <p className="text-xs text-muted-foreground">Limite: 32 MB por foto. Fotos importadas da galeria exigem confirmar no mapa a posição, o rumo e a data/hora em que foram tiradas.</p>
      <input ref={fileIn} type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="sr-only" onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} />
    </div>
  );
}

function toLocalInput(d: Date) {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function ReviewShot({ mission, assets, target, reqDir, shot, onCancel, onSaved }: {
  mission: StoredMission; assets: MapAssets | null; target: PhotoTarget; reqDir: number; shot: Shot; onCancel: () => void; onSaved: () => void;
}) {
  const app = useApp();
  const isFile = shot.kind === "file";
  const [pos, setPos] = useState(shot.gps);
  const [posSource, setPosSource] = useState<"gps" | "manual">(shot.gps ? "gps" : "manual");
  const [posConfirmed, setPosConfirmed] = useState(!!shot.gps);
  // Sensor: azimute magnético. Os rumos pedidos são verdadeiros → precisa ajuste no mapa para contar automaticamente.
  const [dir, setDir] = useState<number | null>(shot.heading?.deg ?? null);
  const [dirSource, setDirSource] = useState<DirectionSource>(shot.heading ? "sensor" : "unknown");
  const [north, setNorth] = useState<NorthReference>(shot.heading?.north ?? "unknown");
  const [tool, setTool] = useState<"none" | "pos" | "dir">(shot.gps ? (shot.heading ? "none" : "dir") : "pos");
  const [caption, setCaption] = useState("");
  const [segIds, setSegIds] = useState<string[]>(target.segment_ids);
  const [saving, setSaving] = useState(false);
  const [when, setWhen] = useState(""); // datetime-local
  const [approx, setApprox] = useState(false);
  const [approxNote, setApproxNote] = useState("");
  const url = useMemo(() => URL.createObjectURL(shot.blob), [shot.blob]);
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  const tooBig = shot.blob.size > LIMITS.maxPhotoBytes;

  function onMapClick(ll: [number, number]) {
    if (tool === "pos") {
      setPos({ lon: ll[0], lat: ll[1], accuracy: null });
      setPosSource("manual");
      setPosConfirmed(true);
      setTool(dir === null || north !== "true" ? "dir" : "none");
    } else if (tool === "dir" && pos) {
      setDir(bearing([pos.lon, pos.lat], ll));
      setDirSource("manual");
      setNorth("true"); // norte do mapa (WGS84) = norte verdadeiro
      setTool("none");
    }
  }

  const whenValid = !isFile || (when !== "" && !Number.isNaN(new Date(when).getTime()) && new Date(when).getTime() <= Date.now() + 60_000);
  const canSave = !!pos && posConfirmed && whenValid && !tooBig && !saving && segIds.length > 0;

  async function save() {
    if (!pos || !canSave) return;
    setSaving(true);
    const id = crypto.randomUUID();
    const mime = ["image/jpeg", "image/png", "image/webp"].includes(shot.blob.type) ? shot.blob.type : "image/jpeg";
    const capturedAt = isFile ? new Date(when).toISOString() : shot.at!;
    const meta = isFile
      ? approx
        ? `[metadata: data/hora APROXIMADA informada pelo operador${approxNote.trim() ? ` — ${approxNote.trim()}` : ""}; foto importada da galeria]`
        : "[metadata: data/hora informada pelo operador; foto importada da galeria]"
      : "";
    const rec: StoredPhoto = {
      id,
      mission_id: mission.id,
      operator_id: mission.operator.id,
      segment_ids: segIds,
      target_id: target.id,
      file: `photos/${id}.${extForMime(mime)}`,
      longitude: pos.lon,
      latitude: pos.lat,
      accuracy_m: posSource === "gps" ? pos.accuracy : null,
      direction_deg: dir === null ? null : dir % 360,
      direction_source: dir === null ? "unknown" : dirSource,
      position_source: posSource,
      north_reference: dir === null ? "unknown" : north,
      captured_at: capturedAt,
      caption: [caption.trim(), meta].filter(Boolean).join(" "),
      requested_direction: reqDir,
      ...(posSource === "manual" && shot.gps ? { original_gps: { longitude: shot.gps.lon, latitude: shot.gps.lat, accuracy_m: shot.gps.accuracy } } : {}),
      ...(shot.heading && dirSource !== "sensor" ? { original_heading: { direction_deg: shot.heading.deg % 360, north_reference: shot.heading.north } } : {}),
      mime,
      size: shot.blob.size,
      sensor_local: shot.heading ? { direction_deg: shot.heading.deg, north_reference: shot.heading.north } : null,
      capture_kind: shot.kind,
    };
    try {
      await db.savePhoto(rec, shot.blob);
      await app.refresh();
      toast.success("Foto salva neste aparelho.");
      onSaved();
    } catch (e) {
      toast.error(`Foto NÃO salva: ${e instanceof Error ? e.message : e}. Verifique o espaço livre.`);
    } finally {
      setSaving(false);
    }
  }

  const northLabel = north === "true" ? "verdadeiro" : north === "magnetic" ? "magnético" : "desconhecido";

  return (
    <div className="space-y-3">
      <img src={url} alt="Foto capturada" className="max-h-64 w-full rounded-xl object-contain bg-nav" />
      <p className={cn("text-sm", tooBig ? "font-semibold text-destructive" : "text-muted-foreground")}>
        Tamanho: {(shot.blob.size / 1e6).toFixed(1)} MB (limite 32 MB por foto){tooBig ? " — grande demais, não pode ser salva." : ""}
      </p>
      <div className="h-64 overflow-hidden rounded-xl border border-border">
        <LazyMap assets={assets} mission={mission} selectedTargetId={target.id}
          photographer={pos} arrowDeg={dir} onMapClick={onMapClick}
          ariaLabel="Mapa com sua posição, precisão do GPS e rumo da foto" />
      </div>
      {tool !== "none" && (
        <p role="status" className="rounded-lg bg-warning p-2 text-sm font-semibold text-warning-foreground">
          {tool === "pos" ? (isFile ? "Toque no mapa onde a foto foi tirada." : "Toque no mapa onde você estava ao fotografar.") : "Toque no mapa para onde a câmera apontava."}
        </p>
      )}
      <div className="rounded-xl bg-card p-3 text-sm shadow-card">
        <p><b>Posição:</b> {pos ? (posSource === "gps" ? `GPS ±${Math.round(pos.accuracy ?? 0)} m` : "manual (confirmada no mapa)") : "não definida — confirme no mapa"}</p>
        <p><b>Rumo:</b> {dir !== null ? `${Math.round(dir)}° · ${dirSource === "sensor" ? "sensor" : "manual"} · norte ${northLabel}` : "desconhecido"}</p>
        {shot.heading && <p className="text-xs text-muted-foreground">Leitura original do sensor guardada no aparelho: {Math.round(shot.heading.deg)}° (norte magnético).</p>}
        {dir !== null && north !== "true" && (
          <p className="mt-1 text-warning-foreground">O rumo do sensor é magnético; os rumos pedidos são do mapa (norte verdadeiro). Use “Rumo manual” para ajustar no mapa — sem isso a foto fica para revisão.</p>
        )}
        {shot.headingIssue && dirSource !== "manual" && <p className="mt-1 flex gap-1 text-destructive"><AlertTriangle className="size-4 shrink-0" aria-hidden />{shot.headingIssue}</p>}
        {dir !== null && north === "true" && angDiff(dir, reqDir) > DIRECTION_TOLERANCE_DEG && <p className="mt-1 text-warning-foreground">Rumo diferente do pedido ({dirLabel(reqDir)}). A foto ficará para revisão.</p>}
        <div className="mt-2 grid grid-cols-2 gap-2">
          <Button variant="outline" size="tap" onClick={() => setTool("pos")}><Crosshair /> {isFile ? "Marcar posição" : "Ajustar posição"}</Button>
          <Button variant="outline" size="tap" disabled={!pos} onClick={() => setTool("dir")}><Navigation /> Rumo manual</Button>
          {dir !== null && <Button variant="ghost" size="tap" onClick={() => { setDir(null); setDirSource("unknown"); setNorth("unknown"); }}>Rumo desconhecido</Button>}
          {shot.heading && dirSource === "manual" && <Button variant="ghost" size="tap" onClick={() => { setDir(shot.heading!.deg); setDirSource("sensor"); setNorth(shot.heading!.north); }}><RotateCcw /> Voltar ao sensor</Button>}
          {shot.gps && posSource === "manual" && <Button variant="ghost" size="tap" onClick={() => { setPos(shot.gps); setPosSource("gps"); }}><RotateCcw /> Voltar ao GPS</Button>}
        </div>
      </div>
      {isFile && (
        <fieldset className="rounded-xl bg-card p-3 shadow-card">
          <legend className="px-1 text-sm font-bold">Quando a foto foi tirada?</legend>
          <p className="text-xs text-muted-foreground">Fotos da galeria não recebem a hora atual. Informe a data/hora da captura. Se não souber exatamente, marque “aproximada” — isso fica registrado na legenda.</p>
          <label className="mt-2 block">
            <span className="sr-only">Data e hora da captura</span>
            <Input type="datetime-local" value={when} max={toLocalInput(new Date())} onChange={(e) => setWhen(e.target.value)} className="min-h-12 bg-card text-base" />
          </label>
          <label className="mt-2 flex min-h-12 items-center gap-2 text-sm">
            <input type="checkbox" checked={approx} onChange={(e) => setApprox(e.target.checked)} className="size-5" /> Data/hora aproximada
          </label>
          {approx && <Input placeholder="Ex.: manhã de 28/10, hora incerta" value={approxNote} onChange={(e) => setApproxNote(e.target.value)} className="min-h-12 bg-card text-base" />}
          {!whenValid && <p className="mt-1 text-xs text-destructive">Informe uma data/hora válida (não futura).</p>}
        </fieldset>
      )}
      <fieldset className="rounded-xl bg-card p-3 shadow-card">
        <legend className="px-1 text-sm font-bold">Segmentos ligados à foto</legend>
        <p className="mb-2 text-xs text-muted-foreground">Escolha qualquer segmento da missão. Isso não altera a posição da foto.</p>
        <div className="flex flex-wrap gap-2">
          {mission.segments.map((s) => {
            const on = segIds.includes(s.id);
            return (
              <Button key={s.id} size="tap" variant={on ? "chosen" : "choice"} aria-pressed={on}
                onClick={() => setSegIds((x) => (on ? (x.length > 1 ? x.filter((y) => y !== s.id) : x) : [...x, s.id]))}>
                {s.number}{target.segment_ids.includes(s.id) ? " •" : ""}
              </Button>
            );
          })}
        </div>
      </fieldset>
      <label className="block">
        <span className="mb-1 block text-sm font-bold">Legenda (opcional)</span>
        <Input value={caption} onChange={(e) => setCaption(e.target.value)} className="min-h-12 bg-card text-base" />
      </label>
      <div className="grid grid-cols-2 gap-2">
        <Button variant="outline" size="xl" onClick={onCancel}><RotateCcw /> Refazer</Button>
        <Button variant="success" size="xl" disabled={!canSave} onClick={save}><Check /> {saving ? "Salvando…" : "Salvar foto"}</Button>
      </div>
    </div>
  );
}
