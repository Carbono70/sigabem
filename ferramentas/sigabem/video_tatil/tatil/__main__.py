import argparse,json
from pathlib import Path
from .server import serve
from .pipeline import analyze
from .reports import export_files,render_pdf
from .calibration import COLOURS,build_calibration

def main():
    parser=argparse.ArgumentParser(description='Contagem local de placas táteis, sem tokens ou API.')
    sub=parser.add_subparsers(dest='command',required=True)
    server=sub.add_parser('serve');server.add_argument('--port',type=int,default=8766);server.add_argument('--data',type=Path);server.add_argument('--inbox',type=Path)
    run=sub.add_parser('analyze');run.add_argument('video',type=Path);run.add_argument('--segment',default='');run.add_argument('--tile-cm',type=float,required=True);run.add_argument('--fps',type=float,choices=[2,4],default=2);run.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[2]/'data/video-tatil/runs');run.add_argument('--pdf',action='store_true')
    run.add_argument('--directional-colour',choices=COLOURS,default='auto');run.add_argument('--alert-colour',choices=COLOURS,default='auto')
    run.add_argument('--directional-reference');run.add_argument('--alert-reference');run.add_argument('--catalog',type=Path)
    args=parser.parse_args()
    if args.command=='serve':serve(args.data,args.port,args.inbox)
    else:
        payload={'direcional':{'colour':args.directional_colour,'reference':args.directional_reference},'alerta':{'colour':args.alert_colour,'reference':args.alert_reference}}
        calibration=build_calibration(payload,args.catalog or args.output.parent/'references')
        result,directory=analyze(args.video,args.output,args.segment,args.tile_cm,args.fps,calibration=calibration)
        export_files(result,directory)
        if args.pdf:render_pdf(result,directory)
        print(json.dumps({'directory':str(directory),'counts':result['counts'],'seconds':result['processing_seconds'],'cache_hit':result['cache_hit'],'warnings':result['warnings']},ensure_ascii=False))

if __name__=='__main__':main()
