import { Button } from "../ui/button";
import type { MediaItem } from "@/lib/tactile/db";
import { mediaLabel } from "@/lib/tactile/presentation";
import { Check, CheckCheck } from "lucide-react";
export function EvidenceList({
  media,
  urls,
  direction,
  disabled,
  onConfirm,
  onRecover,
  onExclude,
  selectedVideo,
  readOnly = false,
  disabledReason,
}: {
  media: MediaItem[];
  urls: Record<string, string>;
  direction: "A-B" | "B-A";
  disabled: boolean;
  onConfirm: (m: MediaItem) => void;
  onRecover: (m: MediaItem) => void;
  onExclude: (m: MediaItem, reason: string) => void;
  selectedVideo?: string | null | undefined;
  readOnly?: boolean;
  disabledReason?: string | undefined;
}) {
  return (
    <div className="space-y-3">
      {media.map((item) => (
        <article key={item.id} className="border-t border-border pt-3 space-y-2">
          <p className="font-semibold text-sm">
            {mediaLabel(item.record, direction)} · {(item.bytes / 1048576).toFixed(1)} MiB
            {item.record.duration_s !== undefined
              ? ` · ${item.record.duration_s.toFixed(1)} s`
              : ""}
          </p>
          {item.excluded_reason ? (
            <p className="text-sm">Fora da remessa: {item.excluded_reason}</p>
          ) : item.state === "recording" ? (
            <p>Gravação não encerrada</p>
          ) : item.state === "interrupted" ? (
            <p>Interrompido; originais preservados</p>
          ) : (
            <p className="text-xs text-muted-foreground">Guardado neste aparelho</p>
          )}
          {urls[item.id] &&
            (item.record.kind === "video" ? (
              <video
                src={urls[item.id]}
                controls
                playsInline
                className="w-full max-h-60"
                aria-label="Vídeo guardado"
              />
            ) : (
              <img
                src={urls[item.id]}
                alt={mediaLabel(item.record, direction)}
                className="w-full max-h-60 object-contain"
              />
            ))}
          {readOnly && <p className="text-sm text-muted-foreground">Somente leitura — vistoria finalizada. {item.record.legibility === "confirmed" ? "Evidência aceita no registro salvo." : "Aceite não registrado; a versão salva não pode ser alterada."}</p>}
          {!readOnly && disabled && disabledReason && <p role="status" id={`evidence-reason-${item.id}`} className="text-sm text-muted-foreground">{disabledReason}</p>}
          {!readOnly && !item.excluded_reason &&
            (item.state !== "saved" ? (
              <>
                <Button
                  variant="outline"
                  size="tap"
                  disabled={disabled}
                  onClick={() => onRecover(item)}
                >
                  Recuperar chunks guardados
                </Button>
                {item.state === "interrupted" && (
                  <label className="block">
                    Motivo de exclusão
                    <input
                      id={`exclude-${item.id}`}
                      className="min-h-12 w-full border border-input rounded-lg p-2"
                      disabled={disabled}
                    />
                    <Button
                      variant="outline"
                      size="tap"
                      disabled={disabled}
                      onClick={() => {
                        const input = document.getElementById(`exclude-${item.id}`);
                        if (input instanceof HTMLInputElement) onExclude(item, input.value);
                      }}
                    >
                      Excluir da remessa com motivo
                    </Button>
                  </label>
                )}
              </>
            ) : item.record.legibility === "confirmed" && (item.record.kind !== "video" || selectedVideo === item.id) ? (
              <p role="status" className="text-success text-sm flex items-center gap-2"><CheckCheck aria-hidden="true" />{item.record.kind === "video" ? "Vídeo aceito e selecionado para continuar" : "Evidência aceita"}</p>
            ) : (
              <Button
                variant="outline"
                size="tap"
                disabled={disabled}
                aria-describedby={disabled && disabledReason ? `evidence-reason-${item.id}` : undefined}
                onClick={() => onConfirm(item)}
              >
                <Check aria-hidden="true" />{item.record.kind === "video" ? item.record.legibility === "confirmed" ? "Usar este vídeo aceito" : "Aceitar vídeo" : "Aceitar foto"}
              </Button>
            ))}
        </article>
      ))}
    </div>
  );
}

