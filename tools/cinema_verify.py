#!/usr/bin/env python3
"""Покадровий аудит UHD відносно тих самих таймкодів і попереднього майстра."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from media import digest


def decode(path, count, wide, start=None, spatial=False):
    w,h = (640,360) if spatial else (256,144)
    if not wide:
        w,h = h,w
    args = ['ffmpeg','-nostdin','-v','error','-xerror','-threads','1','-filter_threads','1']
    if start is not None:
        args += ['-ss',str(start)]
    filters = [ 'colorspace=all=bt709:range=tv:format=yuv420p' ]
    if start is not None:
        filters.append('fps=30')
    filters.extend((f'scale={w}:{h}:flags=area','format=yuv420p','extractplanes=y'))
    args += ['-i',str(path),'-an','-map','0:v:0','-vf',','.join(filters),'-fps_mode','passthrough']
    if start is not None:
        args += ['-frames:v',str(count)]
    result=np.frombuffer(subprocess.check_output(args+['-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(-1,h,w)
    if len(result)!=count:
        raise ValueError(f'{path}: {len(result)} ≠ {count} кадрів')
    return result


def match_tone(candidate,source):
    compact=candidate[::8,::6,::6].ravel().astype(np.float32)
    reference=source[::8,::6,::6].ravel().astype(np.float32)
    coeff=np.linalg.lstsq(np.stack((compact,np.ones_like(compact)),axis=1),reference,rcond=None)[0]
    return [float(x) for x in coeff]


def temporal(candidate,source,tone):
    matched=candidate.astype(np.float32)*tone[0]+tone[1]
    source=source.astype(np.float32)
    original=np.diff(source,axis=0)
    output=np.diff(matched,axis=0)
    error=np.abs(output-original).mean(axis=(1,2))
    duplicates=1+np.flatnonzero((np.abs(output).mean(axis=(1,2)) < .08)&(np.abs(original).mean(axis=(1,2)) > .75))
    return error,duplicates


def lags(candidate,source,tone):
    def highpass(frames):
        x=frames.astype(np.float32)
        return np.array([a-cv2.GaussianBlur(a,(5,5),1.1) for a in x])
    c=highpass(candidate)*tone[0]
    s=highpass(source)
    motion=np.abs(np.diff(source.astype(np.float32),axis=0)).mean(axis=(1,2))
    indices=np.arange(3,len(s)-3)
    indices=indices[motion[indices-1]>=np.quantile(motion,.75)]
    if len(indices)<16:
        raise ValueError('Мало рухомих кадрів для перевірки часового зсуву')
    return [float(np.abs(c[indices-lag]-s[indices]).mean()) for lag in range(-3,4)]


def halo(candidate,source,transform):
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7))
    values=[]
    for a,b in zip(candidate,source):
        ref=b.astype(np.float32)
        decoded=a.astype(np.float32)*transform[0]+transform[1]
        mask=cv2.morphologyEx(ref,cv2.MORPH_GRADIENT,np.ones((3,3),np.uint8))>=10
        mask=cv2.dilate(mask.astype(np.uint8),kernel).astype(bool)
        if np.count_nonzero(mask)<1000:
            raise ValueError('Недостатня кількість контурів')
        violation=np.maximum(decoded-cv2.dilate(ref,kernel),cv2.erode(ref,kernel)-decoded)
        values.append(float(np.percentile(np.maximum(violation[mask],0),95)))
    return np.array(values)


def track_stats(path,meta):
    result=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']
    expected={'codec_name':'hevc','width':meta['width'],'height':meta['height'],'pix_fmt':'yuv420p10le',
              'color_space':'bt709','color_primaries':'bt709','color_transfer':'bt709','color_range':'tv','avg_frame_rate':'30/1'}
    if len(result)!=1 or any(result[0].get(k)!=v for k,v in expected.items()):
        raise ValueError(f'{path}: кодек, геометрія, кадрування або колір не збігаються')
    duration=float(result[0]['duration'])
    if abs(duration-meta['frames']/30)>1e-4:
        raise ValueError(f'{path}: тривалість не збігається')
    packets=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
                       '-show_packets','-show_entries','packet=pts','-of','json',str(path)]))['packets']
    pts=sorted(int(packet['pts']) for packet in packets)
    time_base=Fraction(result[0]['time_base'])
    if len(pts)!=meta['frames'] or any(value*time_base != Fraction(i,30) for i,value in enumerate(pts)):
        raise ValueError(f'{path}: нерівний крок PTS або відсутній кадр')
    return expected


def validate(name,meta,args):
    path=args.master_dir/meta['file']
    source_path=args.field_dir/meta['source']
    baseline_path=args.prior_dir/meta['file']
    if digest(path)!=meta['sha256'] or digest(source_path)!=meta['source_sha256']:
        raise ValueError(f'{name}: SHA-256 не збігається')
    format_details=track_stats(path,meta)
    n=meta['frames']; wide=meta['width']>meta['height']
    src=decode(source_path,n,wide,start=meta['start'])
    prior=decode(baseline_path,n,wide)
    current=decode(path,n,wide)
    current_transform=match_tone(current,src)
    error,duplicates=temporal(current,src,current_transform)
    # Синхронізуємо лише попередній майстер для порівняння, бо старий FFmpeg міг вставити початковий дубль.
    ref_lag=int(np.argmin(lags(prior,src,match_tone(prior,src))))-3
    old_start,src_start=max(0,-ref_lag),max(0,ref_lag)
    common=n-abs(ref_lag)
    old_slice=slice(old_start,old_start+common)
    src_slice=slice(src_start,src_start+common)
    ref_source=src[src_slice]
    base_transform=match_tone(prior[old_slice],ref_source)
    base,_=temporal(prior[old_slice],ref_source,base_transform)
    common_error=error[src_start:src_start+common-1]
    base_p95,base_p99=np.percentile(base,(95,99))
    p95,p99=np.percentile(common_error,(95,99))
    local=np.pad(base,2,mode='edge')
    envelope=np.max(np.lib.stride_tricks.sliding_window_view(local,5),axis=1)
    envelope=np.pad(envelope,(src_start,n-src_start-common),mode='edge')
    flagged=1+np.flatnonzero(error>np.maximum(base_p99+.25,envelope+1.0))
    lag=lags(current,src,current_transform)
    black=np.flatnonzero((current<=38).mean(axis=(1,2))>.98)
    native_edges=decode(source_path,n,wide,start=meta['start'],spatial=True)
    overshoot_base=halo(decode(baseline_path,n,wide,spatial=True)[old_slice],native_edges[src_slice],base_transform)
    overshoot=halo(decode(path,n,wide,spatial=True),native_edges,current_transform)
    overshoot_delta=float(np.percentile(overshoot[src_slice]-overshoot_base,95))
    status={'count':n,'decoded_sha256':meta['sha256'],'tracks':format_details,
            'temporal_Y_p95_p99':[float(p95),float(p99)], 'baseline_Y_p95_p99':[float(base_p95),float(base_p99)],
            'temporal_frames_over_envelope':flagged.tolist(),'duplicate_frames':duplicates.tolist(),
            'black_frames':black.tolist(),'lag_errors':lag,'baseline_lag':ref_lag,'matched_frames':common,
            'halo_p95_delta':overshoot_delta,'tone_fit':current_transform}
    status['passes']={'temporal':bool(p95<=base_p95+.25 and p99<=base_p99+.25 and not len(flagged)),
                      'alignment':int(np.argmin(lag))==3,
                      'continuity':not(len(duplicates) or len(black)),
                      'halo':overshoot_delta<=.75}
    if 'water' in name:
        height,width=src.shape[-2:]
        y0,y1=(.45,.78) if wide else (.50,.86)
        region=(slice(None),slice(int(height*y0),int(height*y1)),slice(int(width*.17),int(width*.79)))
        region_error,_=temporal(current[region][src_slice],src[region][src_slice],current_transform)
        region_base,_=temporal(prior[region][old_slice],src[region][src_slice],base_transform)
        region_p=np.percentile(region_error,(95,99))
        region_q=np.percentile(region_base,(95,99))
        status['water_roi_Y_p95_p99']=region_p.tolist()
        status['water_roi_baseline_Y_p95_p99']=region_q.tolist()
        status['passes']['water_roi']=bool(np.all(region_p<=region_q+.25))
    return status


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--field-dir',type=Path,required=True)
    parser.add_argument('--prior-dir',type=Path,required=True)
    parser.add_argument('--master-dir',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--only',nargs='+')
    args=parser.parse_args()
    cv2.setNumThreads(1)
    clips=json.loads((args.master_dir/'manifest.json').read_text())['clips']
    results={}
    for name in args.only or clips:
        results[name]=validate(name,clips[name],args)
        print(name,results[name]['passes'],flush=True)
    args.report.write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    if not all(all(result['passes'].values()) for result in results.values()):
        raise SystemExit(1)


if __name__=='__main__':
    main()
