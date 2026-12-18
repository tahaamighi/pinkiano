"""Isolated configuration, feature flags, and local feedback storage for Pinkiano Beta Lab."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sys


try:
    from app.core.paths import DATA_DIR, ROOT, ensure_data_dir, migrate_legacy_json
except Exception:
    import os

    def _app_root() -> Path:
        base = sys.executable if getattr(sys, "frozen", False) else __file__
        resolved = Path(base).resolve()
        return resolved.parent if getattr(sys, "frozen", False) else resolved.parents[2]

    ROOT = _app_root()
    if not getattr(sys, "frozen", False) or (ROOT / "portable.flag").is_file() or (ROOT / "data").is_dir():
        DATA_DIR = ROOT / "data"
    elif sys.platform == "win32":
        DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "Pinkiano"
    else:
        DATA_DIR = Path.home() / ".config" / "Pinkiano"

    def ensure_data_dir() -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return DATA_DIR

    def migrate_legacy_json(filename: str) -> Path:
        target = DATA_DIR / filename
        legacy = ROOT / filename
        if not target.exists() and legacy.is_file():
            try:
                import shutil
                ensure_data_dir()
                shutil.move(str(legacy), str(target))
            except OSError:
                pass
        return target


BETA_CONFIG_FILE = DATA_DIR / "beta_lab_config.json"
BETA_FEEDBACK_FILE = DATA_DIR / "beta_feedback.json"


@dataclass(frozen=True)
class BetaFeatureSpec:
    id: str
    title_fa: str
    title_en: str
    short_desc_fa: str
    short_desc_en: str
    default_status: str  # "Experimental" | "Beta Testing" | "Under Development"
    default_enabled: bool = True


BETA_FEATURES: tuple[BetaFeatureSpec, ...] = (
    BetaFeatureSpec(
        id="practice_game",
        title_fa="بازی تمرین پیانو",
        title_en="Piano Practice Game",
        short_desc_fa="تمرین هدفمند نت‌ها، گام‌ها و آکوردها با امتیازدهی، مراحل دشواری و ورودی پیانو و MIDI.",
        short_desc_en="Interactive target drills for notes, keys, scales, and chords with scoring and difficulty levels.",
        default_status="Beta Testing",
    ),
    BetaFeatureSpec(
        id="smart_metronome",
        title_fa="مترونوم هوشمند",
        title_en="Smart Metronome",
        short_desc_fa="تایمر دقیق بدون انحراف (۳۰ تا ۳۰۰ BPM)، میزان‌های مختلف، تغییر صدا و نمایش بصری ضرب.",
        short_desc_en="Drift-compensated 30-300 BPM metronome with meters, sound presets, volume, and beat visuals.",
        default_status="Beta Testing",
    ),
    BetaFeatureSpec(
        id="sight_reading",
        title_fa="آموزش نت‌خوانی",
        title_en="Sight Reading Trainer",
        short_desc_fa="خواندن نت‌های تصادفی روی خطوط حامل کلید سل و فا با کنترل محدوده و بررسی لحظه‌ای.",
        short_desc_en="Randomized treble and bass clef staff reading trainer with adjustable range and live checking.",
        default_status="Beta Testing",
    ),
    BetaFeatureSpec(
        id="ear_training",
        title_fa="تمرین تشخیص صدا",
        title_en="Ear Training",
        short_desc_fa="تشخیص نت، فاصله، آکورد و توالی ملودیک با صدای موتور صوتی Pinkiano و توضیح آموزشی.",
        short_desc_en="Listen and identify notes, intervals, chords, and short sequences using Pinkiano audio.",
        default_status="Experimental",
    ),
    BetaFeatureSpec(
        id="beta_feedback",
        title_fa="گزارش خطا و بازخورد",
        title_en="Beta Feedback",
        short_desc_fa="ثبت محلی خطاها و پیشنهادهای آزمایشی برای هر بخش بدون ذخیره اطلاعات حساس سیستم.",
        short_desc_en="Structured local bug report and feedback logger scoped strictly to Beta Lab features.",
        default_status="Beta Testing",
    ),
)

VALID_STATUSES = ("Experimental", "Beta Testing", "Under Development")


def default_beta_config() -> dict:
    return {
        "language": "fa",
        "feature_flags": {
            spec.id: {
                "enabled": spec.default_enabled,
                "status": spec.default_status,
            }
            for spec in BETA_FEATURES
        },
        "stats": {
            "practice_best_score": 0,
            "sight_correct": 0,
            "sight_wrong": 0,
            "ear_correct": 0,
            "ear_wrong": 0,
        },
    }


def load_beta_config(path: Path | None = None) -> dict:
    target = path or migrate_legacy_json(BETA_CONFIG_FILE.name)
    cfg = default_beta_config()
    try:
        if target.exists():
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                lang = raw.get("language")
                if lang in ("fa", "en"):
                    cfg["language"] = lang
                raw_flags = raw.get("feature_flags", {})
                if isinstance(raw_flags, dict):
                    for spec in BETA_FEATURES:
                        entry = raw_flags.get(spec.id)
                        if isinstance(entry, dict):
                            enabled = bool(entry.get("enabled", spec.default_enabled))
                            status = entry.get("status", spec.default_status)
                            if status not in VALID_STATUSES:
                                status = spec.default_status
                            cfg["feature_flags"][spec.id] = {
                                "enabled": enabled,
                                "status": status,
                            }
                raw_stats = raw.get("stats", {})
                if isinstance(raw_stats, dict):
                    for key in cfg["stats"]:
                        val = raw_stats.get(key)
                        if isinstance(val, int) and val >= 0:
                            cfg["stats"][key] = val
    except Exception:
        return default_beta_config()
    return cfg


def save_beta_config(config: dict, path: Path | None = None) -> bool:
    target = path or BETA_CONFIG_FILE
    try:
        safe = default_beta_config()
        if config.get("language") in ("fa", "en"):
            safe["language"] = config["language"]
        flags = config.get("feature_flags", {})
        for spec in BETA_FEATURES:
            entry = flags.get(spec.id, {})
            if isinstance(entry, dict):
                status = entry.get("status", spec.default_status)
                if status not in VALID_STATUSES:
                    status = spec.default_status
                safe["feature_flags"][spec.id] = {
                    "enabled": bool(entry.get("enabled", spec.default_enabled)),
                    "status": status,
                }
        stats = config.get("stats", {})
        for k in safe["stats"]:
            if isinstance(stats.get(k), int) and stats[k] >= 0:
                safe["stats"][k] = int(stats[k])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def is_feature_enabled(config: dict, feature_id: str) -> bool:
    flags = config.get("feature_flags", {})
    entry = flags.get(feature_id)
    if isinstance(entry, dict):
        return bool(entry.get("enabled", True))
    return True


def feature_status(config: dict, feature_id: str) -> str:
    flags = config.get("feature_flags", {})
    entry = flags.get(feature_id)
    if isinstance(entry, dict) and entry.get("status") in VALID_STATUSES:
        return str(entry["status"])
    for spec in BETA_FEATURES:
        if spec.id == feature_id:
            return spec.default_status
    return "Experimental"


def load_feedback_entries(path: Path | None = None) -> list[dict]:
    target = path or migrate_legacy_json(BETA_FEEDBACK_FILE.name)
    try:
        if not target.exists():
            return []
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    except Exception:
        return []
    return []


def save_feedback_entry(
    kind: str,
    feature_id: str,
    description: str,
    path: Path | None = None,
    lang: str = "en",
) -> tuple[bool, dict | str]:
    is_fa = lang == "fa"
    clean_desc = " ".join(str(description).strip().splitlines()).strip()
    if len(clean_desc) < 4:
        return False, (
            "توضیحات گزارش باید حداقل ۴ کاراکتر باشد."
            if is_fa
            else "Description must be at least 4 characters long."
        )
    norm_kind = "bug" if kind == "bug" else "feedback"
    valid_ids = {s.id for s in BETA_FEATURES} | {"beta_lab_general"}
    safe_feature = feature_id if feature_id in valid_ids else "beta_lab_general"

    # Store strictly non-sensitive fields scoped to Beta Lab
    entry = {
        "id": uuid.uuid4().hex[:10],
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "kind": norm_kind,
        "feature_id": safe_feature,
        "description": str(description).strip()[:2000],
        "channel": "Beta Lab",
    }
    target = path or migrate_legacy_json(BETA_FEEDBACK_FILE.name)
    entries = load_feedback_entries(target)
    entries.insert(0, entry)
    entries = entries[:200]
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        return True, entry
    except OSError as exc:
        return False, (f"خطا در ذخیره‌سازی محلی: {exc}" if is_fa else f"Local storage error: {exc}")

