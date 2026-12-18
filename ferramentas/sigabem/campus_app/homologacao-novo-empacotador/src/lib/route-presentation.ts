/** Display-only repair for two known corrupted route-title separators. */
export function routeTitleLabel(title: string): string {
  return title.replaceAll('\u00e2\u2020\u2019', '→').replaceAll('\u00c2\u00b7', '·');
}

const REDUNDANT_ARRIVAL_SENTENCES = [
  'Me avise quando chegar lá.',
  'Quando chegar a esse ponto, me avise.',
  'Confirme sua chegada para prosseguirmos.',
] as const;

/** Remove only inventoried redundant prompts from visible instruction text. */
export function navigationInstructionLabel(text: string): string {
  let label = text;
  for (const sentence of REDUNDANT_ARRIVAL_SENTENCES) label = label.replaceAll(sentence, '');
  return label.replace(/[\t ]{2,}/g, ' ').replace(/[\t ]+\n/g, '\n').replace(/\n[\t ]+/g, '\n').trim();
}

/** Plain user-facing summary; preserve the warning when sections cannot be followed. */
export function routeSectionCountLabel(sectionCount: number, validGroupCount: number): string {
  if (sectionCount === 0) return 'Este trajeto não está dividido em trechos.';
  const declared = `Este trajeto está dividido em ${sectionCount} ${sectionCount === 1 ? 'trecho' : 'trechos'}.`;
  return validGroupCount === sectionCount
    ? declared
    : 'Não foi possível organizar as instruções em trechos. Use o modo segmento a segmento.';
}

