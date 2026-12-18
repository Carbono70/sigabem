import { useId, useState } from "react";
import { Check } from "lucide-react";
import { Button } from "../ui/button";
import { COLOURS, colourMode, customColour } from "@/lib/tactile/colours";
export function ColourPicker({ value, disabled, onChange, label = "Cor declarada", customLabel = "Outra cor (até 80 caracteres)", includeMixed = false, required = false, error }: { value: string; disabled: boolean; onChange: (v:string)=>void; label?: string; customLabel?: string; includeMixed?: boolean; required?: boolean; error?: string | undefined }) {
  const [other, setOther] = useState(colourMode(value)==="custom");
  const id = useId();
  return <fieldset className="space-y-2" disabled={disabled} aria-required={required} aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined}>
    <legend id={`${id}-legend`} className="font-semibold">{label}</legend>
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
      {COLOURS.map((name,i)=><Button key={name} variant={value===name ? "chosen" : "choice"} size="tap" disabled={disabled} aria-pressed={value===name} onClick={()=>{ setOther(false); onChange(name); }}>
        <span className={`colour-swatch colour-${i}`} aria-hidden="true" />{name}{value===name && <Check aria-hidden="true" />}
      </Button>)}
      {includeMixed && <Button variant={value==="misturados" ? "chosen" : "choice"} size="tap" disabled={disabled} aria-pressed={value==="misturados"} onClick={()=>{ setOther(false); onChange("misturados"); }}>
        <span className="colour-swatch colour-mixed" aria-hidden="true" />Misturados{value==="misturados" && <Check aria-hidden="true" />}
      </Button>}
      <Button variant={other || colourMode(value)==="custom" ? "chosen" : "choice"} size="tap" disabled={disabled} aria-pressed={other || colourMode(value)==="custom"} onClick={()=>{ setOther(true); onChange(""); }}>Outra</Button>
      <Button variant={value==="unknown" && !other ? "chosen" : "choice"} size="tap" disabled={disabled} aria-pressed={value==="unknown" && !other} onClick={()=>{ setOther(false); onChange("unknown"); }}>Não sei informar</Button>
    </div>
    {(other || colourMode(value)==="custom") && <label className="block" htmlFor={`${id}-custom`}>{customLabel}<input id={`${id}-custom`} className="min-h-12 w-full rounded-lg border border-input bg-card px-3 py-2" disabled={disabled} aria-required={required} aria-invalid={!!error} maxLength={80} value={colourMode(value)==="custom" ? value : ""} onChange={e=>onChange(customColour(e.target.value))} /></label>}
    {error && <p id={`${id}-error`} className="text-sm text-destructive">{error}</p>}
    <p className="text-xs text-muted-foreground">Amostras ilustrativas; não medem luminância (LRV). O contraste com o piso adjacente importa, não uma cor universal.</p>
  </fieldset>;
}
