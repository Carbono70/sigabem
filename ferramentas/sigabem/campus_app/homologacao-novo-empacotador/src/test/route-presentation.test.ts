import { describe, expect, it } from 'vitest';
import { navigationInstructionLabel, routeSectionCountLabel, routeTitleLabel } from '../lib/route-presentation';
import {conditionLabel,distanceLabel} from '../lib/navigation';
import {syntheticManifest} from './navigation-fixture';

describe('route title presentation', () => {
  it('repairs only the two exact known corrupted separators without mutating the source', () => {
    const route=Object.freeze({title:'Origem \u00e2\u2020\u2019 Destino \u00c2\u00b7 Op\u00e7\u00e3o'});
    expect(routeTitleLabel(route.title)).toBe('Origem → Destino · Opção');
    expect(route.title).toBe('Origem \u00e2\u2020\u2019 Destino \u00c2\u00b7 Op\u00e7\u00e3o');
  });

  it('leaves valid characters, near misses and all other text verbatim', () => {
    for (const title of ['Origem → Destino · Opção','Origem â†\' Destino','Â isolado','Ã© n\u00e3o reparado','A — B • C']) {
      expect(routeTitleLabel(title)).toBe(title);
    }
  });
});

describe('active instruction presentation', () => {
  it('keeps internal distance methods and condition codes out of user-facing text',()=>{
    expect(distanceLabel({...syntheticManifest().routes[0]!,distance_m:310.80780404132565,distance_method:'frozen_candidate_physical_length'})).toBe('aproximadamente 310 metros');
    expect(conditionLabel('tactile_discontinuity','present')).toBe('Interrupção do piso tátil: presente');
    expect(conditionLabel('vehicles','not_verifiable')).toBe('Circulação de veículos: a confirmar');
  });
  it('removes exactly the three inventoried arrival prompts without mutating frozen input', () => {
    const instruction=Object.freeze({text:'Siga em frente. Me avise quando chegar lá. Quando chegar a esse ponto, me avise. Confirme sua chegada para prosseguirmos. Confirme o reencontro com o piso tátil antes de voltar a segui-lo.'});
    expect(navigationInstructionLabel(instruction.text)).toBe('Siga em frente. Confirme o reencontro com o piso tátil antes de voltar a segui-lo.');
    expect(instruction.text).toContain('Me avise quando chegar lá.');
  });

  it('retains other confirmation, landmark and vehicle instructions and near misses', () => {
    for(const text of [
      'Me avise quando chegar lá',
      'Confirme sua chegada para prosseguirmos!',
      'Confirme a chegada ao marco.',
      'Confirme o reencontro com o piso tátil antes de voltar a segui-lo.',
      'Observe o marco e a faixa de veículos.',
    ]) expect(navigationInstructionLabel(text)).toBe(text);
  });

  it('reports declared section counts separately from partition validity',()=>{
    expect(routeSectionCountLabel(0,0)).toBe('Este trajeto não está dividido em trechos.');
    expect(routeSectionCountLabel(1,1)).toBe('Este trajeto está dividido em 1 trecho.');
    expect(routeSectionCountLabel(3,3)).toBe('Este trajeto está dividido em 3 trechos.');
    expect(routeSectionCountLabel(3,0)).toContain('Não foi possível organizar');
    expect(routeSectionCountLabel(3,0)).toContain('segmento a segmento');
  });
});

