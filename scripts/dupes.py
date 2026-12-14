"""Step 2: find duplicates.  python scripts/dupes.py

Exact copies are identical bytes (sha256). That check only reads hashes already
stored in the inventory.

Near copies (bursts, re-saves, resizes) are decided by the local vision model
on the NVIDIA GPU. Every preview is sent to Ollama (qwen3-vl:2b) with
num_gpu=99. The model returns a short visual signature. Files of the same kind
with the same signature are grouped as near-duplicates.

qwen3-vl:2b is a generative vision model. Ollama answers /api/embed with
"embeddings not supported" for it, so the GPU work is /api/chat, not an
embedding index. There is no CPU perceptual-hash path. If Ollama is down or
the GPU call fails, this step stops.

The biggest file in each group is kept. Groups are written to
dashboard/data/dupes.json and a contact sheet to work/duplicates.jpg.
"""
import base64, json, os, re, sys, urllib.error, urllib.request

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, THUMBS, WORK, load, save

HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("DUPE_MODEL", "qwen3-vl:2b")
SIG_VER = 1
CACHE = os.path.join(WORK, "dupe_gpu.json")
NUM_PREDICT = 640  # qwen3-vl spends the first tokens in thinking; the 6 words land in content after that
PROMPT = (
    "Describe this photo in exactly 6 lowercase words separated by spaces. "
    "1 subject, 2 how many people as a digit, 3 indoor or outdoor, "
    "4 main color, 5 close or wide, 6 one object you can see. "
    "Output only those 6 words."
)


def find(parent, x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(parent, a, b):
    parent[find(parent, b)] = find(parent, a)


def signature_of(text):
    """The model writes the 6 words at the end, after a thinking draft."""
    lines = []
    for raw in (text or "").replace("`", " ").splitlines():
        raw = raw.strip().strip(".")
        if raw and not raw.startswith("<"):
            lines.append(raw)
    for line in reversed(lines):
        words = re.findall(r"[a-z0-9]+", line.lower())
        if not 4 <= len(words) <= 8:
            continue
        if words[:1] == ["subject"] or "people-count" in line.lower():
            continue
        return " ".join(words[:6])
    return None


def ollama_signature(image_b64):
    body = {
        "model": MODEL,
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "messages": [{"role": "user", "content": PROMPT, "images": [image_b64]}],
        "options": {"temperature": 0, "num_predict": NUM_PREDICT, "num_ctx": 2048, "num_gpu": 99},
    }
    req = urllib.request.Request(
        HOST + "/api/chat", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        msg = json.load(r).get("message") or {}
    return signature_of(msg.get("content")) or signature_of(msg.get("thinking"))


def thumb_b64(i):
    path = os.path.join(THUMBS, f"{i}.jpg")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def load_cache():
    cached = load(CACHE, {})
    if cached.get("model") != MODEL or cached.get("ver") != SIG_VER:
        return {}
    return {str(k): v for k, v in (cached.get("sigs") or {}).items() if v}


def save_cache(sigs):
    save(CACHE, {"model": MODEL, "ver": SIG_VER, "sigs": sigs})


def gpu_signatures(recs):
    """One GPU vision call per file that has a preview. No CPU hash fallback."""
    try:
        urllib.request.urlopen(HOST + "/api/tags", timeout=3)
    except Exception:
        sys.exit(f"Duplicate finding needs Ollama at {HOST} with {MODEL} on the GPU. Start Ollama, then: ollama pull {MODEL}")

    sigs = load_cache()
    todo = []
    for r in recs:
        if str(r["id"]) in sigs:
            continue
        if thumb_b64(r["id"]):
            todo.append(r)
    total = len(todo)
    print(f"GPU duplicate signatures with {MODEL} (num_gpu 99), {total} new of {len(recs)} files", flush=True)
    done = 0
    for r in todo:
        b64 = thumb_b64(r["id"])
        sig, err = None, None
        for _ in range(2):
            try:
                sig = ollama_signature(b64)
                if sig:
                    break
            except urllib.error.HTTPError as e:
                err = f"HTTP {e.code}: {e.read().decode()[:180]}"
            except Exception as e:
                err = str(e)
        if not sig:
            sys.exit(f"GPU signature failed for id {r['id']} ({r.get('name')}): {err or 'empty model reply'}")
        sigs[str(r["id"])] = sig
        done += 1
        if done % 5 == 0 or done == total:
            save_cache(sigs)
        print(f"PROGRESS {done} {total}", flush=True)
    save_cache(sigs)
    return sigs


def main():
    recs = load(os.path.join(DATA, "inventory.json"))
    parent = {r["id"]: r["id"] for r in recs}
    byid = {r["id"]: r for r in recs}

    by_sha = {}
    for r in recs:
        by_sha.setdefault(r["sha256"], []).append(r["id"])
    for ids in by_sha.values():
        for x in ids[1:]:
            union(parent, ids[0], x)

    sigs = gpu_signatures(recs)
    by_sig = {}
    for r in recs:
        sig = sigs.get(str(r["id"]))
        if not sig:
            continue
        by_sig.setdefault((r["kind"], sig), []).append(r["id"])
    for ids in by_sig.values():
        for x in ids[1:]:
            union(parent, ids[0], x)

    groups = {}
    for r in recs:
        groups.setdefault(find(parent, r["id"]), []).append(r)
    out = []
    for g in groups.values():
        if len(g) < 2:
            continue
        g.sort(key=lambda r: (-r["bytes"], len(r["name"])))
        out.append({"keep": g[0]["id"], "dupes": [r["id"] for r in g[1:]],
                    "type": "exact" if len({r["sha256"] for r in g}) == 1 else "near",
                    "freed": sum(r["bytes"] for r in g[1:])})
    save(os.path.join(DATA, "dupes.json"), out)

    if out:
        rows = [[g["keep"]] + g["dupes"] for g in out][:60]
        W = min(max(map(len, rows)), 8)
        sheet = Image.new("RGB", (W * 170, len(rows) * 170), "white")
        d = ImageDraw.Draw(sheet)
        for y, row in enumerate(rows):
            for x, i in enumerate(row[:W]):
                sheet.paste(Image.open(os.path.join(THUMBS, f"{i}.jpg")).resize((160, 160)), (x * 170, y * 170))
                d.rectangle((x * 170, y * 170, x * 170 + 60, y * 170 + 14), fill="black")
                d.text((x * 170 + 3, y * 170 + 2), ("KEEP " if x == 0 else "") + str(i), fill="yellow")
        os.makedirs(WORK, exist_ok=True)
        sheet.save(os.path.join(WORK, "duplicates.jpg"), quality=80)

    n = sum(len(g["dupes"]) for g in out)
    print(f"{len(out)} duplicate groups, {n} extra copies, {sum(g['freed'] for g in out) / 1e9:.2f} GB could be freed"
          + ("  (preview: work/duplicates.jpg)" if out else ""), flush=True)


if __name__ == "__main__":
    main()
