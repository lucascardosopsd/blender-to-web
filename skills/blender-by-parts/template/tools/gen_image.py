#!/usr/bin/env python3
"""Generate concept or reference images with an OpenRouter image model."""
import argparse
import base64
import binascii
import json
import mimetypes
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime
from io import BytesIO
from pathlib import Path


DEFAULT_MODEL = "google/gemini-2.5-flash-image"
TIMEOUT_SECONDS = 120
MAX_ATTEMPTS = 4
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SECTION = re.compile(r"^\s*##\s+(c\d+)\s*$", re.IGNORECASE)
H2 = re.compile(r"^\s*##\s+")
LIST_PREFIX = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)")


class ImageError(Exception):
    pass


def parse_prompts_file(path):
    try:
        content = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ImageError(f"cannot read prompts file {path}: {exc}")

    prompts = []
    lines = content.splitlines()
    sectioned = any(SECTION.match(line) for line in lines)
    if sectioned:
        active_id = None
        active_lines = []

        def finish_section():
            if active_id is not None:
                prompt = "\n".join(active_lines).strip()
                if not prompt:
                    raise ImageError(f"section ## {active_id} has no prompt")
                prompts.append((active_id.lower(), prompt))

        for line in lines:
            match = SECTION.match(line)
            if match:
                finish_section()
                active_id = match.group(1).lower()
                active_lines = []
            elif H2.match(line):
                finish_section()
                active_id = None
                active_lines = []
            elif active_id is not None:
                active_lines.append(line)
        finish_section()

        ids = [prompt_id for prompt_id, _ in prompts]
        if len(ids) != len(set(ids)):
            raise ImageError("prompts file has duplicate cN section ids")
    else:
        for line in lines:
            prompt = LIST_PREFIX.sub("", line).strip()
            if prompt:
                prompts.append((f"prompt_{len(prompts) + 1}", prompt))

    if not prompts:
        raise ImageError(f"no prompts found in {path}")
    return prompts


def image_mime(path, data):
    if data.startswith(PNG_SIGNATURE):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM"):
        return "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    mime, _ = mimetypes.guess_type(str(path))
    if mime and mime.startswith("image/"):
        return mime
    raise ImageError(f"cannot determine an image type for {path}")


def load_reference_images(paths):
    images = []
    for path in paths:
        try:
            data = Path(path).read_bytes()
        except OSError as exc:
            raise ImageError(f"cannot read reference image {path}: {exc}")
        mime = image_mime(path, data)
        encoded = base64.b64encode(data).decode("ascii")
        images.append({"path": str(path), "mime": mime, "size": len(data),
                       "url": f"data:{mime};base64,{encoded}"})
    return images


def request_body(model, prompt, images):
    content = [{"type": "text", "text": prompt}]
    content.extend({"type": "image_url", "image_url": {"url": image["url"]}}
                   for image in images)
    return {"model": model,
            "messages": [{"role": "user", "content": content}],
            "modalities": ["image", "text"]}


def dry_run_body(model, prompt, images):
    content = [{"type": "text", "text": prompt}]
    content.extend({"type": "image_url", "image_url": {
        "url": f"data:{image['mime']};base64,[omitted: {image['path']}, {image['size']} bytes]"}}
                   for image in images)
    return {"model": model,
            "messages": [{"role": "user", "content": content}],
            "modalities": ["image", "text"]}


def _retry_delay(headers, retry_index):
    retry_after = headers.get("Retry-After") if headers else None
    if retry_after:
        try:
            return max(0.0, min(30.0, float(retry_after)))
        except ValueError:
            try:
                when = parsedate_to_datetime(retry_after).timestamp()
                return max(0.0, min(30.0, when - time.time()))
            except (TypeError, ValueError, OverflowError):
                pass
    return min(30.0, 2 ** retry_index)


def _safe_text(value, api_key):
    text = str(value)
    return text.replace(api_key, "[redacted]") if api_key else text


def post_json(url, body, api_key):
    request_data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=request_data,
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json"},
        method="POST")

    for attempt in range(MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read()
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ImageError(f"OpenRouter returned invalid JSON: {exc}")
        except urllib.error.HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace").strip()
            if exc.code == 429 or 500 <= exc.code <= 599:
                if attempt + 1 < MAX_ATTEMPTS:
                    delay = _retry_delay(exc.headers, attempt)
                    print(f"HTTP {exc.code}; retrying in {delay:g}s "
                          f"({attempt + 2}/{MAX_ATTEMPTS})", file=sys.stderr)
                    time.sleep(delay)
                    continue
            message = f"OpenRouter returned HTTP {exc.code}"
            if detail:
                message += f": {_safe_text(detail, api_key)}"
            raise ImageError(message)
        except (TimeoutError, socket.timeout) as exc:
            if attempt + 1 < MAX_ATTEMPTS:
                delay = _retry_delay(None, attempt)
                print(f"request timed out; retrying in {delay:g}s "
                      f"({attempt + 2}/{MAX_ATTEMPTS})", file=sys.stderr)
                time.sleep(delay)
                continue
            raise ImageError(f"OpenRouter request timed out after {MAX_ATTEMPTS} attempts") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                if attempt + 1 < MAX_ATTEMPTS:
                    delay = _retry_delay(None, attempt)
                    print(f"request timed out; retrying in {delay:g}s "
                          f"({attempt + 2}/{MAX_ATTEMPTS})", file=sys.stderr)
                    time.sleep(delay)
                    continue
                raise ImageError(f"OpenRouter request timed out after {MAX_ATTEMPTS} attempts") from exc
            raise ImageError(f"could not reach OpenRouter: {_safe_text(exc.reason, api_key)}") from exc

    raise ImageError("OpenRouter request failed after retries")


def print_usage(response, api_key=""):
    if not isinstance(response, dict):
        return
    usage = response.get("usage")
    details = {}
    if usage is not None:
        details["usage"] = usage
        if isinstance(usage, dict) and "cost" in usage:
            details["cost"] = usage["cost"]
    if "cost" in response:
        details["cost"] = response["cost"]
    if details:
        printed = json.dumps(details, ensure_ascii=False, sort_keys=True)
        print("usage/cost: " + _safe_text(printed, api_key))


def decode_image_url(url):
    if not isinstance(url, str) or not url.startswith("data:") or "," not in url:
        raise ImageError("OpenRouter image was not returned as a data URL")
    header, encoded = url.split(",", 1)
    metadata = header[5:].split(";")
    mime = metadata[0].lower() if metadata and metadata[0] else "application/octet-stream"
    if "base64" not in metadata[1:]:
        raise ImageError("OpenRouter image data URL was not base64 encoded")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ImageError(f"OpenRouter returned invalid base64 image data: {exc}")
    if not data:
        raise ImageError("OpenRouter returned an empty image")
    return mime, data


def response_images(response):
    if not isinstance(response, dict):
        raise ImageError("OpenRouter returned an unexpected response")
    if response.get("error"):
        error = response["error"]
        if isinstance(error, dict):
            error = error.get("message", error)
        raise ImageError(f"OpenRouter error: {error}")
    choices = response.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise ImageError("OpenRouter response did not contain a choice")
    message = choices[0].get("message") or {}
    if not isinstance(message, dict):
        raise ImageError("OpenRouter response contained an invalid message")
    images = message.get("images") or []
    result = []
    for item in images:
        image_url = item.get("image_url") if isinstance(item, dict) else None
        url = image_url.get("url") if isinstance(image_url, dict) else None
        result.append(decode_image_url(url))
    if not result:
        text = message.get("content")
        suffix = f" Response text: {text}" if text else ""
        raise ImageError("OpenRouter returned no images." + suffix)
    return result


def extension_for(mime, data):
    if data.startswith(PNG_SIGNATURE):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"BM"):
        return ".bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return ".tiff"
    known = {"image/jpg": ".jpg", "image/jpeg": ".jpg", "image/png": ".png",
             "image/webp": ".webp", "image/gif": ".gif", "image/bmp": ".bmp",
             "image/tiff": ".tiff", "image/avif": ".avif", "image/svg+xml": ".svg"}
    if mime in known:
        return known[mime]
    extension = mimetypes.guess_extension(mime) if mime.startswith("image/") else None
    if extension:
        return extension
    subtype = mime.split("/", 1)[-1].split("+", 1)[0]
    subtype = re.sub(r"[^a-zA-Z0-9]+", "", subtype)
    return f".{subtype or 'img'}"


def png_or_original(mime, data):
    if data.startswith(PNG_SIGNATURE):
        return ".png", data
    try:
        from PIL import Image
    except ImportError:
        return extension_for(mime, data), data

    try:
        with Image.open(BytesIO(data)) as source:
            converted = BytesIO()
            source.convert("RGBA").save(converted, format="PNG")
            return ".png", converted.getvalue()
    except Exception:
        return extension_for(mime, data), data


def output_target(out_arg, from_file):
    path = Path(out_arg)
    image_suffixes = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif"}
    if not from_file and path.suffix.lower() in image_suffixes:
        return path.parent if str(path.parent) else Path("."), path
    return path, None


def save_prompt_images(prompt_id, images, output_dir, output_file=None):
    saved = []
    total = len(images)
    for index, (mime, data) in enumerate(images, 1):
        extension, output_data = png_or_original(mime, data)
        if output_file is not None:
            stem = output_file.stem
            if index > 1:
                stem += f"_{index}"
        else:
            stem = prompt_id if prompt_id.lower().startswith("c") and prompt_id[1:].isdigit() else prompt_id
            if index > 1:
                stem += f"_{index}"
        path = output_dir / (stem + extension)
        try:
            path.write_bytes(output_data)
        except OSError as exc:
            raise ImageError(f"cannot write image {path}: {exc}")
        print(f"saved {path}")
        saved.append(path)
    return saved


def make_contact_sheet(paths, output_dir):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Pillow is not installed; skipping contact sheet.", file=sys.stderr)
        return
    if not paths:
        return

    tile_width = 512
    image_height = 512
    label_height = 30
    gap = 16
    columns = min(4, len(paths))
    rows = (len(paths) + columns - 1) // columns
    sheet = Image.new("RGB", (gap + columns * (tile_width + gap),
                               gap + rows * (image_height + label_height + gap)), "white")
    draw = ImageDraw.Draw(sheet)
    resampling = getattr(Image, "Resampling", Image).LANCZOS
    for index, path in enumerate(paths):
        try:
            with Image.open(path) as source:
                thumb = source.convert("RGB")
                thumb.thumbnail((tile_width, image_height), resampling)
        except Exception as exc:
            print(f"could not add {path} to contact sheet: {exc}", file=sys.stderr)
            continue
        column = index % columns
        row = index // columns
        left = gap + column * (tile_width + gap)
        top = gap + row * (image_height + label_height + gap)
        x = left + (tile_width - thumb.width) // 2
        y = top + (image_height - thumb.height) // 2
        sheet.paste(thumb, (x, y))
        draw.text((left, top + image_height + 6), path.name, fill="black")
    target = output_dir / "sheet.png"
    try:
        sheet.save(target, format="PNG")
    except OSError as exc:
        raise ImageError(f"cannot write contact sheet {target}: {exc}")
    print(f"saved {target}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate OpenRouter images for Blender by parts.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prompt", help="one image prompt")
    mode.add_argument("--prompts-file", help="Markdown or text prompts file")
    parser.add_argument("--image", action="append", default=[], dest="images",
                        help="reference image to include (repeatable)")
    parser.add_argument("--out", default=".", metavar="PATH_OR_DIR",
                        help="output directory, or an image path for one prompt (default: current directory)")
    parser.add_argument("--n", type=int, default=1, help="repeat each request N times (default: 1)")
    parser.add_argument("--model", default=os.environ.get("OPENROUTER_IMAGE_MODEL", DEFAULT_MODEL),
                        help=f"OpenRouter image model (default: {DEFAULT_MODEL}, or OPENROUTER_IMAGE_MODEL)")
    parser.add_argument("--sheet", action="store_true", help="make a contact sheet when Pillow is installed")
    parser.add_argument("--dry-run", action="store_true", help="print request previews without calling OpenRouter")
    args = parser.parse_args(argv)

    if args.n < 1:
        parser.error("--n must be at least 1")

    try:
        prompts = [("image", args.prompt)] if args.prompt is not None else parse_prompts_file(args.prompts_file)
        reference_images = load_reference_images(args.images)
    except ImageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not args.dry_run:
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            print("OpenRouter image generation is optional. No OPENROUTER_API_KEY is set, so skipping. "
                  "Put your own images at concepts/c1.png..c8.png and views/*.png, then continue.",
                  file=sys.stderr)
            return 3
    else:
        api_key = ""

    base_url = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    endpoint = base_url + "/chat/completions"

    if args.dry_run:
        preview_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        for prompt_id, prompt in prompts:
            for repeat in range(1, args.n + 1):
                label = f"POST {endpoint} (prompt {prompt_id}, call {repeat}/{args.n})"
                print(_safe_text(label, preview_key))
                body = json.dumps(dry_run_body(args.model, prompt, reference_images),
                                  ensure_ascii=False, indent=2)
                print(_safe_text(body, preview_key))
        return 0

    from_file = args.prompts_file is not None
    output_dir, output_file = output_target(args.out, from_file)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"error: cannot create output directory {output_dir}: {exc}", file=sys.stderr)
        return 2

    saved_paths = []
    try:
        for prompt_id, prompt in prompts:
            generated = []
            body = request_body(args.model, prompt, reference_images)
            for _ in range(args.n):
                response = post_json(endpoint, body, api_key)
                print_usage(response, api_key)
                generated.extend(response_images(response))
            saved_paths.extend(save_prompt_images(prompt_id, generated, output_dir,
                                                   output_file if not from_file else None))
        if args.sheet:
            make_contact_sheet(saved_paths, output_dir)
    except ImageError as exc:
        print(f"error: {_safe_text(exc, api_key)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
