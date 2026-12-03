"""Local, portable theme records shared by VisionBuddy and Talking Head Studio."""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
REFERENCE = VIDEO | {".png", ".jpg", ".jpeg", ".webp", ".gif", ".wav", ".glb", ".svg", ".txt", ".md"}
IDENT = re.compile(r"TH-[0-9a-f]{20}")


def root():
    if location := os.environ.get("VISIONBUDDY_THEME_DIR"):
        return Path(location).expanduser().resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "VisionBuddy" / "我的主题"


def field(data, key, maximum, required=True):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f"请检查字段 {key}（最多 {maximum} 字）。")
    return value.strip()


def local_file(value, formats):
    if not value or value.startswith(("//", "\\\\")) or not Path(value).is_absolute():
        raise ValueError("请选择本机文件，或粘贴它的绝对路径。")
    p = Path(value).resolve()
    if not p.is_file() or p.suffix.lower() not in formats:
        raise ValueError("文件不存在或格式不支持：" + str(p))
    return p


def run_media(command):
    try:
        result = subprocess.run(command, capture_output=True, timeout=35)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise ValueError("读取视频需要可用的 FFmpeg 与 FFprobe。") from exc
    if result.returncode or not result.stdout:
        raise ValueError("无法读取这一帧，请确认原片可播放，或更换起止位置。")
    return result.stdout


def frames(data):
    movie = local_file(field(data, "movie", 4096), VIDEO)
    duration = float(run_media(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", str(movie)]))
    start = float(data.get("start") or 0)
    end = duration if data.get("end") in ("", None) else float(data["end"])
    if not (math.isfinite(duration) and 0 <= start < end <= duration + .01):
        raise ValueError("请选择原片时长以内的有效区间。")
    end = min(end, duration)
    if start >= end:
        raise ValueError("结束时间必须晚于起点。")
    times = [round(start + (end - start) * fraction, 3) for fraction in (.12, .5, .84)]
    pictures = [run_media(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(t), "-i", str(movie),
                           "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=768:512:force_original_aspect_ratio=decrease",
                           "-c:v", "mjpeg", "-q:v", "3", "-f", "image2pipe", "pipe:1"]) for t in times]
    return movie, start, end, times, pictures


def preview(data):
    _, start, end, times, pics = frames(data)
    return {"start": start, "end": end, "times": times,
            "images": ["data:image/jpeg;base64," + base64.b64encode(p).decode() for p in pics]}


def save(data):
    name, project = field(data, "name", 100), field(data, "project", 200)
    style = field(data, "style", 5000, required=False)
    motion = field(data, "motion", 3000, required=False)
    refs = data.get("references", [])
    if not isinstance(refs, list) or len(refs) > 24 or any(not isinstance(r, dict) for r in refs):
        raise ValueError("每个主题最多可选 24 份参考文件。")
    refs = [{"role": field(r, "role", 100), "path": str(local_file(field(r, "path", 4096), REFERENCE))}
            for r in refs]
    movie, start, end, times, pics = frames(data)
    record = {"format": "visionbuddy-theme/1", "name": name, "project": project, "movie": str(movie),
              "start": start, "end": end, "times": times, "style": style, "motion": motion, "references": refs}
    if not style or not motion:
        record["guidanceSource"] = "未填写的部分采用截图与原片参照指引"
        record["style"] = style or f"对照《{project}》主题卡三张成片截图，沿用可见的光向、构图、材质与配色。把主体换成本次口播的对象。"
        record["motion"] = motion or f"先观看来源片段 {start:.2f}–{end:.2f} 秒，观察起势、运动方向、停顿和收势，再把这些节奏对到新口播的动作词。"
    snapshots = {}
    if data.get("keepImages") is True:
        for i, ref in enumerate(refs):
            image = Path(ref["path"])
            if image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
                continue
            if image.stat().st_size > 20 * 1024**2:
                raise ValueError("保存副本的单张图片最多 20 MB，可取消图片副本并继续引用原图。")
            data_bytes = image.read_bytes()
            if sum(map(len, snapshots.values())) + len(data_bytes) > 64 * 1024**2:
                raise ValueError("本次参考图副本合计最多 64 MB。")
            ref["snapshot"] = f"ref-{i}-{hashlib.sha256(data_bytes).hexdigest()[:16]}{image.suffix.lower()}"
            snapshots[ref["snapshot"]] = data_bytes
    fingerprint = hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode())
    for pic in pics:
        fingerprint.update(pic)
    key = "TH-" + fingerprint.hexdigest()[:20]
    dest = root() / key
    dest.parent.mkdir(exist_ok=True, parents=True)
    if not dest.exists():
        with TemporaryDirectory(dir=dest.parent) as work:
            ready = Path(work) / "theme"
            ready.mkdir()
            for i, pic in enumerate(pics):
                (ready / f"{i}.jpg").write_bytes(pic)
            for filename, image_bytes in snapshots.items():
                (ready / filename).write_bytes(image_bytes)
            (ready / "theme.json").write_text(json.dumps({**record, "id": key}, ensure_ascii=False, indent=2), encoding="utf8")
            try:
                ready.rename(dest)
            except OSError:
                if not dest.is_dir():
                    raise
    return read(key)


def read(key):
    if not isinstance(key, str) or not IDENT.fullmatch(key):
        raise ValueError("无效的主题编号。")
    path = root() / key
    if not (path / "theme.json").is_file():
        raise ValueError("在本机找不到这张主题卡。")
    record = json.loads((path / "theme.json").read_bytes())
    for i in range(-1, len(record["references"])):
        override = path / f"location-{i}.json"
        if override.exists():
            value = json.loads(override.read_bytes())
            if i == -1:
                record["movie"] = value
            else:
                record["references"][i]["path"] = value
    record["images"] = [f"/themes/thumb/{key}/{i}.jpg" for i in range(3)]
    return record


def relink(data):
    record = read(data.get("id"))
    index = data.get("index")
    if type(index) is not int or not -1 <= index < len(record["references"]):
        raise ValueError("请选择主题卡中的一个文件。")
    old = record["movie"] if index == -1 else record["references"][index]["path"]
    if Path(old).is_file():
        raise ValueError("当前参考文件仍可读取。")
    new = local_file(field(data, "path", 4096), VIDEO if index == -1 else {Path(old).suffix.lower()})
    dest = root() / record["id"] / f"location-{index}.json"
    with NamedTemporaryFile("w", dir=dest.parent, delete=False, encoding="utf8") as tmp:
        json.dump(str(new), tmp, ensure_ascii=False)
    try:
        os.replace(tmp.name, dest)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return read(record["id"])


def listing():
    items = sorted(root().glob("TH-*/theme.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [read(p.parent.name) for p in items if IDENT.fullmatch(p.parent.name)]


def handoff(key, quote):
    record = read(key)
    quote = field({"quote": quote}, "quote", 8000)
    references = [{"role": "成片截图 %.2f 秒" % t, "path": str(root() / key / f"{i}.jpg")}
                  for i, t in enumerate(record["times"])]
    references.append({"role": "原动作试镜（按所选起止观看）", "path": record["movie"], "referenceIndex": -1})
    references.extend({**r, "referenceIndex": i} for i, r in enumerate(record["references"]))
    for ref in references:
        if "snapshot" in ref and not Path(ref["path"]).is_file():
            ref["originalPath"] = ref["path"]
            ref["path"] = str(root() / key / ref["snapshot"])
    refs = [{**r, "available": Path(r["path"]).is_file()} for r in references]
    return {"format": "visionbuddy-theme-handoff/1", "themeId": key, "name": record["name"],
            "quote": quote, "style": record["style"], "motion": record["motion"],
            "guidanceSource": record.get("guidanceSource", "收藏时填写的提示词"),
            "sourceRange": [record["start"], record["end"]], "references": refs,
            "task": "先看截图、参考素材和动作区间。沿用画风、材质与动作节奏，按新口播重新制作主体与动作，把动作落到对应的词上。"}
