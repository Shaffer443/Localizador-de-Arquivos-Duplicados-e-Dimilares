import os
import hashlib
import json
import shutil
import csv
import threading
from datetime import datetime
from pathlib import Path
from difflib import SequenceMatcher
from flask import Flask, render_template, request, jsonify, send_file
from collections import defaultdict

#app = Flask(__name__)
app = Flask(__name__, template_folder='.')

# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
REPORTS_DIR = BASE_DIR / "reports"
QUARANTINE_DIR = BASE_DIR / "quarantine"   # padrão; a tela permite escolher outra
REPORTS_DIR.mkdir(exist_ok=True)
MANIFEST = "dupefinder_manifest.csv"
FIELDS = ["lote", "origem", "destino", "hash"]
LAST_SCAN = {"root": None, "files": {}}    # caminho -> hash (a trava usa isto, não o navegador)
ACTION_LOCK = threading.Lock()

SIMILARITY_THRESHOLD = 0.80   # 80% similarity de nome para considerar "similar"
MIN_FILE_SIZE = 1              # bytes — ignora arquivos vazios


# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────
def file_hash(filepath: Path, chunk=65536) -> str:
    """MD5 do conteúdo do arquivo."""
    h = hashlib.md5()
    try:
        with open(filepath, "rb") as f:
            while chunk_data := f.read(chunk):
                h.update(chunk_data)
        return h.hexdigest()
    except (OSError, PermissionError):
        return None


def name_similarity(a: str, b: str) -> float:
    """Similaridade de nome sem extensão."""
    stem_a = Path(a).stem.lower()
    stem_b = Path(b).stem.lower()
    return SequenceMatcher(None, stem_a, stem_b).ratio()


def human_size(size_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def scan_directory(root: str):
    """
    Varre a pasta recursivamente.
    Retorna:
      - exact_groups: lista de grupos de arquivos IDÊNTICOS (mesmo hash)
      - similar_groups: lista de grupos de arquivos SIMILARES (nome parecido, hash diferente)
      - stats: dict com estatísticas gerais
    """
    root_path = Path(root).resolve()
    if not root_path.exists():
        raise FileNotFoundError(f"Pasta não encontrada: {root}")

    all_files = []
    hash_map = defaultdict(list)   # hash → [paths]
    errors = []

    # 1. Coleta todos os arquivos
    for dirpath, dirnames, filenames in os.walk(root_path):
        if MANIFEST in filenames:      # pasta de quarentena: não entra no scan
            dirnames.clear()
            continue
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
                if fpath.is_symlink():  # atalho não é cópia do conteúdo
                    continue
                size = fpath.stat().st_size
                if size < MIN_FILE_SIZE:
                    continue
                fhash = file_hash(fpath)
                if fhash is None:
                    errors.append(str(fpath))
                    continue
                info = {
                    "path": str(fpath),
                    "name": fname,
                    "size": size,
                    "size_human": human_size(size),
                    "hash": fhash,
                    "modified": datetime.fromtimestamp(fpath.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "ext": fpath.suffix.lower(),
                }
                all_files.append(info)
                hash_map[fhash].append(info)
            except (OSError, PermissionError) as e:
                errors.append(str(fpath))

    # 2. Grupos EXATOS (mesmo hash, 2+ arquivos)
    exact_groups = []
    exact_hashes = set()
    wasted_exact = 0
    for fhash, files in hash_map.items():
        if len(files) >= 2:
            files_sorted = sorted(files, key=lambda x: x["modified"])
            group_size = sum(f["size"] for f in files[1:])  # original fica, duplicatas são "lixo"
            wasted_exact += group_size
            exact_groups.append({
                "hash": fhash,
                "count": len(files),
                "files": files_sorted,
                "wasted_bytes": group_size,
                "wasted_human": human_size(group_size),
            })
            exact_hashes.add(fhash)

    exact_groups.sort(key=lambda g: g["wasted_bytes"], reverse=True)

    # 3. Grupos SIMILARES (nome parecido, hash diferente)
    # Agrupa por extensão para comparar apenas arquivos do mesmo tipo
    unique_files = [f for f in all_files if f["hash"] not in exact_hashes]
    by_ext = defaultdict(list)
    for f in unique_files:
        by_ext[f["ext"]].append(f)

    similar_groups = []
    visited = set()

    for ext, files in by_ext.items():
        for i, fa in enumerate(files):
            if fa["path"] in visited:
                continue
            group = [fa]
            for fb in files[i + 1:]:
                if fb["path"] in visited:
                    continue
                sim = name_similarity(fa["name"], fb["name"])
                if sim >= SIMILARITY_THRESHOLD:
                    group.append(fb)
                    visited.add(fb["path"])
            if len(group) >= 2:
                visited.add(fa["path"])
                similar_groups.append({
                    "count": len(group),
                    "files": sorted(group, key=lambda x: x["name"]),
                    "similarity": round(
                        sum(
                            name_similarity(group[0]["name"], g["name"])
                            for g in group[1:]
                        ) / (len(group) - 1) * 100
                    ),
                })

    similar_groups.sort(key=lambda g: g["count"], reverse=True)

    stats = {
        "total_files": len(all_files),
        "total_size_human": human_size(sum(f["size"] for f in all_files)),
        "exact_groups": len(exact_groups),
        "exact_files": sum(g["count"] for g in exact_groups),
        "wasted_exact_human": human_size(wasted_exact),
        "similar_groups": len(similar_groups),
        "similar_files": sum(g["count"] for g in similar_groups),
        "errors": errors,
        "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "root": str(root_path),
    }

    LAST_SCAN["root"] = root_path
    LAST_SCAN["files"] = {f["path"]: f["hash"] for f in all_files}
    return exact_groups, similar_groups, stats


def save_report(exact_groups, similar_groups, stats) -> str:
    """Salva relatório em JSON + CSV."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = REPORTS_DIR / f"report_{ts}"

    # JSON completo
    json_path = base.with_suffix(".json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({
            "stats": stats,
            "exact_duplicates": exact_groups,
            "similar_files": similar_groups,
        }, f, ensure_ascii=False, indent=2)

    # CSV resumido
    csv_path = base.with_suffix(".csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Tipo", "Grupo", "Arquivo", "Tamanho", "Hash", "Modificado"])
        for i, g in enumerate(exact_groups, 1):
            for fi in g["files"]:
                writer.writerow(["EXATO", i, fi["path"], fi["size_human"], fi["hash"], fi["modified"]])
        for i, g in enumerate(similar_groups, 1):
            for fi in g["files"]:
                writer.writerow(["SIMILAR", i, fi["path"], fi["size_human"], fi["hash"], fi["modified"]])

    return str(json_path), str(csv_path)


# ──────────────────────────────────────────────
# ROTAS FLASK
# ──────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/scan", methods=["POST"])
def api_scan():
    data = request.json or {}
    folder = data.get("folder", "").strip()
    if not folder:
        return jsonify({"error": "Informe uma pasta."}), 400
    try:
        exact, similar, stats = scan_directory(folder)
        return jsonify({"exact": exact, "similar": similar, "stats": stats})
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": f"Erro inesperado: {e}"}), 500


@app.route("/api/report", methods=["POST"])
def api_report():
    data = request.json or {}
    try:
        exact = data["exact"]
        similar = data["similar"]
        stats = data["stats"]
        json_path, csv_path = save_report(exact, similar, stats)
        return jsonify({"json": json_path, "csv": csv_path, "message": "Relatório salvo com sucesso."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def check_selection(selected):
    """Devolve a lista de problemas; vazia = pode prosseguir."""
    known = LAST_SCAN["files"]
    problems = [f"Fora do último scan (escaneie de novo): {p}" for p in selected if p not in known]
    problems += [f"Alterado ou ausente desde o scan: {p}" for p in selected
                 if p in known and file_hash(Path(p)) != known[p]]
    if problems:
        return problems

    copies = defaultdict(list)
    for path, h in known.items():
        copies[h].append(path)
    for h in {known[p] for p in selected}:
        if len(copies[h]) < 2:
            continue  # arquivo único (aba Similares)
        survives = any(
            p not in selected and not Path(p).is_symlink() and file_hash(Path(p)) == h
            for p in copies[h])
        if not survives:
            problems.append(f"Nenhuma cópia sobraria de: {copies[h][0]}")
    return problems


def safe_move(src: Path, dst: Path, expected: str, before_delete=None):
    """Copia, confere o hash e só então apaga a origem (seguro para pendrive)."""
    if dst.exists():
        raise FileExistsError(f"Já existe: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copy2(src, dst)
        with open(dst, "rb+") as f:
            os.fsync(f.fileno())
        if file_hash(dst) != expected:
            raise OSError("Cópia diferente do original")
        if before_delete:
            before_delete()
    except Exception:
        dst.unlink(missing_ok=True)
        raise
    src.unlink()


def quarantine_base(text: str) -> Path:
    base = Path(text.strip()).expanduser() if text.strip() else QUARANTINE_DIR
    if not base.is_absolute():
        raise ValueError("Informe o caminho completo da quarentena.")
    return base


@app.route("/api/destinations")
def destinations():
    found = [str(QUARANTINE_DIR)]
    if os.name == "nt":
        found += [f"{c}:\\dupefinder_quarentena" for c in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{c}:\\")]
    else:
        for root in ("/media", "/run/media"):
            for d in Path(root).glob("*/*"):
                if d.is_dir():
                    found.append(str(d / "dupefinder_quarentena"))
    return jsonify(found)


@app.route("/api/action", methods=["POST"])
def api_action():
    data = request.json or {}
    action = data.get("action")
    files = list(dict.fromkeys(data.get("files", [])))
    if action not in ("delete", "quarantine"):
        return jsonify({"error": "Ação inválida."}), 400

    with ACTION_LOCK:
        problems = check_selection(set(files))
        if problems:
            return jsonify({"error": "Ação bloqueada, nada foi alterado.", "details": problems[:50]}), 409

        if action == "quarantine":
            try:
                base = quarantine_base(data.get("destination", ""))
                if base == LAST_SCAN["root"]:
                    raise ValueError("A quarentena não pode ser a própria pasta escaneada.")
                base.mkdir(exist_ok=True)   # a pasta-mãe precisa existir
                manifest = base / MANIFEST
                if not manifest.exists():
                    with open(manifest, "w", newline="", encoding="utf-8") as f:
                        csv.writer(f).writerow(FIELDS)
            except (OSError, ValueError) as e:
                return jsonify({"error": f"Quarentena indisponível: {e}"}), 400
            lote = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        results = []
        for fpath in files:
            p = Path(fpath)
            status = {"path": fpath, "ok": False, "msg": ""}
            try:
                if action == "delete":
                    p.unlink()
                    status["msg"] = "Deletado"
                else:
                    rel = Path(lote) / p.relative_to(LAST_SCAN["root"])
                    h = LAST_SCAN["files"][fpath]

                    def register():
                        with open(manifest, "a", newline="", encoding="utf-8") as f:
                            csv.writer(f).writerow([lote, fpath, rel.as_posix(), h])

                    safe_move(p, base / rel, h, register)
                    status["msg"] = f"Movido para {base / rel}"
                status["ok"] = True
                LAST_SCAN["files"].pop(fpath, None)
            except Exception as e:
                status["msg"] = str(e)
            results.append(status)

    ok = sum(r["ok"] for r in results)
    return jsonify({"results": results, "ok": ok, "total": len(files)})


@app.route("/api/restore", methods=["POST"])
def api_restore():
    ok, errors = 0, []
    try:
        base = quarantine_base((request.json or {}).get("destination", ""))
        with ACTION_LOCK, open(base / MANIFEST, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                src, dst = base / row["destino"], Path(row["origem"])
                if not src.exists():
                    continue
                try:
                    safe_move(src, dst, row["hash"])
                    ok += 1
                except Exception as e:
                    errors.append(f"{dst}: {e}")
    except (OSError, ValueError) as e:
        return jsonify({"error": f"Não foi possível ler a quarentena: {e}"}), 400
    return jsonify({"ok": ok, "errors": errors})


@app.route("/api/download/<path:filename>")
def download_file(filename):
    return send_file(filename, as_attachment=True)


@app.route("/api/reports")
def list_reports():
    files = sorted(REPORTS_DIR.glob("*.json"), reverse=True)
    return jsonify([str(f) for f in files[:20]])


if __name__ == "__main__":
    print("=" * 55)
    print("  🔍 Duplicate Finder — rodando em http://localhost:7894")
    print("=" * 55)
    app.run(debug=False, port=7894)
