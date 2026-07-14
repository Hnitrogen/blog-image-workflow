# Blog Article Image Workflow - Agent Instructions

This workflow adds AI-generated images to a folder of Markdown blog articles, then converts each article to Word via pandoc.

**You, the agent, handle all analysis and judgment. The only script you call is `gen_images.py`, which handles image generation via the configured provider, Markdown insertion, and Word conversion.**

## Overview

```text
articles/*.md
    -> you: read, analyze, write prompts
claims/batch*.json
    -> script: generate images, insert, convert
output/*.docx + images/*.png
```

## Step 1 - Understand The Articles

Read every `.md` file in the target blog directory. For each article identify:

1. The main topic and tone: what is this article actually about?
2. The best image positions within a strict limit: 1 hero image plus 1 to 3 section images.

Use your judgment:

- A short 600-word article might only need 1 hero image plus 1 section image.
- A long article should still stay within 1 hero image plus 1 to 3 section images.
- Ask yourself: would a reader pause here and benefit from seeing this?
- Always include a `hero` image before the H1. This is the one required placement.
- For section images, prefer positions where the text describes something visual, explains a process, makes a comparison, or introduces a concept that is hard to picture from words alone.

For each placement, write a detailed English image generation prompt. The prompt should:

- Be specific to the article's actual content, not a generic template
- Describe subject, setting, lighting, mood, and composition
- Avoid real brand names, logos, or identifiable products unless the user explicitly allows them
- Avoid visible text in the image unless the user explicitly requests it
- When people appear, depict only European or North American-looking people. Do not depict Asian people.
- Explanatory or conceptual images are allowed when they help the reader understand a process, comparison, risk pattern, or device behavior.
- Avoid making a person holding a smartphone the main visual subject. Phone screens are often unclear in generated images. If a phone or app is necessary, keep it secondary, blurred, turned away, or represented as a simple abstract device without readable screen detail.

For each placement, also write a natural English `alt` value based on the actual planned image scene. The alt text should:

- Describe what is visually present in the generated image, not merely repeat the article title or H2 heading.
- Be specific enough to stand alone for accessibility, usually 8 to 20 words.
- Use concrete nouns from the prompt, such as the appliance, tool, ingredient, person, surface, setting, or comparison being shown.
- Mention the article concept only when it clarifies the image, and keep it short.
- Avoid SEO-style keyword stuffing and avoid full article titles.
- Avoid generic template openings such as `Editorial image showing`, `Image illustrating`, `Hero image for`, `Section image for`, `Picture of`, or `Photo of`.
- Avoid Markdown links, citations, URLs, backticks, visible-text claims, brand names, and filenames.
- Avoid describing things that the prompt explicitly forbids, such as readable text, logos, watermarks, or a smartphone as the main subject.
- Keep adjacent images distinct when their prompts differ. If two images use a similar setup, make the alt reflect the specific section concept or visible action.

Good alt examples:

- `Cutaway countertop ice maker showing the water tray, cooling plate, vents, and compressor area`
- `Side-by-side glasses comparing nugget ice and crescent ice in iced tea`
- `Open ice maker ready for cleaning with removable bin, water path, descaler, and cloth`

Bad alt examples:

- `Editorial image showing ice and cooling appliances for How Much Ice Does a Small Event Venue Need?`
- `Image illustrating The Practical Ice Estimate by Guest Count for How Much Ice Does a Small Event Venue Need?`
- `Hero image for taskid_15828`

## Step 2 - Save Claims As JSON

Save your analysis to `claims/` as one or more JSON files, for example `batch1.json` or `batch2.json`. Process articles in batches of about 9 if there are many.

Required JSON format:

```json
[
  {
    "md_file": "exact-filename-including-extension.md",
    "images": [
      {
        "key": "hero",
        "image_filename": "exact-filename-without-md_hero.png",
        "insert_after": "H1",
        "prompt": "A detailed image generation prompt...",
        "alt": "Concrete visual alt text based on the image prompt"
      },
      {
        "key": "sec1",
        "image_filename": "exact-filename-without-md_sec1.png",
        "insert_after": "## Exact H2 heading text here",
        "prompt": "...",
        "alt": "..."
      }
    ]
  }
]
```

Rules:

- `md_file` must match the filename exactly, including spaces or underscores.
- `image_filename` should be `{md_stem}_{key}.png`; keep it short enough to avoid filesystem issues.
- `insert_after` for hero is always the string `"H1"`; the script inserts this image before the H1.
- `insert_after` for section images must be the exact H2 heading text as it appears in the Markdown, for example `"## Why This Matters"`.
- All fields shown above are required for every image entry.
- Each article should have 2 to 4 images total: 1 hero plus 1 to 3 section images.

## Step 3 - Run The Generation Script

Once all claims JSON files are saved, run:

```bash
python gen_images.py --blog-dir /path/to/articles
```

The script will:

1. Load all `claims/batch*.json` files
2. Generate images via the configured image provider, concurrently with retry
3. Insert image references into Markdown copies in `output/`
4. Convert each Markdown file to Word with pandoc

Prerequisites:

- Provider API key set, or present in a `.env` file. Use `ARK_API_KEY` for Ark Doubao or `IMAGE2_API_KEY` for Image2.
- `pandoc` installed if Word output is required
- Python packages: `openai`, `python-dotenv`

Install Python packages:

```bash
pip install --upgrade "openai>=1.0" python-dotenv
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `--blog-dir` | required | Path to the folder containing `.md` files |
| `--batch-size` | `12` | Concurrent image requests per wave |
| `--provider` | `ark` | Image provider: `ark` or `image2` |
| `--base-url` | provider default | OpenAI-compatible base URL |
| `--model` | provider default | Image model |
| `--size` | provider default | Image size passed to the image API |
| `--response-format` | `auto` | Requested response format: `auto`, `url`, or `b64_json` |
| `--watermark` | false | Enable Ark image watermark. By default, no watermark is requested. |

## Tips For Writing Good Prompts

- Hero images should show the emotional core of the article: a scene, not a diagram.
- Section images should illustrate the specific claim made in that section.
- Section images may be explanatory or conceptual when a literal lifestyle scene would be vague, especially for comparisons, workflows, safety systems, GPS behavior, health monitoring, or cause-and-effect topics.
- Vary the composition; do not make adjacent images the same framing.
- For how-to articles, show the action being performed.
- For opinion or analysis articles, show the subject in a real-world context.
- For comparison articles, a before/after or side-by-side scene often works well.
- If the article is about a specific tool or software, describe the UI layout in detail rather than naming the brand.
- For people-focused images, specify European or North American-looking people when human appearance is visible.
- Do not rely on close-up phone screens for key information. Prefer maps, collars, leashes, room layouts, body language, gates, trails, doors, routines, or simple abstract visual cues instead.

## Troubleshooting

If image generation fails, rerun the script. Images already present in `images/` are skipped.

If an image is inserted in the wrong place, check that `insert_after` exactly matches the H2 heading in the Markdown file.

If `.docx` conversion fails, confirm that pandoc is installed and available on `PATH`.
