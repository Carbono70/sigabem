import { useEffect, useId, useImperativeHandle, useRef, useState, type Ref } from "react";
import { Button } from "../ui/button";
import type { Execution, Mission, Media } from "@/lib/tactile/contract";
import { CATEGORIES, CONDITION_OPTIONS, nominalAnswers, normalizeNominalDimension } from "@/lib/tactile/flow";
import { mediaLabel } from "@/lib/tactile/presentation";
import { ColourPicker } from "./ColourPicker";
import { OccurrencePhoto } from "./OccurrencePhoto";
import type { PhotoResult } from "@/lib/tactile/occurrence-photo";
import { conditionIssues } from "@/lib/tactile/condition-validation";
const field = "min-h-12 w-full rounded-lg border border-input bg-card px-3 py-2";
const options = {
  wetness: [
    ["dry", "Seco"],
    ["damp", "Úmido"],
    ["wet", "Molhado"],
    ["mixed", "Misto"],
    ["unknown", "Não informado"],
  ],
  condition: CONDITION_OPTIONS,
  cleanliness: [
    ["clean", "Limpo"],
    ["partly_dirty", "Parcialmente sujo"],
    ["very_dirty", "Muito sujo"],
    ["unknown", "Não informado"],
  ],
  interruptions: [
    ["yes", "Sim"],
    ["no", "Não"],
    ["unknown", "Não informado"],
  ],
  joints: [
    ["good", "Boas"],
    ["irregular", "Irregulares"],
    ["damaged", "Danificadas"],
    ["unknown", "Não informado"],
  ],
};
export function ConditionsStep({
  mission,
  execution: e,
  disabled,
  photoPending = false,
  onCloseCamera = () => {},
  onChange,
  photos,
  onPhoto,
  urls = {},
  onPreview = async () => { throw Error("Câmera indisponível"); },
  onCapture = async () => { throw Error("Câmera indisponível"); },
  ref,
  draftDimension,
  onDimensionText,
}: {
  mission: Mission;
  execution: Execution;
  disabled: boolean;
  photoPending?: boolean;
  onCloseCamera?: () => void;
  onChange: (e: Execution) => void;
  photos: Media[];
  onPhoto: (index: number, f: File, isCurrent:()=>boolean) => Promise<PhotoResult>;
  urls?: Record<string,string>;
  onPreview?: (video: HTMLVideoElement)=>Promise<void>;
  onCapture?: (index:number, isCurrent:()=>boolean)=>Promise<PhotoResult>;
  ref?: Ref<{ commit: () => boolean }>;
  draftDimension?: string | undefined;
  onDimensionText?: (text: string | undefined) => void;
}) {
  const [dimension, setDimension] = useState(draftDimension ?? e.answers["tile_size_cm"] ?? "");
  const id = useId();
  const [dimensionError, setDimensionError] = useState(false);
  const dirty = useRef(draftDimension !== undefined);
  const issues = disabled ? [] : conditionIssues({ ...e.answers, ...(dirty.current ? { tile_size_cm: dimension } : {}) });
  const error = (key: string) => issues.find(i => i.key === key)?.message;
  useEffect(() => {
    if (!dirty.current) setDimension(e.answers["tile_size_cm"] ?? "");
  }, [e.answers["tile_size_cm"]]);
  function commit() {
    if (disabled || !dirty.current) return true;
    const source = e.answers["tile_size_source"] ?? "unknown";
    const normalized = normalizeNominalDimension(dimension);
    if (source !== "unknown" && dimension.trim() && normalized === null) {
      setDimensionError(true);
      return false;
    }
    dirty.current = false;
    onDimensionText?.(undefined);
    setDimensionError(false);
    setDimension(normalized ?? "");
    onChange({ ...e, answers: nominalAnswers(e.answers, source, normalized ?? "") });
    return true;
  }
  useImperativeHandle(ref, () => ({ commit }));
  const answer = (key: string, value: string) =>
    onChange({ ...e, answers: { ...e.answers, [key]: value } });
  const occurrence = (i: number, patch: Partial<Execution["occurrences"][number]>) =>
    onChange({
      ...e,
      occurrences: e.occurrences.map((o, j) => (i === j ? { ...o, ...patch } : o)),
    });
  const select = (key: keyof typeof options, label: string) => (
    <label className="block space-y-1" key={key}>
      <span id={`${id}-${key}`} className="font-semibold">{label}</span>
      <select
        aria-labelledby={`${id}-${key}`}
        className={field}
        disabled={disabled}
        value={e.answers[key] ?? ""}
        aria-required={!disabled}
        aria-invalid={!!error(key)}
        onChange={(v) => answer(key, v.target.value)}
      >
        <option value="" disabled>Selecione…</option>
        {e.answers[key] !== undefined && e.answers[key] !== "" && !options[key].some(([v]) => v === e.answers[key]) && (
          <option value={e.answers[key]}>Valor anterior: {e.answers[key]}</option>
        )}
        {options[key].map(([v, l]) => (
          <option key={v} value={v}>
            {v === "unknown" ? "Não sei informar" : l}
          </option>
        ))}
      </select>
      {error(key) && <span className="block text-sm text-destructive">{error(key)}</span>}
    </label>
  );
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">Condições e ocorrências</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        {select("wetness", "Umidade")}
        {select("condition", "Conservação")}
        {select("cleanliness", "Limpeza")}
        {select("interruptions", "Continuidade interrompida?")}
      </div>
      {e.answers["colour"] !== undefined && <p className="text-sm break-words">Registro anterior — cor genérica: {e.answers["colour"]}</p>}
      <ColourPicker label="Cor dos blocos de alerta" customLabel="Outra cor dos blocos de alerta (até 80 caracteres)" includeMixed required={!disabled} error={error("alert_colour")} value={e.answers["alert_colour"] ?? ""} disabled={disabled} onChange={v=>answer("alert_colour",v)} />
      <ColourPicker label="Cor dos blocos direcionais" customLabel="Outra cor dos blocos direcionais (até 80 caracteres)" includeMixed required={!disabled} error={error("directional_colour")} value={e.answers["directional_colour"] ?? ""} disabled={disabled} onChange={v=>answer("directional_colour",v)} />
      <details open>
        <summary className="font-semibold cursor-pointer">Dimensão nominal e detalhes</summary>
        <div className="mt-3 space-y-3">
          <p className="text-sm">
            Missão:{" "}
            {mission.tile_cm === null
              ? "dimensão não informada"
              : `${mission.tile_cm} cm nominais no sentido de avanço; não medidos por você`}
          </p>
            <label className="block">
              <span id={`${id}-source`}>Origem da dimensão</span>
            <select
              aria-labelledby={`${id}-source`}
              className={field}
              disabled={disabled}
              value={e.answers["tile_size_source"] ?? ""}
              aria-required={!disabled}
              aria-invalid={!!error("tile_size_source")}
              onChange={(v) => {
                const source = v.target.value;
                const text = source === "mission" ? String(mission.tile_cm ?? "") : source === "unknown" ? "" : dimension;
                const normalized = normalizeNominalDimension(text);
                setDimension(text);
                onDimensionText?.(source === "unknown" || source === "mission" ? undefined : text);
                dirty.current = source !== "unknown" && source !== "mission" && text !== "";
                setDimensionError(false);
                onChange({
                  ...e,
                  answers: nominalAnswers(
                    e.answers,
                    source,
                    normalized ?? "",
                  ),
                });
              }}
            >
              <option value="" disabled>Selecione…</option>
              <option value="unknown">Não sei informar</option>
              <option value="mission" disabled={mission.tile_cm === null}>
                Informada pela missão
              </option>
              <option value="measured">Medida em campo</option>
              <option value="reported">Pessoa / documento</option>
            </select>
            {error("tile_size_source") && <span className="block text-sm text-destructive">{error("tile_size_source")}</span>}
          </label>
          {e.answers["tile_size_source"] && e.answers["tile_size_source"] !== "unknown" && (
            <label className="block">
              <span id={`${id}-dimension`}>Dimensão no avanço (cm)</span>
              <input
                aria-labelledby={`${id}-dimension`}
                className={field}
                inputMode="decimal"
                disabled={disabled || e.answers["tile_size_source"] === "mission"}
                value={dimension}
                aria-required={!disabled}
                aria-invalid={dimensionError || !!error("tile_size_cm")}
                onChange={(v) => { dirty.current = true; setDimension(v.target.value); onDimensionText?.(v.target.value); setDimensionError(false); }}
                onBlur={commit}
              />
              {(dimensionError || error("tile_size_cm")) && <span role="alert" className="block text-destructive">Informe uma dimensão de 5 a 100 cm, com decimal válido.</span>}
            </label>
          )}
          <p className="text-xs text-muted-foreground">
            De 5 a 100 cm. Não pressupõe placa quadrada. Método ou fonte podem constar nas
            observações; medições normativas existentes são preservadas.
          </p>
          {select("joints", "Juntas")}
        </div>
      </details>
      <section className="space-y-3">
        <h3 className="font-bold">Ocorrências ({e.occurrences.length})</h3>
        {e.occurrences.map((o, i) => (
          <article key={i} className="border-t border-border pt-3 space-y-2">
            <p className="text-sm font-semibold">
              Ocorrência {i + 1}
              {o.seconds !== undefined ? ` · ${o.seconds.toFixed(1)} s do clipe` : ""}
            </p>
            {o.media_id && (
              <p className="text-xs text-muted-foreground">
                {e.media.findIndex((v) => v.id === o.media_id) >= 0
                  ? `Vídeo ${e.media.filter((v) => v.kind === "video").findIndex((v) => v.id === o.media_id) + 1}`
                  : "Clipe guardado / em recuperação"}
              </p>
            )}
            <OccurrencePhoto index={i} ids={o.photo_ids ?? []} urls={urls} disabled={disabled} capturePending={photoPending} onClose={onCloseCamera} onSelect={ids=>occurrence(i,{photo_ids:ids})} onPreview={onPreview} onCapture={current=>onCapture(i,current)} onFile={(f,current)=>onPhoto(i,f,current)} />
            <details>
              <summary className="cursor-pointer">Detalhes da ocorrência (opcional)</summary>
              <div className="space-y-2 pt-2">
            <label className="block">
              Descrição
              <textarea
                className={field}
                disabled={disabled}
                value={o.description}
                onChange={(v) => occurrence(i, { description: v.target.value || "Ocorrência marcada durante a filmagem" })}
              />
            </label>
            <label className="block">
              Categoria
              <select
                className={field}
                disabled={disabled}
                value={o.category ?? ""}
                onChange={(v) => occurrence(i, { category: v.target.value || "other" })}
              >
                <option value="">Não informada</option>
                {Object.entries(CATEGORIES).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
                {o.category && !(o.category in CATEGORIES) && (
                  <option value={o.category}>Outra categoria</option>
                )}
              </select>
            </label>
              </div>
            </details>
            <details>
              <summary className="cursor-pointer">
                Anexos adicionais / anteriores ({o.photo_ids?.length ?? 0})
              </summary>
              {photos.map((p) => (
                <label key={p.id} className="flex min-h-12 items-center gap-2">
                  <input
                    type="checkbox"
                    disabled={
                      disabled || (!o.photo_ids?.includes(p.id) && (o.photo_ids?.length ?? 0) >= 30)
                    }
                    checked={o.photo_ids?.includes(p.id) ?? false}
                    onChange={(v) =>
                      occurrence(i, {
                        photo_ids: v.target.checked
                          ? [...(o.photo_ids ?? []), p.id]
                          : (o.photo_ids ?? []).filter((id) => id !== p.id),
                      })
                    }
                  />
                  {mediaLabel(p, e.direction)}
                </label>
              ))}
            </details>
          </article>
        ))}
        <Button
          variant="outline"
          size="tap"
          disabled={disabled}
          onClick={() =>
            onChange({ ...e, occurrences: [...e.occurrences, { description: "Nova ocorrência" }] })
          }
        >
          Adicionar ocorrência
        </Button>
      </section>
      <label className="block font-semibold">
        Observações gerais (opcional)
        <textarea
          className={field}
          disabled={disabled}
          value={e.note}
          onChange={(v) => onChange({ ...e, note: v.target.value })}
        />
      </label>
    </div>
  );
}

