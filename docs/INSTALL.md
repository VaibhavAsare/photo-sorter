# 🛠️ Installation

Run Photo Sorter on your own machine. Photos stay local. The dashboard is [http://127.0.0.1:8765](http://127.0.0.1:8765).

Two ways to label:

- 🟢 **GPU** — Ollama runs `qwen3-vl:2b` on the NVIDIA card. This is the default.
- 🔵 **CPU** — the same model, with GPU layers turned off. Slower, and it does not need a new driver.

Duplicate finding always asks Ollama for a visual signature. That call uses the GPU (`num_gpu` 99). If Ollama is not running, the duplicate step stops. Identical files are still grouped by SHA-256 before that call.

## ✅ Prerequisites

| | What you need |
|---|---|
| 🐍 Python | **3.9 or newer** (`py -3.9` or `python3`) |
| 📦 Packages | Pillow, pillow-heif, ImageHash from `requirements.txt` |
| 🦙 Ollama | [ollama.com](https://ollama.com). It starts **llama-server** for you. Do not install llama-server by hand. |
| 👁️ Model | `qwen3-vl:2b` (`ollama pull qwen3-vl:2b`) |
| 🎬 ffmpeg | Optional. Without it, video thumbnails stay grey. |
| 🎮 GPU path only | NVIDIA driver **570 or newer**. A laptop GTX 1050 Ti (compute 6.1, 4 GB) works with driver **582.53**. |

Check the driver:

```text
nvidia-smi
```

You want `Driver Version` 570 or higher, and the GPU name on the next lines.

## 🟢 GPU install

### 1. Python environment

Windows:

```powershell
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS or Linux:

```bash
./setup.sh
```

### 2. Ollama and the vision model

Install Ollama, then:

```text
ollama pull qwen3-vl:2b
```

Ollama keeps the weights on disk and launches llama-server when a script calls it. Leave the Ollama app running.

### 3. Start the dashboard

Windows:

```powershell
.\.venv\Scripts\python.exe -u scripts\server.py
```

macOS or Linux:

```bash
./start.sh
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765).

### 4. Pick folders

1. 📁 **Source** — the folder of photos and videos. Type the path or press Browse.
2. 📂 **Destination** — where sorted copies go. Originals are not moved.
3. Leave **Use GPU for local labeling** checked.
4. Press **Start sorting**.

### 5. What the duplicate scan does

1. 🔢 Exact copies: same SHA-256 hash. No model.
2. 👁️ Every other preview goes to `qwen3-vl:2b` on the GPU. The model returns a 6-word signature.
3. Files with the same signature are grouped as look-alikes. The largest file is kept.
4. Signatures are cached in `work/dupe_gpu.json`, which is not committed.
5. On a 4 GB card, expect about half a minute per new file. The progress count moves every 5 files. `llama-server` should show up in `nvidia-smi` while this runs.

Labeling then uses the same model on the GPU, one preview at a time. Copies are written to the destination folder.

## 🔵 CPU install

Use this when the NVIDIA driver is older than 570, or when you want the laptop to stay on the CPU.

Do **steps 1–3** from the GPU install. You still need Ollama and `qwen3-vl:2b`. You do not need a 570+ driver for labeling.

In the dashboard, **uncheck** “Use GPU for local labeling” before Start sorting. That runs `scripts/label_local.py --cpu`.

From a terminal, the same switch is:

```powershell
.\.venv\Scripts\python.exe -u scripts\label_local.py --cpu
```

The duplicate step still requests the GPU. There is no CPU signature path in `scripts/dupes.py`. If llama-server cannot use the card, that step exits instead of guessing on the CPU. Exact SHA-256 groups are computed first, then the vision call starts.

## 🔁 Run it again

Start the server the same way and open [http://127.0.0.1:8765](http://127.0.0.1:8765). Press **New sort** to pick different folders.

Nothing in `dashboard/data/`, `work/`, or `.env` is uploaded with the git repo.
