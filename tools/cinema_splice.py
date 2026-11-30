#!/usr/bin/env python3
"""Замінює згенерований хвіст кадрів після виявленого початкового дубля."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from media import FIELD_COLOR, digest


def copy_scene(name,args):
    metadata = json.loads((args.before/'manifest.json').read_text())['clips'][name]
    repair = json.loads((args.tail/'manifest.json').read_text())['clips'][name]
    initial,stem= args.before/metadata['file'],args.tail/repair['file']
    if digest(initial)!=metadata['sha256'] or digest(stem)!=repair['sha256']:
        raise ValueError(f'{name}: не збігається SHA-256')
    if (metadata['source_sha256'],metadata['end'],metadata['width'],metadata['height']) != (
        repair['source_sha256'],repair['end'],repair['width'],repair['height']
    ):
        raise ValueError(f'{name}: хвіст належить іншій сцені')
    qa=json.loads((args.negative/f'qa-{name}.json').read_text())[name]
    lags=qa['lag_errors']
    if (qa['decoded_sha256']!=metadata['sha256'] or set(qa['duplicate_frames'])-{1}
            or min(range(7),key=lags.__getitem__)!=2 or lags[2]>=lags[3]*.70):
        raise ValueError(f'{name}: очікуваний початковий зсув не підтверджено')
    warmup=4
    prefix=metadata['frames']-(repair['frames']-warmup)
    graph=(f'[0:v]trim=start_frame=1:end_frame={prefix+1},setpts=PTS-STARTPTS[a];'
           f'[1:v]trim=start_frame={warmup},setpts=PTS-STARTPTS[b];'
           '[a][b]concat=n=2:v=1:a=0,settb=1/30,setpts=N[out]')
    with tempfile.TemporaryDirectory(dir=args.out_dir,prefix=f'.{name}-') as staging:
        path=Path(staging)/metadata['file']
        subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','2','-i',str(initial),
                        '-threads','2','-i',str(stem),'-filter_complex_threads','1','-filter_complex',graph,
                        '-map','[out]','-an','-fps_mode','passthrough','-c:v','libx265','-profile:v','main10',
                        '-pix_fmt','yuv420p10le','-preset','fast','-crf','7','-x265-params',
                        'pools=2:frame-threads=1:rc-lookahead=12:log-level=error','-tag:v','hvc1','-movflags','+faststart',
                        *FIELD_COLOR,str(path)],check=True)
        output=args.out_dir/metadata['file']
        path.replace(output)
    detail=json.loads((args.before/f'{name}.json').read_text())
    tail=json.loads((args.tail/f'{name}.json').read_text())
    reports=detail['frames'][1:prefix+1]+tail['frames'][warmup:]
    for index,item in enumerate(reports):
        item['frame']=index
    audit_path=args.out_dir/f'{name}.json'
    audit_path.write_text(json.dumps({'grade':detail['grade'],'frames':reports},indent=2)+'\n')
    return {**metadata,'sha256':digest(output),'bytes':output.stat().st_size,'audit_sha256':digest(audit_path),
            'cadence_repair':{'before_sha256':metadata['sha256'],'tail_sha256':repair['sha256'],
                              'discarded_duplicate':0,'regenerated_frames':repair['frames']-warmup}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',type=Path,required=True)
    p.add_argument('--tail',type=Path,required=True)
    p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--negative',type=Path,required=True)
    p.add_argument('names',nargs='+',choices=('field-earth','field-trailer'))
    args=p.parse_args()
    args.out_dir.mkdir(parents=True,exist_ok=True)
    destination=args.out_dir/'manifest.json'
    manifest=json.loads((args.before/'manifest.json').read_text())
    manifest['clips']=json.loads(destination.read_text())['clips'] if destination.exists() else {}
    for name in args.names:
        manifest['clips'][name]=copy_scene(name,args)
        path=args.out_dir/'.manifest.json'
        path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
        path.replace(destination)
        print(name,'відновлено часовий ряд',flush=True)


if __name__=='__main__':
    main()
