import { compareAppVersions, type Compatibility } from './compatibility';
export const PHASE_TIMING_FEATURE='navigation-phase-timing-v1';
export interface NavigationPhaseTiming {
 contract_version:typeof PHASE_TIMING_FEATURE;schema_version:1;
 arrival_guidance:'after_final_confirmation';
}
export function phaseTimingErrors(raw:unknown,compatibility?:Compatibility,hasNavigationTexts=false):string[]{
 const declared=Array.isArray(compatibility?.required_features)&&compatibility.required_features.includes(PHASE_TIMING_FEATURE);
 if(raw===undefined)return declared?['navigation_phase_timing: recurso declarado sem dados.']:[];
 const version=compareAppVersions(compatibility?.min_app_version??'','0.20.0');
 if(!declared||version===null||version<0||!hasNavigationTexts)return ['navigation_phase_timing: exige capacidade, aplicativo >= 0.20.0 e textos de navegação.'];
 if(!raw||typeof raw!=='object'||Array.isArray(raw))return ['navigation_phase_timing: objeto inválido.'];
 const value=raw as Record<string,unknown>;
 return value['contract_version']===PHASE_TIMING_FEATURE&&value['schema_version']===1&&value['arrival_guidance']==='after_final_confirmation'
  ?[]:['navigation_phase_timing: contrato ou estágio não suportado.'];
}
export function arrivalAfterConfirmation(m:{navigation_phase_timing?:NavigationPhaseTiming;compatibility?:Compatibility;navigation_texts?:unknown}):boolean{
 return !!m.navigation_phase_timing&&phaseTimingErrors(m.navigation_phase_timing,m.compatibility,!!m.navigation_texts).length===0;
}
