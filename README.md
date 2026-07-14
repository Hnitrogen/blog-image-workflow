# Blog Article Image Workflow

This project adds AI-generated images to Markdown articles, inserts the image references into Markdown copies, and optionally exports Word files through pandoc.

The workflow has two stages:

1. The agent reads the articles and writes an image plan to `claims/batch*.json`.
2. `gen_images.py` calls the configured image provider to generate images, inserts them into Markdown, and converts to `.docx` if pandoc is installed.

## Directory Layout

Your article directory should look like this:

```text
articles/
  article-1.md
  article-2.md
  claims/
    batch1.json
```

After running the script:

```text
articles/
  images/      # generated PNG files
  output/      # Markdown copies and Word files
```

## Setup

Install Python dependencies:

```bash
pip install -r requirements.txt
```

Or install manually:

```bash
pip install --upgrade "openai>=1.0" python-dotenv
```

Set your image provider credentials in `.env`.

For Volcengine Ark Doubao:

```env
ARK_API_KEY=your_volcengine_ark_api_key
```

For an Image2 OpenAI-compatible relay:

```env
IMAGE_PROVIDER=image2
IMAGE2_API_KEY=your_image2_api_key
IMAGE2_BASE_URL=https://your-image2-relay.example/v1
IMAGE2_MODEL=gpt-image-2
```

Install pandoc through Python if you need Word output. This project supports `pypandoc_binary`, so you do not need winget or a system-level pandoc install.

```bash
pip install pypandoc_binary
```

If pandoc is not available, the script keeps the generated images and inserted Markdown in `output/`, then skips `.docx` export without crashing.

## Claims JSON

`gen_images.py` does not analyze article content. Create `claims/batch*.json` first.

Each article should normally have 2 to 4 images total: 1 hero image plus 1 to 3 section images. The hero uses `"insert_after": "H1"` and is inserted before the H1 title. Section images are inserted after their matching H2 heading.

Example:

```json
[
  {
    "md_file": "article-1.md",
    "images": [
      {
        "key": "hero",
        "image_filename": "article-1_hero.png",
        "insert_after": "H1",
        "prompt": "A detailed image generation prompt",
        "alt": "Article hero image"
      }
    ]
  }
]
```

## Run

```bash
python gen_images.py --blog-dir /path/to/articles
```

Windows example:

```powershell
python .\gen_images.py --blog-dir .\articles\ --batch-size 4
```

Image2 relay example:

```powershell
python .\gen_images.py --blog-dir .\articles\ --provider image2 --base-url https://your-image2-relay.example/v1 --model gpt-image-2 --size 1024x1024
```

## DOCX Hero Covers

If your source articles are already `.docx` files, use `gen_docx_hero_images.py`.

The script:

- reads each Word title from the document
- generates a square `1:1` hero image with a fitness-themed background
- asks the image model to render the title on the cover
- inserts that hero image before the title paragraph in the original `.docx`

Run:

```powershell
python .\gen_docx_hero_images.py --articles-dir .\articles
```

Optional examples:

```powershell
python .\gen_docx_hero_images.py --articles-dir .\articles --limit 5
python .\gen_docx_hero_images.py --articles-dir .\articles --overwrite-images
```

Generated hero files are cached in `articles/hero_images/`. Re-running the script replaces the previously managed top cover instead of stacking duplicates.

## Image Provider

Ark defaults:

```text
provider: ark
base_url: https://ark.cn-beijing.volces.com/api/v3
model: doubao-seedream-5-0-260128
size: 2K
watermark: false
```

Image2 defaults:

```text
provider: image2
base_url: IMAGE2_BASE_URL or OPENAI_BASE_URL
model: IMAGE2_MODEL or gpt-image-2
size: IMAGE2_IMAGE_SIZE, IMAGE2_SIZE, or 1024x1024
api key: IMAGE2_API_KEY or OPENAI_API_KEY
```

Options:

| Option | Default | Description |
|---|---|---|
| `--blog-dir` | required | Markdown article directory |
| `--batch-size` | `12` | Concurrent image requests per wave |
| `--provider` | `ark` | `ark` or `image2` |
| `--base-url` | provider default | OpenAI-compatible base URL |
| `--model` | provider default | Image model |
| `--size` | provider default | Image size |
| `--response-format` | `auto` | `auto`, `url`, or `b64_json` |
| `--watermark` | false | Enable Ark image watermark. By default, no watermark is requested. |

## Notes

If images already exist in `images/`, the script skips them. Delete existing generated images if you need to regenerate them with different settings.

If an image is inserted in the wrong place, check that `insert_after` exactly matches the H2 heading in the Markdown file. The hero image uses `"H1"`.
