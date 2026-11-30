#!/usr/bin/env python3
"""Порівняти з вихідною сценою і перевірити детектори контрольними дефектами."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from cinema_verify import decode, lags, match_tone, temporal
from media import digest


def roi(frames, wide, water):
    if not water:
        return frames
    height, width = frames.shape[-2:]
    first, last = (.45, .78) if wide else (.50, .86)
    return frames[:, int(height * first):int(height * last), int(width * .17):int(width * .79)]


def spatial_error(candidate, source, tone):
    flat = cv2.morphologyEx(source, cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8)) <= 5
    if flat.mean() < .02:
        raise ValueError('Мало рівних ділянок джерела для оцінки просторового шуму')
    residual = candidate.astype(np.float32) * tone[0] + tone[1] - source
    high = residual - cv2.GaussianBlur(residual, (5, 5), 1.1)
    return float(np.sqrt(np.mean(np.square(high[flat])))), flat


def compare(name, meta, args):
    count = meta['frames']
    wide = meta['width'] > meta['height']
    is_water = 'water' in name
    original = args.field_dir / meta['source']
    current_file = args.master_dir / meta['file']
    baseline = args.prior_dir / meta['file']
    if digest(original) != meta['source_sha256'] or digest(current_file) != meta['sha256']:
        raise ValueError('SHA-256 джерела або майстра не збігається')
    source = decode(original, count, wide, start=meta['start'])
    current = decode(current_file, count, wide)
    prior = decode(baseline, count, wide)
    transform = match_tone(current, source)
    shift = int(np.argmin(lags(prior, source, match_tone(prior, source)))) - 3
    start = max(0, shift)
    common = count - abs(shift)
    offset = max(0, -shift)
    source_slice = slice(start, start + common)
    prior_slice = slice(offset, offset + common)
    prior_tone = match_tone(prior[prior_slice], source[source_slice])

    clean_delta, clean_dupes = temporal(current, source, transform)
    old_delta, _ = temporal(prior[prior_slice], source[source_slice], prior_tone)
    limit = float(np.percentile(old_delta, 99) + .25)
    seam = None
    scene_audit = json.loads(current_file.with_suffix('.json').read_text())
    if 'checkpoint' in scene_audit:
        frame = scene_audit['checkpoint']['restored_frames']
        window = slice(frame - 4, frame + 3)
        error = clean_delta[window]
        local_ref = old_delta[frame - 4 - start:frame + 3 - start]
        envelope = np.maximum(limit, np.array([
            max(old_delta[max(0, i - start - 2):i - start + 3]) + 1
            for i in range(frame - 4, frame + 3)
        ]))
        seam = {'first_restored_frame': frame, 'indices': list(range(frame - 3, frame + 4)),
                'delta_Y': error.tolist(), 'baseline_Y': local_ref.tolist(),
                'limit_Y': envelope.tolist(), 'passes': bool(np.all(error <= envelope))}

    shifted = np.roll(current, 3, axis=0)
    original_lag = int(np.argmin(lags(current, source, transform))) - 3
    injected_lag = int(np.argmin(lags(shifted, source, transform))) - 3
    motion = np.abs(np.diff(source.astype(np.float32), axis=0)).mean(axis=(1, 2))
    duplicate_at = 1 + int(np.argmax(motion[9:-10])) + 9
    duplicated = current.copy()
    duplicated[duplicate_at] = duplicated[duplicate_at - 1]
    _, injected_dupes = temporal(duplicated, source, transform)
    cropped = roi(current, wide, is_water)
    reference = roi(source, wide, is_water)
    old_roi, _ = temporal(roi(prior, wide, is_water)[prior_slice], reference[source_slice], prior_tone)
    clean_roi, _ = temporal(cropped, reference, transform)
    flicker_limit = float(np.percentile(old_roi, 99) + .25)
    signs = np.where(np.arange(count) % 2, 8, -8).astype(np.int16)[:, None, None]
    flashing = np.clip(cropped.astype(np.int16) + signs, 0, 255).astype(np.uint8)
    injected_roi, _ = temporal(flashing, reference, transform)
    clean_flicker = float(np.percentile(clean_roi[start:start + common - 1], 99))
    injected_flicker = float(np.percentile(injected_roi[start:start + common - 1], 99))

    src_native = decode(original, count, wide, start=meta['start'], spatial=True)
    prior_native = decode(baseline, count, wide, spatial=True)
    current_native = decode(current_file, count, wide, spatial=True)
    generator = np.random.default_rng(20261130)
    spatial = []
    for i in range(start, start + common):
        clean, _ = spatial_error(current_native[i], src_native[i], transform)
        old, _ = spatial_error(prior_native[i - start + offset], src_native[i], prior_tone)
        spatial.append([clean, old])
    clean_noise, old_noise = np.percentile(np.asarray(spatial), 95, axis=0)
    noise_limit = float(old_noise + .5)
    injected_samples = []
    for i in range(start + 9, start + common - 9, 10):
        _, flat = spatial_error(current_native[i], src_native[i], transform)
        noise = generator.choice(np.array([-7, 7], dtype=np.int16), size=flat.shape)
        altered = np.clip(current_native[i].astype(np.int16) + noise * flat, 0, 255).astype(np.uint8)
        measured, _ = spatial_error(altered, src_native[i], transform)
        injected_samples.append(measured)
    injected_noise = float(np.min(injected_samples))

    passed = {'alignment': original_lag == 0, 'duplicates': len(clean_dupes) == 0,
              'flicker': clean_flicker <= flicker_limit, 'flat_noise': bool(clean_noise <= noise_limit)}
    controls = {'shift': injected_lag == -3, 'duplicate': duplicate_at in injected_dupes,
                'flicker': injected_flicker > flicker_limit, 'flat_noise': injected_noise > noise_limit}
    return {'sha256': meta['sha256'], 'frames': count, 'clean_passes': passed,
            'injected_defects_detected': {key: bool(value) for key, value in controls.items()},
            'clean_lag': original_lag, 'injected_lag': injected_lag, 'duplicated_frame': duplicate_at,
            'flicker_p99_Y': [clean_flicker, flicker_limit, injected_flicker],
            'flat_noise_Y': [float(clean_noise), noise_limit, injected_noise],
            'noise_trials': len(injected_samples), 'noise_seed': 20261130, 'seam': seam}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('field-dir', 'prior-dir', 'master-dir', 'report'):
        parser.add_argument(f'--{option}', type=Path, required=True)
    parser.add_argument('--only', nargs='+')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    clips = json.loads((args.master_dir / 'manifest.json').read_text())['clips']
    results = {}
    for name in args.only or clips:
        result = compare(name, clips[name], args)
        results[name] = result
        args.report.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
        print(name, result['clean_passes'], result['injected_defects_detected'], result['seam'], flush=True)
    if not all(all(result['clean_passes'].values()) and all(result['injected_defects_detected'].values())
               and (result['seam'] is None or result['seam']['passes']) for result in results.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
