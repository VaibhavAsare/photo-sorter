"""Label every file with a local Ollama vision model (no Claude plan, no API key).

  python scripts/label_local.py [--gpu|--cpu] [--limit N]

Writes work/labels/local.json as {"id": "folder_key"} — the same shape Claude
writes — so the dashboard animation and apply.py stay unchanged.

qwen3-vl:2b often puts draft text in message.thinking and only puts the final
answer in message.content once generation finishes. A tiny num_predict (e.g. 6)
cuts off mid-think and leaves content empty — that was the empty-key bug.

Env / flags:
  OLLAMA_HOST         default http://127.0.0.1:11434
  LOCAL_VISION_MODEL  default qwen3-vl:2b
  LOCAL_VISION_PX     default 224 (multiple of 32)
  LOCAL_WORKERS       default 1
  LOCAL_NUM_CTX       default 2048
  LOCAL_NUM_PREDICT   default 96
  --gpu / --cpu       prefer GPU layers or force CPU (num_gpu=0)
  --limit N           label only the first N unlabeled files (smoke test)
"""
import base64, io, json, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, LABELS, THUMBS, categories, load, save

HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("LOCAL_VISION_MODEL", "qwen3-vl:2b")
PX = int(os.environ.get("LOCAL_VISION_PX", "224"))
WORKERS = int(os.environ.get("LOCAL_WORKERS", "1"))
OUT = os.path.join(LABELS, "local.json")
NUM_CTX = int(os.environ.get("LOCAL_NUM_CTX", "2048"))
NUM_PREDICT = int(os.environ.get("LOCAL_NUM_PREDICT", "96"))
USE_GPU = ("--cpu" not in sys.argv) and (
    "--gpu" in sys.argv or os.environ.get("LOCAL_USE_GPU", "1") != "0")


def arg_int(flag, default=0):
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return int(sys.argv[i + 1])
    return default


def hint(rule):
    return " ".join((rule or "").replace(",", " ").split()[:4])


def prompt_for(kind, cats):
    keys = [c["key"] for c in cats if c["kind"] == kind]
    lines = [f"- {c['key']}: {hint(c['rule'])}" for c in cats if c["kind"] == kind]
    return (
        f"Look at this {kind}. Choose exactly one folder key from this list:\n"
        + "\n".join(lines)
        + "\nReply with ONLY the key (one of: "
        + ", ".join(keys)
        + "). No explanation."
    )


def jpeg_b64(path):
    im = Image.open(path).convert("RGB").resize((PX, PX), Image.BILINEAR)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=70)
    return base64.b64encode(buf.getvalue()).decode()


def message_text(msg):
    """Prefer final content; fall back to thinking (qwen3-vl often fills that first)."""
    if not isinstance(msg, dict):
        return ""
    content = (msg.get("content") or "").strip()
    if content:
        return content
    return (msg.get("thinking") or "").strip()


def parse_key(text, keys):
    if not text:
        return None
    # Prefer an explicit last-line answer if the model reasoned first.
    lines = [ln.strip() for ln in text.replace("`", " ").splitlines() if ln.strip()]
    candidates = []
    for ln in reversed(lines[-6:]):
        candidates.append(ln)
    candidates.append(text)
    for blob in candidates:
        low = blob.lower()
        # exact token
        for tok in re.findall(r"[a-z0-9_-]+", low):
            if tok in keys:
                return tok
        for k in sorted(keys, key=len, reverse=True):
            if re.search(rf"\b{re.escape(k)}\b", low):
                return k
    return None


_gpu_ok = USE_GPU


def ollama(prompt, image_b64, force_cpu=False):
    global _gpu_ok
    use_gpu = _gpu_ok and not force_cpu
    opts = {"temperature": 0, "num_predict": NUM_PREDICT, "num_ctx": NUM_CTX}
    opts["num_gpu"] = 99 if use_gpu else 0
    body = {
        "model": MODEL,
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
        "options": opts,
    }
    req = urllib.request.Request(
        HOST + "/api/chat", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        err = e.read().decode()[:300]
        if use_gpu and e.code in (500, 502, 503):
            _gpu_ok = False
            print(f"  GPU unavailable ({e.code}); falling back to CPU. {err[:120]}", flush=True)
            return ollama(prompt, image_b64, force_cpu=True)
        raise RuntimeError(f"Ollama HTTP {e.code}: {err}") from None


def main():
    try:
        urllib.request.urlopen(HOST + "/api/tags", timeout=3)
    except Exception:
        sys.exit(f"Ollama is not running at {HOST}. Start it, then: ollama pull {MODEL}")

    recs = load(os.path.join(DATA, "inventory.json"))
    if not recs:
        sys.exit("No scan yet. Run scan.py on a photos folder first.")
    cats = categories()
    keys_for = {k: {c["key"] for c in cats if c["kind"] == k} for k in ("photo", "video")}
    prompts = {k: prompt_for(k, cats) for k in ("photo", "video")}
    os.makedirs(LABELS, exist_ok=True)
    done = load(OUT, {})
    # Drop empty/invalid prior answers so a fixed run can retry them.
    done = {k: v for k, v in done.items() if v in keys_for["photo"] | keys_for["video"]}
    todo = [r for r in recs if str(r["id"]) not in done]
    limit = arg_int("--limit", 0)
    if limit:
        todo = todo[:limit]
    print(f"Labelling {len(todo)} files with {MODEL} at {PX}px "
          f"({'GPU' if USE_GPU else 'CPU'}, num_ctx {NUM_CTX}, num_predict {NUM_PREDICT})...",
          flush=True)
    if not todo:
        print("Done: already labelled.", flush=True)
        return

    lock_state = {"n": 0, "in_tok": 0, "out_tok": 0, "miss": 0}

    def ask(r):
        thumb = os.path.join(THUMBS, f"{r['id']}.jpg")
        kind = r["kind"] if r["kind"] in prompts else "photo"
        err = "no preview"
        if os.path.exists(thumb):
            for attempt in range(3):
                try:
                    j = ollama(prompts[kind], jpeg_b64(thumb))
                    msg = j.get("message") or {}
                    text = message_text(msg)
                    key = parse_key(text, keys_for[kind])
                    if key:
                        return r["id"], key, j.get("prompt_eval_count") or 0, j.get("eval_count") or 0, text
                    err = f"empty/unparsed content={msg.get('content')!r} thinking={(msg.get('thinking') or '')[:80]!r}"
                except Exception as e:
                    err = str(e)[:180]
                    if "404" in err:
                        sys.exit(f"Model {MODEL} is not installed. Run: ollama pull {MODEL}")
                time.sleep(1 + attempt)
        return r["id"], None, 0, 0, err

    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as ex:
        for i, key, pin, pout, raw in ex.map(ask, todo):
            if key:
                done[str(i)] = key
            else:
                lock_state["miss"] += 1
                print(f"  id {i}: no key ({' '.join(str(raw).split())[:120]})", flush=True)
            lock_state["n"] += 1
            lock_state["in_tok"] += pin
            lock_state["out_tok"] += pout
            n = lock_state["n"]
            if n % 10 == 0 or n == len(todo):
                save(OUT, done)
                print(f"PROGRESS {n} {len(todo)}", flush=True)
            if n % 25 == 0 or n == len(todo):
                print(f"  {n}/{len(todo)}  prompt_tokens {lock_state['in_tok']:,}  "
                      f"output_tokens {lock_state['out_tok']:,}", flush=True)

    save(OUT, done)
    labelled = len([r for r in recs if str(r["id"]) in done])
    n = max(1, lock_state["n"])
    print(f"Done in {time.time() - t0:.0f}s: {labelled}/{len(recs)} labelled this library, "
          f"{lock_state['miss']} missed in this run.", flush=True)
    if lock_state["in_tok"]:
        print(f"Measured tokens: ~{lock_state['in_tok'] // n} input and "
              f"~{lock_state['out_tok'] // n} output per image.", flush=True)
    if lock_state["miss"] > 0.1 * max(1, lock_state["n"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
