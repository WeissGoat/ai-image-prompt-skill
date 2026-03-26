#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "Pillow>=10.0.0",
# ]
# ///
"""
AI Image Prompt Extractor

Extract AI generation prompts (positive and negative) from PNG images.
Supports:
  1. NovelAI stealth watermark (stealth_pngcomp in alpha channel LSBs)
  2. PNG Comment metadata (JSON with prompt/uc fields)
  3. Stable Diffusion WebUI parameters format
"""

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("Error: Pillow is required. Install with: pip install Pillow", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _bits_to_int(bits: list[int]) -> int:
    """Convert a list of bits to an integer."""
    return int("".join(map(str, bits)), 2)


def _extract_bits_from_pixels(pixel_list) -> list[int]:
    """Extract LSBs from the alpha channel of each pixel."""
    return [1 if px[3] & 1 else 0 for px in pixel_list]


# ---------------------------------------------------------------------------
# Extraction strategies
# ---------------------------------------------------------------------------

def extract_from_watermark(image_path: str) -> dict | None:
    """
    Try to read a NovelAI-style stealth watermark.

    The watermark is hidden in the least-significant bits of the alpha channel.
    Data layout:  prefix('stealth_pngcomp') + 32-bit length + gzip-compressed JSON
    """
    try:
        img = Image.open(image_path)
        if img.mode != "RGBA":
            return None

        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pixels = list(img.getdata())
        bits = _extract_bits_from_pixels(pixels)

        prefix_len = len("stealth_pngcomp") * 8
        if len(bits) < prefix_len + 32:
            return None

        data_length = _bits_to_int(bits[prefix_len : prefix_len + 32])
        if data_length <= 0 or data_length > len(bits) - prefix_len - 32:
            return None

        data_bits = bits[prefix_len + 32 : prefix_len + 32 + data_length]
        data_bytes = bytearray()
        for i in range(0, len(data_bits), 8):
            byte_bits = data_bits[i : i + 8]
            data_bytes.append(int("".join(map(str, byte_bits)), 2))

        decompressed = gzip.decompress(data_bytes).decode("utf-8")
        info = json.loads(decompressed)

        # The watermark stores full PNG info; extract prompt from Comment JSON
        comment_raw = info.get("Comment")
        if comment_raw:
            dt = json.loads(comment_raw)
            prompt = dt.get("prompt")
            uc = dt.get("uc")
            if prompt is not None:
                return {"positive": prompt, "negative": uc, "source": "watermark"}

        # Fallback: Description field may carry the prompt directly
        description = info.get("Description")
        if description:
            return {"positive": description, "negative": None, "source": "watermark"}

    except Exception:
        pass
    return None


def extract_from_png_metadata(image_path: str) -> dict | None:
    """
    Try to read prompt from PNG text chunk metadata.

    Expects a 'Comment' text chunk containing JSON with 'prompt' and 'uc' keys.
    """
    try:
        img = Image.open(image_path)
        text_data = getattr(img, "text", None)
        if not text_data:
            return None

        comment = text_data.get("Comment")
        if comment:
            dt = json.loads(comment)
            prompt = dt.get("prompt")
            uc = dt.get("uc")
            if prompt is not None:
                return {"positive": prompt, "negative": uc, "source": "png_comment"}

    except Exception:
        pass
    return None


def extract_from_sd_parameters(image_path: str) -> dict | None:
    """
    Try to read prompt from Stable Diffusion WebUI 'parameters' text chunk.

    Format:  <positive prompt>\nNegative prompt: <negative prompt>\n<other params>
    """
    try:
        img = Image.open(image_path)
        text_data = getattr(img, "text", None)
        if not text_data:
            return None

        params = text_data.get("parameters")
        if not params:
            return None

        neg_marker = "Negative prompt:"
        if neg_marker in params:
            idx = params.find(neg_marker)
            positive = params[:idx].strip()

            rest = params[idx + len(neg_marker) :]
            # Negative prompt ends at the next known parameter line (e.g. "Steps:")
            negative = rest.strip()
            return {"positive": positive, "negative": negative, "source": "sd_parameters"}

        # No negative prompt marker — treat everything before "Steps:" as positive
        steps_idx = params.find("Steps:")
        if steps_idx != -1:
            positive = params[:steps_idx].strip()
        else:
            positive = params.strip()
        return {"positive": positive, "negative": None, "source": "sd_parameters"}

    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

STRATEGIES = {
    "watermark": extract_from_watermark,
    "metadata": extract_from_png_metadata,
    "sd_params": extract_from_sd_parameters,
}


def extract_prompt(image_path: str, strategy: str | None = None) -> dict | None:
    """
    Extract AI prompt from *image_path*.

    Parameters
    ----------
    image_path : str
        Path to a PNG image file.
    strategy : str or None
        If provided, restrict to a single extraction strategy
        ('watermark', 'metadata', 'sd_params').  Otherwise try all in order.

    Returns
    -------
    dict or None
        {"positive": ..., "negative": ..., "source": ...} on success.
    """
    if strategy:
        fn = STRATEGIES.get(strategy)
        if fn:
            return fn(image_path)
        return None

    for fn in STRATEGIES.values():
        result = fn(image_path)
        if result is not None:
            return result
    return None


def collect_images(path: str, recursive: bool = False) -> list[str]:
    """Return a list of PNG image paths from *path* (file or directory)."""
    p = Path(path)
    if p.is_file():
        return [str(p)]
    if p.is_dir():
        pattern = "**/*.png" if recursive else "*.png"
        return sorted(str(f) for f in p.glob(pattern) if f.is_file())
    return []


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Extract AI generation prompts from PNG images."
    )
    parser.add_argument(
        "path",
        help="Path to a PNG image or directory containing PNG images.",
    )
    parser.add_argument(
        "--watermark-only",
        action="store_true",
        help="Only try stealth watermark extraction.",
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="Only try PNG text chunk metadata extraction.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output results as JSON.",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        help="Write results to FILE instead of stdout.",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Recursively process subdirectories.",
    )
    args = parser.parse_args()

    # Determine strategy
    strategy = None
    if args.watermark_only:
        strategy = "watermark"
    elif args.metadata_only:
        strategy = "metadata"

    images = collect_images(args.path, recursive=args.recursive)
    if not images:
        print(f"No PNG images found at: {args.path}", file=sys.stderr)
        sys.exit(1)

    results = []
    for img_path in images:
        result = extract_prompt(img_path, strategy=strategy)
        if result:
            result["file"] = os.path.basename(img_path)
            result["path"] = img_path
            results.append(result)

    # Format output
    out_stream = open(args.output, "w", encoding="utf-8") if args.output else sys.stdout

    try:
        if args.json_output:
            # Strip full path from JSON output for cleanliness
            clean = [
                {k: v for k, v in r.items() if k != "path"} for r in results
            ]
            json.dump(clean, out_stream, indent=2, ensure_ascii=False)
            out_stream.write("\n")
        else:
            if not results:
                print("No prompts found.", file=sys.stderr)
            for r in results:
                print(f"=== {r['file']} ===", file=out_stream)
                print(f"[Source: {r['source']}]", file=out_stream)
                print(f"Positive: {r['positive']}", file=out_stream)
                if r.get("negative"):
                    print(f"Negative: {r['negative']}", file=out_stream)
                print(file=out_stream)
    finally:
        if args.output and out_stream is not sys.stdout:
            out_stream.close()

    # Report summary to stderr when writing to file
    if args.output:
        print(
            f"Extracted prompts from {len(results)}/{len(images)} images → {args.output}",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
