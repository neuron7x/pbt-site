#!/usr/bin/env python3
"""Створює 10-бітну PQ-похідну SDR-майстра з опорним білим 203 ніт."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import tempfile


REFERENCE_WHITE_NITS = 203
SDR_COLOR = {
    'pix_fmt': 'yuv420p10le',
    'color_range': 'tv',
    'color_primaries': 'bt709',
    'color_transfer': 'bt709',
    'color_space': 'bt709',
}
PQ_VIDEO = {
    'codec_name': 'hevc',
    'profile': 'Main 10',
    'codec_tag_string': 'hvc1',
    'pix_fmt': 'yuv420p10le',
    'color_range': 'tv',
    'color_primaries': 'bt2020',
    'color_transfer': 'smpte2084',
    'color_space': 'bt2020nc',
}

# ITU-R BT.2408-8 §5.1.2. Вихід SDR заданий для дисплея Rec.1886.
# Степенева функція переводить кодові значення в відносне світло дисплея.
DISPLAY_LINEAR = 'maxval*pow(val/maxval,2.4)'
PQ_FILTER = (
    'zscale=pin=bt709:tin=bt709:min=bt709:rin=limited:'
    'p=bt709:t=bt709:m=gbr:r=full,format=gbrp16le,'
    f"lutrgb=r='{DISPLAY_LINEAR}':g='{DISPLAY_LINEAR}':b='{DISPLAY_LINEAR}',"
    'zscale=pin=bt709:tin=linear:min=gbr:rin=full:'
    f'p=bt2020:t=smpte2084:m=bt2020nc:r=limited:npl={REFERENCE_WHITE_NITS}:'
    'd=error_diffusion,format=yuv420p10le'
)


def probe(path):
    """Декодує всі кадри й повертає характеристики та часові мітки."""
    fields = ('codec_type,codec_name,profile,codec_tag_string,width,height,sample_aspect_ratio,'
              'time_base,avg_frame_rate,nb_read_frames,pix_fmt,color_range,color_primaries,color_transfer,color_space')
    result = subprocess.run(
        ['ffprobe', '-v', 'error', '-threads', '1', '-count_frames', '-show_frames',
         '-show_entries', f'stream={fields}:frame=best_effort_timestamp', '-of', 'json', str(path)],
        check=True, capture_output=True, text=True,
    )
    if result.stderr.strip():
        raise ValueError(f'{path}: помилка декодування: {result.stderr.strip()}')
    data = json.loads(result.stdout)
    streams = data['streams']
    if len(streams) != 1 or streams[0].get('codec_type') != 'video':
        raise ValueError(f'{path}: потрібен один відеопотік без додаткових доріжок')
    video = streams[0]
    timestamps = [int(frame['best_effort_timestamp']) for frame in data['frames']]
    if (not timestamps or len(timestamps) != int(video.get('nb_read_frames', 0))
            or Fraction(video.get('avg_frame_rate', '0')) <= 0):
        raise ValueError(f'{path}: відсутні декодовані кадри або частота кадрів')
    if any(first >= second for first, second in zip(timestamps, timestamps[1:])):
        raise ValueError(f'{path}: часові мітки кадрів не зростають')
    time_base = Fraction(video['time_base'])
    return video, [(timestamp - timestamps[0]) * time_base for timestamp in timestamps]


def require_fields(video, expected, path):
    differences = [f'{key}={video.get(key)} (очікувано {value})'
                   for key, value in expected.items() if video.get(key) != value]
    if differences:
        raise ValueError(f'{path}: ' + ', '.join(differences))


def geometry(video):
    aspect = video.get('sample_aspect_ratio', '1:1')
    return video['width'], video['height'], Fraction(aspect.replace(':', '/'))


def export(source, destination):
    source = source.resolve(strict=True)
    destination = destination.absolute()
    if destination.suffix.lower() != '.mp4':
        raise ValueError('Вихід має бути файлом MP4')
    if destination.exists() or destination.is_symlink():
        raise ValueError(f'{destination}: вихідний шлях уже зайнято')
    original, source_timeline = probe(source)
    require_fields(original, SDR_COLOR, source)
    width, height, aspect = geometry(original)
    if sorted((width, height)) != [2160, 3840] or aspect != 1:
        raise ValueError(f'{source}: потрібна геометрія UHD із квадратними пікселями')
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.cinema-pq-') as staging:
        rendered = Path(staging) / 'preview.mp4'
        subprocess.run([
            'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads', '1', '-i', str(source),
            '-map', '0:v:0', '-map_metadata', '-1', '-map_chapters', '-1', '-filter_threads', '1',
            '-vf', PQ_FILTER, '-fps_mode', 'passthrough', '-c:v', 'libx265', '-threads', '3',
            '-preset', 'medium', '-crf', '10', '-profile:v', 'main10', '-pix_fmt', 'yuv420p10le',
            '-x265-params', 'pools=2:frame-threads=1:rc-lookahead=12:log-level=error', '-tag:v', 'hvc1',
            '-color_range', 'tv', '-color_primaries', 'bt2020', '-color_trc', 'smpte2084',
            '-colorspace', 'bt2020nc', '-movflags', '+faststart',
            '-metadata', f'comment=PQ-похідна SDR. Опорний білий {REFERENCE_WHITE_NITS} ніт.',
            str(rendered),
        ], check=True)
        output, output_timeline = probe(rendered)
        require_fields(output, PQ_VIDEO, rendered)
        frames = int(original['nb_read_frames'])
        rate = Fraction(original['avg_frame_rate'])
        if (geometry(output) != geometry(original) or output_timeline != source_timeline
                or Fraction(output['avg_frame_rate']) != rate):
            raise ValueError(f'{rendered}: геометрія або часові мітки кадрів змінилися')
        # Жорстке посилання публікує готовий файл атомарно та відхиляє захоплення імені іншим процесом.
        destination.hardlink_to(rendered)
    return {
        'file': str(destination), 'width': width, 'height': height, 'frames': frames,
        'fps': str(rate), 'reference_white_nits': REFERENCE_WHITE_NITS, 'conversion': 'Rec.709 SDR → PQ',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='10-бітний SDR-майстер UHD')
    parser.add_argument('destination', type=Path, help='шлях до нового PQ MP4')
    args = parser.parse_args()
    try:
        result = export(args.source, args.destination)
    except (OSError, ValueError, KeyError, ZeroDivisionError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'cinema_pq: {error}\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
