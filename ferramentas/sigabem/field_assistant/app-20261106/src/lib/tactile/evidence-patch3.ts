import type { SegmentEvidence } from './traversal-model';
/** Diff render output, apply only changed keys to the latest optimistic evidence. */
export function evidencePatch(before:SegmentEvidence, after:Partial<SegmentEvidence>) {
  const changed=Object.keys(after).filter(key=>JSON.stringify(before[key as keyof SegmentEvidence])!==JSON.stringify(after[key as keyof SegmentEvidence]));
  const answers=after.answers;
  const answerKeys=answers ? [...new Set([...Object.keys(before.answers),...Object.keys(answers)])].filter(key=>before.answers[key]!==answers[key]) : [];
  return (current:SegmentEvidence):SegmentEvidence => {
    const next={...current,answers:{...current.answers}};
    for(const key of changed) {
      if(key==='answers') { for(const k of answerKeys) { if(answers?.[k]===undefined)delete next.answers[k];else next.answers[k]=answers[k]; } }
      else if(key==='occurrences' && after.occurrences) {
        next.occurrences=after.occurrences.map((row,i)=>{
          const original=before.occurrences?.[i],latest=current.occurrences?.[i];
          if(!original || !latest)return row;
          return {...latest,...Object.fromEntries(Object.entries(row).filter(([k,v])=>JSON.stringify(original[k as keyof typeof original])!==JSON.stringify(v)))};
        });
      } else Object.assign(next,{[key]:after[key as keyof SegmentEvidence]});
    }
    return next;
  };
}
