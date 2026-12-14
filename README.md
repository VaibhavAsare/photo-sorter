# Photo Sorter

A local dashboard that sorts a camera roll into folders, finds duplicates, and never moves the originals. Exact copies are matched by SHA-256. Look-alike photos are compared on your NVIDIA GPU with a local vision model. Labeling can run on that same model, with no subscription and no upload.

![Dashboard after a sort](docs/preview-done.png)

![Photos landing in folders](docs/preview.gif)

The animation above uses placeholder images, not a real camera roll.

## What it does

1. **Scan.** Reads the folder you choose, fingerprints every file, and builds small previews.
2. **Duplicates.** Identical bytes share a SHA-256 hash. Near-duplicates (bursts, re-saves, resizes) are signed by **qwen3-vl 2b** through [Ollama](https://ollama.com) on the GPU (`num_gpu` 99). Matching signatures are grouped. The largest file is kept; the rest are listed for you to review.
3. **Labels.** Each preview is placed in a folder such as Selfies, Food, Travel, or Screenshots. The default labeler is the same local vision model. Claude and Jev are optional.
4. **Copies.** Sorted copies are written to a destination folder you pick. Originals stay where they are.

## Dashboard

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) after the server starts.

- Type or browse a **source** folder and a **destination** folder, then press **Start sorting**.
- Watch live progress, then click a folder to browse it.
- **Edit folders** to rename a category or describe what belongs in it.
- From the full-size view, move a photo into a different folder if the label is wrong.

The server listens on `127.0.0.1` only.

## Tech stack

| Piece | Choice |
|---|---|
| App | Python 3.9+ standard library HTTP server (`scripts/server.py`) |
| UI | HTML, CSS, and vanilla JavaScript in `dashboard/` |
| Images | Pillow, pillow-heif, ImageHash |
| Vision | Ollama `qwen3-vl:2b` on an NVIDIA GPU (tested on a laptop GTX 1050 Ti, 4 GB) |
| Optional labelers | Claude Code, or Jev by TypeSafe (paid, needs a key) |

## Setup

**Windows**

```powershell
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3-vl:2b
.\.venv\Scripts\python.exe -u scripts\server.py
```

Then open http://127.0.0.1:8765.

**macOS or Linux**

```bash
./setup.sh
./start.sh
```

Video previews need ffmpeg. Without it, videos still sort, but their thumbnails stay grey.

A GTX 1050 Ti (compute capability 6.1) needs an NVIDIA driver **570 or newer** so Ollama can use CUDA. Driver 582.53 works. The card has 4 GB of VRAM, so stay on the 2B vision model and one request at a time.

## Project layout

| Path | Role |
|---|---|
| `scripts/server.py` | Dashboard and API |
| `scripts/scan.py` | Inventory, hashes, previews |
| `scripts/dupes.py` | SHA-256 groups and GPU visual signatures |
| `scripts/label_local.py` | Ollama labeling |
| `scripts/apply.py` | Writes the sorted copies |
| `dashboard/` | The page |
| `categories.json` | Folder names and the rules the model reads |

`dashboard/data/`, `work/`, `.venv/`, and `.env` are gitignored. They hold your photos' previews, labels, and keys.

## License

MIT. See [LICENSE](LICENSE).
