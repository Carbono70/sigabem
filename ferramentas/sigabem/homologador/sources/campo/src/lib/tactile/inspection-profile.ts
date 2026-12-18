/** Literal catalog supplied by the Python emitter's mission_rules.py; not ABNT certification. */
export const PROFILE_VERSION = "tactile-inspection-1.0";
export const CHECKS = [
  { id: "inventory", label: "Contagem por tipo", help: "Filme a faixa; registre direcionais, alertas e partes não identificadas." },
  { id: "condition", label: "Conservação e interferências", help: "Registre limpeza, juntas, desgaste, obstruções, tampas e ralos, com fotos e posição." },
  { id: "width", label: "Largura da faixa direcional", clause: "NBR 16537:2024, 7.3.7", help: "Meça a largura em cm e confirme se é faixa de placas. Configurações de relevos avulsos exigem revisão específica." },
  { id: "obstacles", label: "Afastamento de obstáculos", clause: "NBR 16537:2024, 7.7.1", help: "Meça em cm da borda da faixa ao objeto mais próximo. Registre a incerteza da medição." },
  { id: "lrv", label: "Contraste de luminância", clause: "NBR 16537:2024, 5.6", help: "Só informar LRV obtido por método adequado; fotografia e cor não medem LRV." },
  { id: "special", label: "Escadas, rampas, travessias e encontros", help: "Fotografe o contexto e registre medidas e função do alerta. Avaliação técnica específica, sem aprovação automática." },
] as const;
export const CHECK_IDS = CHECKS.map((check) => check.id);
