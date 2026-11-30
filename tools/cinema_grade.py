"""Керований грейд SDR-відео у просторі ACEScg, OpenColorIO 2.5 / ACES 2.0."""
import numpy as np
import PyOpenColorIO as ocio
import torch
from torch.nn import functional as F

CONFIG = 'studio-config-v4.0.0_aces-v2.0_ocio-v2.5'
DISPLAY = 'Rec.1886 Rec.709 - Display'
VIEW = 'ACES 2.0 - SDR 100 nits (Rec.709)'
LUMA = np.array((0.2722287, 0.6740818, 0.0536895), dtype=np.float32)


def processors(view):
    config = ocio.Config.CreateFromBuiltinConfig(CONFIG)
    transform = ocio.DisplayViewTransform(src='ACEScg', display=DISPLAY, view=view)
    inverse = config.getProcessor(transform, ocio.TRANSFORM_DIR_INVERSE).getDefaultCPUProcessor()
    forward = config.getProcessor(transform).getDefaultCPUProcessor()
    return inverse, forward


def make_lut(exposure, saturation, contrast, points=49):
    # Вхід є display-referred. Перевіряємо інверсію ODT на нейтральних і колірних зразках.
    levels = np.linspace(0.04, 0.96, 13, dtype=np.float32)
    neutral = np.stack((levels, levels, levels), axis=-1)
    colors = np.array(((.75,.58,.12),(.11,.39,.13),(.13,.51,.70),(.67,.32,.14),(.75,.75,.72)), dtype=np.float32)
    reference = np.concatenate((neutral, colors))
    view = VIEW
    inverse, forward = processors(view)
    roundtrip = reference.copy()
    inverse.applyRGB(roundtrip)
    forward.applyRGB(roundtrip)
    error = float(np.max(np.abs(reference - roundtrip)))
    if not np.isfinite(error) or error > 0.02:
        view = 'Un-tone-mapped'
        inverse, forward = processors(view)
        roundtrip = reference.copy()
        inverse.applyRGB(roundtrip)
        forward.applyRGB(roundtrip)
        error = float(np.max(np.abs(reference - roundtrip)))
        if not np.isfinite(error) or error > 0.02:
            raise ValueError('Невалідна інверсія Rec.709 ↔ ACEScg')
    scale = np.linspace(0, 1, points, dtype=np.float32)
    b, g, r = np.meshgrid(scale, scale, scale, indexing='ij')
    cube = np.ascontiguousarray(np.stack((r,g,b), axis=-1))
    inverse.applyRGB(cube)
    # Статичний грейд на всю сцену. Експозиція та насиченість відносно лінійної яскравості AP1.
    cube *= 2**exposure
    light = np.sum(cube * LUMA, axis=-1, keepdims=True)
    contrast_gain = 2 ** (contrast * np.tanh(np.log2(np.maximum(light, .001) / .18)))
    cube[:] = (light + saturation * (cube-light)) * contrast_gain
    forward.applyRGB(cube)
    if not np.isfinite(cube).all():
        raise ValueError('Грейд містить нечислові значення')
    clipping = np.mean((cube > 1.0005) | (cube < -.0005))
    lut = torch.from_numpy(cube.clip(0,1)).permute(3,0,1,2)[None].to('cuda', dtype=torch.float16).contiguous()
    return lut, {'config':CONFIG, 'display':DISPLAY, 'view':view, 'roundtrip_max':error,
                 'grid':points, 'grid_outside_gamut':float(clipping), 'exposure_stops':exposure,
                 'saturation':saturation, 'contrast':contrast}


def apply_lut(image, lut):
    coordinates = image.permute(0,2,3,1).unsqueeze(1).clamp(0,1).mul(2).sub(1)
    return F.grid_sample(lut, coordinates, mode='bilinear', padding_mode='border', align_corners=True).squeeze(2)
