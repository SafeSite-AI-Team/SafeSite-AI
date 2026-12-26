"""Deterministic image quality inspection powered by OpenCV and NumPy."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .hashing import compute_dhash


@dataclass(frozen=True, slots=True)
class ImageQualityResult:
    """Quality diagnostics for a single raw image file."""

    width: int
    height: int
    dhash: str
    blur_laplacian: float
    brightness_mean: float
    contrast_std: float
    quality_ok: bool
    flags: tuple[str, ...]


def inspect_image_quality(
    image_path: Path,
    *,
    min_width: int = 320,
    min_height: int = 240,
    min_blur: float = 40.0,
    min_brightness: float = 25.0,
    max_brightness: float = 235.0,
    min_contrast: float = 12.0,
    max_aspect_ratio: float = 3.5,
) -> ImageQualityResult:
    """Check readability, resolution, sharpness, exposure, contrast, and aspect ratio."""
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None or img.size == 0 or img.ndim < 2:
        return ImageQualityResult(
            width=0,
            height=0,
            dhash="",
            blur_laplacian=0.0,
            brightness_mean=0.0,
            contrast_std=0.0,
            quality_ok=False,
            flags=("CORRUPT_OR_UNREADABLE",),
        )

    height, width = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    dhash = compute_dhash(gray)

    flags: list[str] = []
    if width < min_width or height < min_height:
        flags.append("LOW_RESOLUTION")
    if blur < min_blur:
        flags.append("BLURRY")
    if brightness < min_brightness:
        flags.append("TOO_DARK")
    elif brightness > max_brightness:
        flags.append("OVEREXPOSED")
    if contrast < min_contrast:
        flags.append("LOW_CONTRAST")
    ratio = max(width / max(height, 1), height / max(width, 1))
    if ratio > max_aspect_ratio:
        flags.append("EXTREME_ASPECT_RATIO")

    return ImageQualityResult(
        width=int(width),
        height=int(height),
        dhash=dhash,
        blur_laplacian=round(blur, 2),
        brightness_mean=round(brightness, 2),
        contrast_std=round(contrast, 2),
        quality_ok=len(flags) == 0,
        flags=tuple(flags),
    )
