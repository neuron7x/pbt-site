#!/usr/bin/env python3
"""Побайтово відновити UHD-префікс і приєднати рендер відсутніх кадрів."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import av

from field_restore import CUTS
from media import digest

FRAME = Fraction(1, 30)


def parameters(stream):
    data = stream.codec_context.extradata
    result = {}
    offset = 23
    for _ in range(data[22]):
        kind = data[offset] & 63
        count = int.from_bytes(data[offset + 1:offset + 3], 'big')
        offset += 3
        for _ in range(count):
            size = int.from_bytes(data[offset:offset + 2], 'big')
            if kind in (32, 33, 34):
                result.setdefault(kind, []).append(data[offset + 2:offset + 2 + size])
            offset += 2 + size
    if offset != len(data) or set(result) != {32, 33, 34}:
        raise ValueError('Неповні параметри HEVC')
    return result


def packets(container):
    return (packet for packet in container.demux(video=0) if packet.size)


def frame_index(ticks, time_base):
    value = ticks * time_base / FRAME
    if value.denominator != 1:
        raise ValueError('Некратний кадру таймкод')
    return int(value)


def timeline(container, count):
    stamps = [(frame_index(p.pts, p.time_base), frame_index(p.dts, p.time_base), p.is_keyframe)
              for p in packets(container)]
    pts0 = min(pts for pts, _, _ in stamps)
    dts0 = stamps[0][1]
    if (sorted(pts for pts, _, _ in stamps) != list(range(pts0, pts0 + count))
            or [dts for _, dts, _ in stamps] != list(range(dts0, dts0 + count))
            or stamps[0] != (pts0, dts0, True)
            or any(pts < dts for pts, dts, _ in stamps)):
        raise ValueError('Неповна або нерівномірна послідовність HEVC')
    return pts0, dts0


def restore(args):
    name = args.tail.stem
    start, end = CUTS[name]
    count = round((end - start) * 30)
    index = json.loads(args.nal_index.read_text())
    prefix_count = len(index)
    tail_count = count - prefix_count
    manifest = json.loads((args.tail.parent / 'manifest.json').read_text())
    meta = manifest['clips'][name]
    telemetry_path = args.tail.with_suffix('.json')
    telemetry = json.loads(telemetry_path.read_text())
    if (meta['frames'] != tail_count or
            [row['frame'] for row in telemetry['frames']] != list(range(prefix_count, count)) or
            digest(args.tail) != meta['sha256'] or digest(telemetry_path) != meta['audit_sha256']):
        raise ValueError('Хвіст не відповідає маніфесту та покадровому чекпойнту')
    with av.open(str(args.prefix)) as prefix, av.open(str(args.tail)) as tail:
        prefix_params = parameters(prefix.streams.video[0])
        if prefix_params != parameters(tail.streams.video[0]):
            raise ValueError('VPS/SPS/PPS відрізняються')
        pts0, dts0 = timeline(prefix, prefix_count)
        tail_pts0, tail_dts0 = timeline(tail, tail_count)
        if pts0 != 0 or pts0 - dts0 != tail_pts0 - tail_dts0:
            raise ValueError('Несумісна затримка декодера HEVC')

    args.out_dir.mkdir(parents=True, exist_ok=True)
    output = args.out_dir / args.tail.name
    audit = output.with_suffix('.json')
    if output.exists() or audit.exists() or (args.out_dir / 'manifest.json').exists():
        raise FileExistsError(output)
    stage = output.with_suffix('.staged.mp4')
    checks = []
    prefix_digest = hashlib.sha256()

    def add(container, source, offset, initial_pts, initial_dts, old=None):
        for i, packet in enumerate(packets(source)):
            payload = bytes(packet)
            if old is not None:
                record = index[i]
                old.seek(record['source_offset'])
                if old.read(record['size'] + 4) != payload:
                    raise ValueError(f'Кадр {i}: пошкоджено оригінальний mdat')
                prefix_digest.update(payload)
            elif i == 0 and ((payload[4] >> 1) & 63) not in (19, 20):
                raise ValueError('Перший кадр хвоста має бути IDR')
            pts = frame_index(packet.pts, packet.time_base) - initial_pts + offset
            dts = frame_index(packet.dts, packet.time_base) - initial_dts + offset + dts0
            checks.append((pts, dts, hashlib.sha256(payload).hexdigest()))
            result = av.Packet(payload)
            result.pts, result.dts, result.duration = pts, dts, 1
            result.time_base, result.stream = FRAME, stream
            result.is_keyframe = packet.is_keyframe
            container.mux(result)

    with av.open(str(args.prefix)) as prefix, av.open(str(args.tail)) as tail, args.interrupted.open('rb') as old:
        with av.open(str(stage), 'w', options={'movflags': '+faststart', 'avoid_negative_ts': 'disabled'}) as out:
            stream = out.add_stream_from_template(tail.streams.video[0])
            stream.codec_context.codec_tag = 'hvc1'
            stream.time_base = tail.streams.video[0].time_base
            add(out, prefix, 0, pts0, dts0, old)
            add(out, tail, prefix_count, tail_pts0, tail_dts0)

    with av.open(str(stage)) as result:
        if timeline(result, count) != (pts0, dts0) or parameters(result.streams.video[0]) != prefix_params:
            raise ValueError('Контейнер змінив параметри або початок шкали')
    with av.open(str(stage)) as result:
        for packet, expected in zip(packets(result), checks, strict=True):
            actual = (frame_index(packet.pts, packet.time_base), frame_index(packet.dts, packet.time_base),
                      hashlib.sha256(bytes(packet)).hexdigest())
            if actual != expected:
                raise ValueError(f'Мультиплексор змінив кадр {expected[0]}')
    stage.replace(output)
    telemetry['checkpoint'] = {
        'restored_frames': prefix_count, 'rendered_frames': tail_count,
        'source_mdat_packets_sha256': prefix_digest.hexdigest(),
        'prefix_metadata': 'Повні покадрові записи до паузи відсутні',
    }
    audit.write_text(json.dumps(telemetry, ensure_ascii=False, indent=2) + '\n')
    meta.update(start=start, end=end, frames=count, bytes=output.stat().st_size,
                sha256=digest(output), audit_sha256=digest(audit))
    (args.out_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(f'{name} {prefix_count}+{tail_count}={count} {meta["sha256"]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for param in ('prefix', 'tail', 'interrupted', 'nal-index', 'out-dir'):
        parser.add_argument(f'--{param}', type=Path, required=True)
    restore(parser.parse_args())
