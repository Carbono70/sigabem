"""Read-only imported-map audit. Writes a separate diagnostic JSON, never a map."""
import argparse,json
from pathlib import Path
from tatil.missions import MissionStore
from tatil.network_adjustment import Network


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    store=MissionStore(args.data/'missions');summaries=store.summary()['bases'];rows=[]
    for b in summaries:
        base=store.detail('base',b['id']);n=Network(base)
        rows.append(dict(base_id=b['id'],map_revision=b['map_revision'],project_name=b['project_name'],metric_crs=n.crs,segments=len(base['segments']),explicit_topology=len(n.lines),unlinked_segments=n.unlinked,conflicting_nodes=sorted(set(n.conflicts)),circuit_suggestions=n.suggest(),canonical_map_changed=False))
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([dict(revision=r['map_revision'],segments=r['segments'],explicit=r['explicit_topology'],conflicts=len(r['conflicting_nodes']),circuits=len(r['circuit_suggestions'])) for r in rows]))

if __name__=='__main__':main()
