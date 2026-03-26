---
name: ai-image-prompt
description: Extract AI image generation prompts (positive and negative) from PNG images. Supports NovelAI stealth watermark (stealth_pngcomp in alpha channel), PNG text chunk metadata (Comment JSON with prompt/uc fields), and Stable Diffusion WebUI parameters format. Use when needing to read, inspect, or recover generation prompts embedded in AI-generated PNG images. Triggers on phrases like "extract prompt from image", "read image prompt", "get AI prompt", "image metadata", "generation parameters", "what prompt was used".
metadata:
  {
    "openclaw":
      {
        "emoji": "🔍",
        "requires": { "bins": ["uv", "python3"] },
        "install":
          [
            {
              "id": "uv-shell",
              "kind": "shell",
              "command": "curl -LsSf https://astral.sh/uv/install.sh | sh",
              "bins": ["uv"],
              "label": "Install uv (official installer)",
            },
            {
              "id": "python-apt",
              "kind": "apt",
              "package": "python3",
              "bins": ["python3"],
              "label": "Install Python (apt)",
            },
          ],
      },
  }
---

# AI Image Prompt Extractor

Extract AI generation prompts (positive prompt and negative prompt / unconditional conditioning) from PNG images.
图片参数提取器：当用户发送一张图片并要求“提取参数/读取提示词”时，使用工具解析该图片的隐藏信息。

## Supported Formats

1. **NovelAI Stealth Watermark** — Hidden data encoded in alpha channel LSBs, gzip-compressed with `stealth_pngcomp` prefix
2. **PNG Comment Metadata** — JSON in PNG `Comment` text chunk with `prompt` and `uc` fields
3. **Stable Diffusion WebUI** — `parameters` text chunk with `Negative prompt:` delimiter

## Quick Start

Extract prompt from a single image:

```bash
uv run {baseDir}/scripts/extract_prompt.py /path/to/image.png
```

Extract prompts from all PNG images in a directory:

```bash
uv run {baseDir}/scripts/extract_prompt.py /path/to/directory
```

## Options

```bash
uv run {baseDir}/scripts/extract_prompt.py <path> [options]

Options:
  --watermark-only    Only try stealth watermark extraction
  --metadata-only     Only try PNG text chunk metadata extraction
  --json              Output results as JSON
  --output FILE       Write results to a file instead of stdout
  --recursive         Recursively process subdirectories (when path is a directory)
```

## Examples

```bash
# Single file, plain text output
uv run {baseDir}/scripts/extract_prompt.py ~/images/generated.png

# Directory scan with JSON output
uv run {baseDir}/scripts/extract_prompt.py ~/images/ --json --recursive

# Only check watermark, save to file
uv run {baseDir}/scripts/extract_prompt.py ~/images/ --watermark-only --output prompts.json --json
```

## Output Format

### Plain Text (default)

```
=== image.png ===
[Source: watermark]
Positive: 1girl, blue eyes, white dress, ...
Negative: lowres, bad anatomy, ...
```

### JSON (`--json`)

```json
[
  {
    "file": "image.png",
    "source": "watermark",
    "positive": "1girl, blue eyes, white dress, ...",
    "negative": "lowres, bad anatomy, ..."
  }
]
```

## Notes

- Watermark extraction requires images with an alpha channel (RGBA). Non-RGBA images skip this method automatically.
- The extraction order is: watermark → PNG Comment → SD parameters. The first successful extraction is returned.
- Use `--watermark-only` or `--metadata-only` to restrict extraction to a specific method.
- Dependencies (Pillow) are managed via PEP 723 inline metadata — `uv run` handles installation automatically.
