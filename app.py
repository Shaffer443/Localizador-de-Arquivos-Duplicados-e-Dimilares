import os
import hashlib
import json
import shutil
import csv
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
REPORTS_DIR = Path("reports")
QUARANTINE_DIR = Path("quarantine")
REPORTS_DIR.mkdir(exist_ok=True)
QUARANTINE_DIR.mkdir(exist_ok=True)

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
    for dirpath, _, filenames in os.walk(root_path):
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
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


@app.route("/api/action", methods=["POST"])
def api_action():
    """
    action: 'delete' | 'quarantine'
    files: lista de paths
    """
    data = request.json or {}
    action = data.get("action")
    files = data.get("files", [])

    if action not in ("delete", "quarantine"):
        return jsonify({"error": "Ação inválida."}), 400

    results = []
    for fpath in files:
        p = Path(fpath)
        status = {"path": fpath, "ok": False, "msg": ""}
        try:
            if not p.exists():
                status["msg"] = "Arquivo não encontrado"
            elif action == "delete":
                p.unlink()
                status["ok"] = True
                status["msg"] = "Deletado"
            elif action == "quarantine":
                # mantém estrutura relativa dentro da quarentena
                dest = QUARANTINE_DIR / p.name
                # evita colisão de nomes
                if dest.exists():
                    dest = QUARANTINE_DIR / f"{p.stem}_{datetime.now().strftime('%H%M%S%f')}{p.suffix}"
                shutil.move(str(p), str(dest))
                status["ok"] = True
                status["msg"] = f"Movido para {dest}"
        except Exception as e:
            status["msg"] = str(e)
        results.append(status)

    ok = sum(1 for r in results if r["ok"])
    return jsonify({"results": results, "ok": ok, "total": len(files)})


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
    app.run(debug=True, port=7894)
