"""Мережа ×2 із Real-ESRGAN. Архітектура RRDBNet від BasicSR (Apache-2.0)."""
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

from media import digest

RRDB_SHA256 = '49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb'
RRDB_PATH = Path.home() / '.cache/realesrgan/RealESRGAN_x2plus.pth'


class DenseBlock(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv2d(64, 32, 3, padding=1)
        self.conv2 = nn.Conv2d(96, 32, 3, padding=1)
        self.conv3 = nn.Conv2d(128, 32, 3, padding=1)
        self.conv4 = nn.Conv2d(160, 32, 3, padding=1)
        self.conv5 = nn.Conv2d(192, 64, 3, padding=1)

    def forward(self, source):
        features = [source]
        for layer in (self.conv1, self.conv2, self.conv3, self.conv4):
            features.append(F.leaky_relu(layer(torch.cat(features, 1)), 0.2, inplace=True))
        return source + self.conv5(torch.cat(features, 1)) * 0.2


class ResidualBlock(nn.Module):
    def __init__(self):
        super().__init__()
        self.rdb1 = DenseBlock()
        self.rdb2 = DenseBlock()
        self.rdb3 = DenseBlock()

    def forward(self, source):
        return source + self.rdb3(self.rdb2(self.rdb1(source))) * 0.2


class RRDB2(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv_first = nn.Conv2d(12, 64, 3, padding=1)
        self.body = nn.Sequential(*(ResidualBlock() for _ in range(23)))
        self.conv_body = nn.Conv2d(64, 64, 3, padding=1)
        self.conv_up1 = nn.Conv2d(64, 64, 3, padding=1)
        self.conv_up2 = nn.Conv2d(64, 64, 3, padding=1)
        self.conv_hr = nn.Conv2d(64, 64, 3, padding=1)
        self.conv_last = nn.Conv2d(64, 3, 3, padding=1)

    def forward(self, source):
        features = self.conv_first(F.pixel_unshuffle(source, 2))
        features = features + self.conv_body(self.body(features))
        for layer in (self.conv_up1, self.conv_up2):
            features = F.leaky_relu(layer(F.interpolate(features, scale_factor=2, mode='nearest')), 0.2, inplace=True)
        return self.conv_last(F.leaky_relu(self.conv_hr(features), 0.2, inplace=True))


def load_rrdb(weights):
    if digest(weights) != RRDB_SHA256:
        raise ValueError(f'{weights}: не збігається SHA-256')
    checkpoint = torch.load(weights, map_location='cpu', weights_only=True)
    model = RRDB2()
    model.load_state_dict(checkpoint['params_ema'])
    return model.eval().to(device='cuda', dtype=torch.float16, memory_format=torch.channels_last)
