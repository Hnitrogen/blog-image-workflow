"""
gen_images.py - Image generation + markdown insertion + pandoc conversion.

Called by the agent after claims JSON files are saved to claims/.

Usage:
    python gen_images.py --blog-dir /path/to/articles
    python gen_images.py --blog-dir /path/to/articles --batch-size 8
"""
import argparse
import asyncio
import base64
import glob
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from openai import OpenAI

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


# CLI args
parser = argparse.ArgumentParser()
parser.add_argument("--blog-dir", required=True, help="Directory containing .md files and claims/")
parser.add_argument("--batch-size", type=int, default=12, help="Concurrent image requests per wave")
parser.add_argument(
    "--provider",
    choices=("ark", "image2"),
    default=os.getenv("IMAGE_PROVIDER", "ark").lower(),
    help="Image generation provider: ark for Volcengine Doubao, image2 for an OpenAI-compatible Image2 relay",
)
parser.add_argument(
    "--base-url",
    default=None,
    help="OpenAI-compatible base URL. Defaults depend on --provider.",
)
parser.add_argument(
    "--model",
    default=None,
    help="Image model. Defaults depend on --provider.",
)
parser.add_argument("--size", default=None, help="Image size passed to the image API")
parser.add_argument(
    "--response-format",
    choices=("auto", "url", "b64_json"),
    default=os.getenv("IMAGE_RESPONSE_FORMAT", "auto"),
    help="Requested image response format. Use auto unless your relay requires a specific value.",
)
parser.add_argument("--watermark", action="store_true", help="Enable Ark image watermark")
args = parser.parse_args()

if args.provider not in ("ark", "image2"):
    parser.error("--provider must be one of: ark, image2")

BLOG_DIR = Path(args.blog_dir).resolve()
IMAGES_DIR = BLOG_DIR / "images"
OUTPUT_DIR = BLOG_DIR / "output"
CLAIMS_DIR = BLOG_DIR / "claims"
IMAGES_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

PROVIDER = args.provider


def provider_default(name):
    defaults = {
        "ark": {
            "api_key": os.getenv("ARK_API_KEY") or os.getenv("ark_api_key"),
            "base_url": os.getenv("ARK_BASE_URL") or "https://ark.cn-beijing.volces.com/api/v3",
            "model": os.getenv("ARK_IMAGE_MODEL") or "doubao-seedream-5-0-260128",
            "size": os.getenv("ARK_IMAGE_SIZE") or "2K",
        },
        "image2": {
            "api_key": (
                os.getenv("IMAGE2_API_KEY")
                or os.getenv("OPENAI_API_KEY")
                or os.getenv("image2_api_key")
            ),
            "base_url": os.getenv("IMAGE2_BASE_URL") or os.getenv("OPENAI_BASE_URL"),
            "model": os.getenv("IMAGE2_MODEL") or "gpt-image-2",
            "size": os.getenv("IMAGE2_IMAGE_SIZE") or os.getenv("IMAGE2_SIZE") or "1024x1024",
        },
    }
    return defaults[name]


PROVIDER_CONFIG = provider_default(PROVIDER)
API_KEY = PROVIDER_CONFIG["api_key"]
BASE_URL = args.base_url or PROVIDER_CONFIG["base_url"]
CLIENT = OpenAI(base_url=BASE_URL, api_key=API_KEY) if API_KEY and BASE_URL else None
MODEL = args.model or PROVIDER_CONFIG["model"]
IMAGE_SIZE = args.size or PROVIDER_CONFIG["size"]
RESPONSE_FORMAT = args.response_format
WATERMARK = args.watermark
BATCH_SIZE = args.batch_size


def find_pandoc():
    pandoc = shutil.which("pandoc")
    if pandoc:
        return pandoc

    try:
        import pypandoc
        return pypandoc.get_pandoc_path()
    except (ImportError, OSError):
        return None


# Load claims
def load_all_tasks():
    tasks = []
    claim_files = sorted(glob.glob(str(CLAIMS_DIR / "*.json")))
    if not claim_files:
        print(f"No claims JSON files found in {CLAIMS_DIR}")
        return tasks

    for f in claim_files:
        with open(f, encoding="utf-8") as file:
            raw = json.load(file)

        # Support both plain array and {"articles": [...]} wrapper.
        articles = raw if isinstance(raw, list) else raw.get("articles", [])
        for art in articles:
            md_file = (
                art.get("md_file")
                or (art.get("filename", "") + ".md")
                or (art.get("article_filename", "") + ".md")
            )
            for img in art.get("images", []):
                tasks.append({
                    "md_file": md_file,
                    "key": img["key"],
                    "filename": img["image_filename"],
                    "insert_after": img["insert_after"],
                    "prompt": img["prompt"],
                    "alt": img.get("alt", img["key"]),
                })

    print(f"Loaded {len(tasks)} image tasks from {len(claim_files)} claim files")
    return tasks


# Image generation
def download_url(url, out):
    with urllib.request.urlopen(url, timeout=180) as response:
        data = response.read()
    out.write_bytes(data)
    return len(data)


def write_base64_image(b64_json, out):
    if "," in b64_json and b64_json.lstrip().startswith("data:"):
        b64_json = b64_json.split(",", 1)[1]
    data = base64.b64decode(b64_json)
    out.write_bytes(data)
    return len(data)


def generate_and_download(task, out):
    request = {
        "model": MODEL,
        "prompt": task["prompt"],
        "size": IMAGE_SIZE,
    }

    if RESPONSE_FORMAT != "auto":
        request["response_format"] = RESPONSE_FORMAT
    elif PROVIDER == "ark":
        request["response_format"] = "url"

    if PROVIDER == "ark":
        request["extra_body"] = {
            "watermark": WATERMARK,
        }

    response = CLIENT.images.generate(**request)
    image = response.data[0]
    url = getattr(image, "url", None)
    if url:
        return download_url(url, out)

    b64_json = getattr(image, "b64_json", None)
    if b64_json:
        return write_base64_image(b64_json, out)

    raise RuntimeError("Image API response did not include url or b64_json")


def missing_config_error():
    if not API_KEY:
        key_name = "ARK_API_KEY" if PROVIDER == "ark" else "IMAGE2_API_KEY"
        return f"Error: set {key_name} environment variable (or add to .env)"
    if not BASE_URL:
        return "Error: set IMAGE2_BASE_URL or pass --base-url for the Image2 relay"
    return None


async def generate_one(task, retries=2):
    out = IMAGES_DIR / task["filename"]
    if out.exists():
        print(f"  [skip] {task['filename']}")
        return True

    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            size_bytes = await asyncio.to_thread(generate_and_download, task, out)
            elapsed = time.time() - t0
            print(f"  [ok] {task['filename']} ({size_bytes // 1024}KB, {elapsed:.1f}s)")
            return True
        except Exception as e:
            elapsed = time.time() - t0
            print(f"  [err] {task['filename']} attempt {attempt + 1} ({elapsed:.1f}s): {e}")
            if attempt < retries:
                await asyncio.sleep(4)

    return False


async def run_all_images(tasks):
    total_ok = 0
    total_batches = (len(tasks) + BATCH_SIZE - 1) // BATCH_SIZE
    for i in range(0, len(tasks), BATCH_SIZE):
        batch = tasks[i:i + BATCH_SIZE]
        bn = i // BATCH_SIZE + 1
        print(f"\nBatch {bn}/{total_batches} ({len(batch)} images)...")
        results = await asyncio.gather(*[generate_one(t) for t in batch])
        ok = sum(results)
        total_ok += ok
        print(f"  -> {ok}/{len(batch)} ok")
    return total_ok


# Markdown insertion
def insert_images(content, img_tasks):
    lines = content.splitlines()
    before_insertions = {}  # line_idx -> [img_markdown_string]
    after_insertions = {}  # line_idx -> [img_markdown_string]

    for t in img_tasks:
        marker = t["insert_after"]
        rel = f"images/{t['filename']}"

        if marker == "H1":
            img_md = f"![{t['alt']}]({rel})\n"
            for idx, line in enumerate(lines):
                if line.startswith("# "):
                    before_insertions.setdefault(idx, []).append(img_md)
                    break
        else:
            img_md = f"\n![{t['alt']}]({rel})\n"
            target = marker.lstrip("# ").strip()
            for idx, line in enumerate(lines):
                if line.startswith("## ") and line[3:].strip() == target:
                    after_insertions.setdefault(idx, []).append(img_md)
                    break

    result = []
    for idx, line in enumerate(lines):
        if idx in before_insertions:
            result.extend(before_insertions[idx])
        result.append(line)
        if idx in after_insertions:
            result.extend(after_insertions[idx])
    return "\n".join(result)


# Pandoc
def to_docx(md_path, docx_path):
    pandoc = find_pandoc()
    if not pandoc:
        print("  [docx skip] pandoc not found. Install with: pip install pypandoc_binary")
        return False

    try:
        r = subprocess.run(
            [
                pandoc,
                "-f",
                "markdown-implicit_figures",
                str(md_path.relative_to(BLOG_DIR)),
                "-o",
                str(docx_path.relative_to(BLOG_DIR)),
            ],
            capture_output=True,
            text=True,
            cwd=BLOG_DIR,
        )
    except FileNotFoundError:
        print("  [docx skip] pandoc not found. Install with: pip install pypandoc_binary")
        return False

    if r.returncode == 0:
        print(f"  [docx] {docx_path.name} ({docx_path.stat().st_size // 1024}KB)")
        return True
    else:
        print(f"  [docx fail] {docx_path.name}: {r.stderr[:120]}")
        return False


# Main
async def main():
    config_error = missing_config_error()
    if config_error:
        print(config_error)
        return

    print(f"Image provider: {PROVIDER} | model: {MODEL} | size: {IMAGE_SIZE} | base_url: {BASE_URL}")

    tasks = load_all_tasks()
    if not tasks:
        return

    # Group by md_file for insertion step.
    by_md = {}
    for t in tasks:
        by_md.setdefault(t["md_file"], []).append(t)

    t0 = time.time()
    ok = await run_all_images(tasks)
    print(f"\nImage generation: {ok}/{len(tasks)} succeeded in {time.time() - t0:.0f}s")

    print("\nInserting images and converting to Word...")
    converted_count = 0
    for md_file, img_tasks in by_md.items():
        # Resolve md path: exact match first, then glob fallback.
        src = BLOG_DIR / md_file
        if not src.exists():
            stem = Path(md_file).stem
            matches = list(BLOG_DIR.glob(f"{stem}*.md"))
            if not matches:
                print(f"  [missing] {md_file}")
                continue
            src = matches[0]

        content = src.read_text(encoding="utf-8")
        modified = insert_images(content, img_tasks)
        out_md = OUTPUT_DIR / src.name
        out_md.write_text(modified, encoding="utf-8")
        if to_docx(out_md, OUTPUT_DIR / (src.stem + ".docx")):
            converted_count += 1

    print(f"\nDone. {converted_count} Word files converted in this run -> {OUTPUT_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
