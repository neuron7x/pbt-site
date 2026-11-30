#!/usr/bin/env python3
"""Відновлення UHD із польової зйомки. CUDA, FFmpeg, OpenCV і OpenColorIO 2.5."""
import argparse
from contextlib import nullcontext
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import tempfile

import cv2
import numpy as np
import torch
from torch.nn import functional as F

from cinema_grade import apply_lut, make_lut
from cinema_models import RRDB_PATH, RRDB_SHA256, load_rrdb
from field_restore import CUTS, FFMPEG, PREFILTER
from media import FIELD_COLOR, FIELD_SOURCES, digest
from sr import WEIGHTS, load

# Одне експозиційне рішення на сцену, без покадрового підгону.
GRADES = {'field-earth': (0.075, 0.99, 0.065), 'field-trailer': (0.0, 1.00, 0.09),
          'field-water-wide': (0.01, 0.98, 0.035), 'field-water-tall': (0.045, 0.985, 0.02)}
TEMPORAL_LIMITS = {'field-earth': 1.35, 'field-trailer': 1.20,
                   'field-water-wide': 1.60, 'field-water-tall': 1.95}
LUMA = (0.2126, 0.7152, 0.0722)
UHD_SCALE = 3


def luma(image):
    return sum(coef * image[:, index:index+1] for index, coef in enumerate(LUMA))


def rescale(image, size):
    return F.interpolate(image, size=size, mode='bicubic', align_corners=False)


def proxy(image, size):
    return F.interpolate(luma(image), size=size, mode='area')


def score(source, candidate):
    """Похибка яскравості та контурів після проєкції на сітку джерела."""
    measured = proxy(candidate, source.shape[-2:]).float()
    delta = measured - source
    edge = (delta[..., 1:] - delta[..., :-1]).abs().mean()
    return float((delta.abs().mean() + 0.35 * edge) * 255)


@dataclass
class Frame:
    source: torch.Tensor
    detail: torch.Tensor
    fine: torch.Tensor
    small: np.ndarray
    check: torch.Tensor
    report: dict


class Restoration:
    def __init__(self, rrdb, compact, width, height):
        self.rrdb = rrdb
        self.compact = compact
        self.width = width
        self.height = height
        self.detail_size = (height*2, width*2)
        self.uhd_size = (height*UHD_SCALE, width*UHD_SCALE)
        self.small_size = (height//3, width//3)
        self.check_size = (height//5, width//5)
        self.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        sy, sx = self.small_size
        self.px, self.py = np.meshgrid(np.arange(sx, dtype=np.float32), np.arange(sy, dtype=np.float32))
        self.axes = torch.from_numpy(np.stack((self.px,self.py), axis=-1)).to('cuda', dtype=torch.float32)

    def frame(self, raw):
        data = np.frombuffer(raw, dtype=np.uint8).reshape(1,self.height,self.width,3).copy()
        source = torch.from_numpy(data).to('cuda',dtype=torch.float16).permute(0,3,1,2) / 255
        check = proxy(source,self.check_size).float()
        small = (proxy(source,self.small_size)[0,0]*255).round().byte().cpu().numpy()
        base = rescale(source,self.detail_size).clamp(0,1)
        neural4 = self.compact(source).clamp(0,1)
        compact2 = F.avg_pool2d(neural4,2)
        rrdb2 = self.rrdb(source).clamp(0,1)
        reference = luma(source).float()
        compact_score = score(reference, compact2)
        rrdb_score = score(reference, rrdb2)
        retry = rrdb_score > compact_score + 1.35
        if retry:
            mirrored = self.rrdb(source.flip(-1).contiguous(memory_format=torch.channels_last)).flip(-1).clamp(0,1)
            candidate = (rrdb2+mirrored)*0.5
            candidate_score = score(reference,candidate)
            if candidate_score < rrdb_score:
                rrdb2, rrdb_score = candidate, candidate_score
        # Скидаємо вагу кандидата плавно при розбіжності з формою та яскравістю джерела.
        weight = max(0.0, min(.68, .60 - .30*(rrdb_score - compact_score)))
        direct_uhd = F.interpolate(neural4,size=self.uhd_size,mode='area')
        fine = (direct_uhd-rescale(compact2,self.uhd_size)).clamp(-.022,.022)
        detail = (compact2.lerp(rrdb2,weight)-base).clamp(-.11,.11) * .82
        return Frame(source,detail,fine,small,check,{'rrdb_weight':weight,'rrdb_score':rrdb_score,
                     'compact_score':compact_score,'regenerated_mirror':retry})

    def warp(self, current, neighbor):
        # Вага вимагає фотометричної згоди й повернення оптичного потоку до вихідної точки.
        flow = self.flow.calc(current.small,neighbor.small,None)
        inverse = self.flow.calc(neighbor.small,current.small,None)
        x,y = self.px+flow[...,0], self.py+flow[...,1]
        back = cv2.remap(inverse,x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
        pixel = cv2.remap(neighbor.small,x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        roundtrip = np.linalg.norm(flow+back,axis=-1)
        change = np.abs(pixel.astype(np.int16)-current.small)
        sy,sx = self.small_size
        visible = (x>=0)&(x<sx-1)&(y>=0)&(y<sy-1)
        trust = visible * np.clip(1-roundtrip/.95,0,1) * np.clip(1-change/15,0,1)
        delta = torch.from_numpy(flow).to('cuda',dtype=torch.float32)
        grid = self.axes + delta
        grid = torch.stack((2*grid[...,0]/(sx-1)-1,2*grid[...,1]/(sy-1)-1),dim=-1)
        grid = F.interpolate(grid.permute(2,0,1)[None],size=self.detail_size,mode='bilinear',align_corners=True)
        warped = F.grid_sample(neighbor.detail,grid.permute(0,2,3,1).to(neighbor.detail.dtype),
                               align_corners=True,padding_mode='border')
        opacity = torch.from_numpy(trust.astype(np.float32)).to('cuda',dtype=warped.dtype)[None,None]
        return warped,F.interpolate(opacity,size=self.detail_size,mode='bilinear',align_corners=True)

    def finish(self, current, previous, following, state, limit, lut):
        detail = current.detail
        total_weight = torch.ones_like(detail[:,:1])
        for neighbor in (previous,following):
            if neighbor is not None:
                aligned, trust = self.warp(current,neighbor)
                effective = trust*.40
                detail = detail+aligned*effective
                total_weight = total_weight+effective
        detail = detail/total_weight
        base = rescale(current.source,self.detail_size).clamp(0,1)
        result = (base+detail).clamp(0,1)
        delta = proxy(result,self.check_size).float()-current.check
        error = 0.0
        reduction = 1.0
        if state is not None:
            error = float((delta-state).abs().mean()*255)
            if error>limit:
                # Проблемний кадр перезбирається від тих самих виміряних пікселів.
                reduction = max(.20,limit/error)
                result = (base+detail*reduction).clamp(0,1)
                delta = proxy(result,self.check_size).float()-current.check
                error = float((delta-state).abs().mean()*255)
                if error>limit:
                    result = (base+detail*.20).clamp(0,1)
                    delta = proxy(result,self.check_size).float()-current.check
                    reduction = .20
                    error = float((delta-state).abs().mean()*255)
        uhd = (rescale(result,self.uhd_size)+current.fine*(.58*reduction)).clamp(0,1)
        picture = apply_lut(uhd,lut)
        report = {**current.report, 'temporal_residual_mae_y':error,'temporal_retry_gain':reduction}
        rgb48 = (picture.permute(0,2,3,1).float()*65535).round().int().cpu().numpy().astype('<u2').tobytes()
        return rgb48, delta, report


def decode_args(path, start, count, skip=0):
    filters = PREFILTER+',fps=30'
    if skip:
        filters += f',select=gte(n\\,{skip})'
    # Перший кадр після точного seek може мати PTS=1. Raw muxer не має вставляти дубль на PTS=0.
    return FFMPEG + ['-ss',str(start),'-i',str(path),'-map','0:v:0','-filter_threads','1','-vf',filters,
                     '-fps_mode','passthrough','-frames:v',str(count),'-f','rawvideo','-pix_fmt','rgb24','-']


def encode_args(path, width, height, checkpoint=False):
    yuv = ('format=gbrp16le,zscale=pin=bt709:tin=bt709:min=gbr:rin=full:'
           'p=bt709:t=bt709:m=bt709:r=limited:d=error_diffusion,format=yuv420p10le')
    mux = ['-movflags','+frag_every_frame+empty_moov+default_base_moof','-flush_packets','1'] if checkpoint else ['-movflags','+faststart']
    return FFMPEG + ['-f','rawvideo','-pixel_format','rgb48le','-video_size',f'{width}x{height}',
                     '-framerate','30','-i','-','-an','-filter_threads','2','-vf',yuv,'-c:v','libx265',
                     '-preset','medium','-crf','10','-profile:v','main10','-x265-params',
                     'pools=4:frame-threads=2:log-level=error',*mux,'-tag:v','hvc1',*FIELD_COLOR,str(path)]


@torch.inference_mode()
def render(name, args, rrdb, compact):
    filename, source_sha, (w,h) = FIELD_SOURCES[name]
    source = args.field_dir/filename
    if digest(source)!=source_sha:
        raise ValueError(f'{source}: не збігається SHA-256')
    start,end = CUTS[name]
    count = round((end-start)*30)
    skip = 0
    warmup = 0
    if args.sample:
        start = start+(end-start)*.43
        count = args.sample
        end = start+count/30
    if args.tail:
        skip = count-args.tail
        count = args.tail
    if args.from_frame is not None:
        if not 0 <= args.from_frame < count:
            raise ValueError(f'{name}: початковий кадр поза межами сцени')
        warmup = min(2, args.from_frame)
        skip = args.from_frame - warmup
        count -= skip
    output = args.out_dir/f'{name}.mp4'
    engine = Restoration(rrdb,compact,w,h)
    lut,grade = make_lut(*GRADES[name])
    telemetry=[]
    checkpoint = args.from_frame is not None
    if checkpoint:
        stage = args.out_dir/f'.{name}-checkpoint'
        stage.mkdir()
        workspace = nullcontext(stage)
    else:
        workspace = tempfile.TemporaryDirectory(dir=args.out_dir,prefix=f'.{name}-')
    with workspace as temporary:
        rendered = Path(temporary)/output.name
        with subprocess.Popen(decode_args(source,start,count,skip),stdout=subprocess.PIPE) as decoder, \
             subprocess.Popen(encode_args(rendered,w*UHD_SCALE,h*UHD_SCALE,checkpoint),stdin=subprocess.PIPE) as encoder:
            def read_frame():
                data = decoder.stdout.read(w*h*3)
                if len(data)!=w*h*3:
                    raise ValueError(f'{name}: декодер завершився до {count} кадрів')
                return engine.frame(data)
            previous,current,state = None,read_frame(),None
            for index in range(count):
                following = read_frame() if index+1<count else None
                picture,state,report = engine.finish(current,previous,following,state,TEMPORAL_LIMITS[name],lut)
                if index >= warmup:
                    encoder.stdin.write(picture)
                    telemetry.append({'frame':skip+index,**report})
                previous,current = current,following
                if (skip+index+1)%60==0:
                    print(f'{name}: {skip+index+1}/{skip+count}',flush=True)
            encoder.stdin.close()
            encoded,decoded = encoder.wait(),decoder.wait()
            if encoded or decoded:
                raise ValueError(f'{name}: FFmpeg exit {encoded}/{decoded}')
        rendered.replace(output)
    if checkpoint:
        stage.rmdir()
    audit = args.out_dir/f'{name}.json'
    audit.write_text(json.dumps({'grade':grade,'frames':telemetry},indent=2)+'\n',encoding='utf-8')
    return {'source':filename, 'source_sha256':source_sha, 'start':start+(skip+warmup)/30, 'end':end, 'frames':len(telemetry),
            'width':w*UHD_SCALE, 'height':h*UHD_SCALE, 'file':output.name, 'bytes':output.stat().st_size,
            'sha256':digest(output),'audit_sha256':digest(audit)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--field-dir',type=Path,required=True)
    parser.add_argument('--out-dir',type=Path,required=True)
    parser.add_argument('--rrdb-weights',type=Path,default=RRDB_PATH)
    parser.add_argument('--only',nargs='+',choices=GRADES,default=list(GRADES))
    part = parser.add_mutually_exclusive_group()
    part.add_argument('--sample',type=int,choices=range(2,13),help='коротка вибірка із середини сцен')
    part.add_argument('--tail',type=int,choices=range(8,25),help='покадрове відновлення хвоста для ремонту часових міток')
    part.add_argument('--from-frame',type=int,help='індекс першого відсутнього кадру у вибраному фрагменті')
    args=parser.parse_args()
    if not torch.cuda.is_available():
        parser.error('немає CUDA')
    args.out_dir.mkdir(exist_ok=True,parents=True)
    cv2.setNumThreads(2)
    rrdb=load_rrdb(args.rrdb_weights)
    compact=load(.38).to(memory_format=torch.channels_last)
    manifest={'scale':UHD_SCALE,'weights_sha256':{**WEIGHTS,'RealESRGAN_x2plus':RRDB_SHA256},'clips':{}}
    for name in args.only:
        print(f'{name}: UHD',flush=True)
        manifest['clips'][name]=render(name,args,rrdb,compact)
        partial=args.out_dir/'.manifest.json'
        partial.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        partial.replace(args.out_dir/'manifest.json')
        print(f'{name}: готово',flush=True)


if __name__=='__main__':
    main()
