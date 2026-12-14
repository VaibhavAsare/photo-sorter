# 📷 Photo Sorter

A local dashboard that sorts a camera roll into folders, finds duplicates, and never moves the originals. Exact copies are matched by SHA-256. Look-alike photos are compared on your NVIDIA GPU with a local vision model. Labeling can run on that same model, on the GPU or the CPU, with no subscription and no upload.

![Dashboard after a sort](docs/preview-done.png)

![Photos landing in folders](docs/preview.gif)

The animation above uses placeholder images, not a real camera roll.

Full install steps, including GPU and CPU: **[docs/INSTALL.md](docs/INSTALL.md)**.

## ✨ What it does

1. 🔍 **Scan.** Reads the folder you choose, fingerprints every file, and builds small previews.
2. 👯 **Duplicates.** Identical bytes share a SHA-256 hash. Near-duplicates (bursts, re-saves, resizes) are signed by **qwen3-vl 2b** through [Ollama](https://ollama.com). Ollama runs llama-server with `num_gpu` 99. Matching signatures are grouped. The largest file is kept.
3. 🏷️ **Labels.** Each preview goes to a folder such as Selfies, Food, Travel, or Screenshots. The default labeler is the same local model. 🟢 GPU is the default. 🔵 Uncheck GPU in the dashboard to label on the CPU. Claude and Jev are optional.
4. 📁 **Copies.** Sorted copies land in the destination folder you pick. Originals stay where they are.

## 🖥️ Dashboard

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) after the server starts. It listens on `127.0.0.1` only.

- Type or browse a **source** folder and a **destination** folder, then press **Start sorting**.
- 🟢 Leave **Use GPU for local labeling** on, or 🔵 turn it off for CPU labeling.
- Watch live progress, then click a folder to browse it.
- **Edit folders** to rename a category or describe what belongs in it.
- From the full-size view, move a photo into a different folder if the label is wrong.

## 🧰 Tech stack

| Piece | Choice |
|---|---|
| 🐍 App | Python 3.9+ standard library HTTP server (`scripts/server.py`) |
| 🎨 UI | HTML, CSS, and vanilla JavaScript in `dashboard/` |
| 🖼️ Images | Pillow, pillow-heif, ImageHash |
| 🦙 Vision | Ollama `qwen3-vl:2b`, which launches llama-server |
| 🎮 GPU | NVIDIA driver 570+ (tested on a laptop GTX 1050 Ti, 4 GB, driver 582.53) |
| 🔵 CPU | Same model via `label_local.py --cpu` |
| 🔌 Optional | Claude Code, or Jev by TypeSafe (paid, needs a key) |

## 🟢 GPU setup

1. 🐍 Python 3.9+ and a virtual environment.
2. 📦 `pip install -r requirements.txt`
3. 🦙 Install [Ollama](https://ollama.com), then `ollama pull qwen3-vl:2b`. That download is what llama-server runs. Do not install llama-server yourself.
4. 🎮 NVIDIA driver **570 or newer**. Confirm with `nvidia-smi`.
5. ▶️ Start `scripts/server.py` and open [http://127.0.0.1:8765](http://127.0.0.1:8765).
6. 📁 Set the source and destination folders. Leave GPU labeling checked. Press **Start sorting**.

During the duplicate scan, exact copies match by SHA-256. Every other preview gets one GPU signature from `qwen3-vl:2b`. On a 4 GB card that is about half a minute per new file. `nvidia-smi` should show `llama-server` while it runs.

**Windows**

```powershell
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3-vl:2b
.\.venv\Scripts\python.exe -u scripts\server.py
```

**macOS or Linux**

```bash
./setup.sh
./start.sh
```

Video previews need ffmpeg. Without it, videos still sort, but their thumbnails stay grey.

## 🔵 CPU setup

Same Python environment, the same `pip install`, and the same Ollama model. You do not need driver 570 or newer for labeling.

Uncheck **Use GPU for local labeling** in the dashboard, or run:

```powershell
.\.venv\Scripts\python.exe -u scripts\label_local.py --cpu
```

The duplicate step still calls the GPU. `scripts/dupes.py` has no CPU signature path. If the card cannot run the model, that step stops after the SHA-256 pass instead of falling back.

Every flag, the folder picker, and the scan order are written out in **[docs/INSTALL.md](docs/INSTALL.md)**.

## 📂 Project layout

| Path | Role |
|---|---|
| `scripts/server.py` | Dashboard and API |
| `scripts/scan.py` | Inventory, hashes, previews |
| `scripts/dupes.py` | SHA-256 groups and GPU visual signatures |
| `scripts/label_local.py` | Ollama labeling (`--gpu` or `--cpu`) |
| `scripts/apply.py` | Writes the sorted copies |
| `dashboard/` | The page |
| `categories.json` | Folder names and the rules the model reads |
| `docs/INSTALL.md` | GPU and CPU install guide |

`dashboard/data/`, `work/`, `.venv/`, and `.env` are gitignored. They hold your photos' previews, labels, and keys.

## 📄 License

MIT. See [LICENSE](LICENSE).
