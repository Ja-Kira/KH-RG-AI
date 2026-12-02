import os
import sys
import json
import time
import asyncio
import threading
import subprocess
import tempfile
import shutil
import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None

import edge_tts
from license_client import LicenseClient, LicenseError

APP_NAME = "សម្រាយរឿង"
APP_VERSION = "STUDIO v31 · NEXUS UI"

def get_base_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent

BASE_DIR = get_base_dir()
ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent

PREFERRED_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-2.5-pro",
    "gemini-3-pro-preview",
]
VOICE_MAP = {
    "🎭 តួប្រុស & តួស្រី និយាយចូលគ្នាស្វ័យប្រវត្តិ (Auto Lip-Sync Dialogue)": "auto-dialogue",
    "🎬 និទានរឿងចិន/សម្រាយ ពិរោះជក់ចិត្ត (Cinema Storyteller Pro)": "story-dynamic",
    "🌸 ស្រី - ស្រីមុំ ទន់ភ្លន់ពិរោះ (Sreymom Warm & Melodic)": "km-KH-SreymomNeural",
    "✨ ស្រី - ស្រីមុំ រស់រវើកមានមនោសញ្ចេតនា (Sreymom Drama Expressive)": "sreymom-expressive",
    "🎙️ ប្រុស - ពិសិដ្ឋ ធ្ងន់មាំជ្រាលជ្រៅ (Piseth Deep & Warm)": "km-KH-PisethNeural",
    "⚡ ប្រុស - ពិសិដ្ឋ រហ័សរហួនស្វាហាប់ (Piseth Energetic)": "piseth-energetic",
}

ROLE_VOICE_CONFIG = {
    "female": {
        "voice": "km-KH-SreymomNeural",
        "label": "តួស្រី (Sreymom)",
        "pitch_base": +5,
        "speed_mult": 1.04,
    },
    "male": {
        "voice": "km-KH-PisethNeural",
        "label": "តួប្រុស (Piseth)",
        "pitch_base": -4,
        "speed_mult": 0.98,
    },
    "narrator": {
        "voice": "km-KH-PisethNeural",
        "label": "អ្នកនិទាន (Narrator)",
        "pitch_base": -1,
        "speed_mult": 1.00,
    },
}
PRESET_SPEEDS = [0.85, 1.0, 1.15, 1.25, 1.5]
PACE_MODE_MAP = {
    "🎭 លឿនយឺត & Pitch តាមតួអង្គ (Character Sync)": "character",
    "⚡ ល្បឿនថេរស្មើគ្នា (Fixed Speed)": "fixed",
}
BG_AUDIO_MAP = {
    "🔇 បិទសំឡេងដើមទាំងស្រុង (Clean Voice Only)": "mute",
    "🔉 ទម្លាក់សំឡេងដើមទាប (12% Background)": "low",
    "🔈 ទម្លាក់សំឡេងដើមតិច (25% Background)": "soft",
}

# =========================================================
# MULTI-THEME STUDIO COLOR PALETTES (4 SWITCHABLE STYLES)
# =========================================================
THEMES = {
    "pink": {
        "label": "🌸 Sakura Pink",
        "bg_app": "#0f070c",
        "bg_shell": "#190c14",
        "bg_card": "#24111d",
        "bg_elevated": "#331829",
        "bg_input": "#140910",
        "bg_hover": "#472139",
        "border_card": "#831843",
        "border_subtle": "#501734",
        "accent": "#ec4899",
        "accent_bright": "#f472b6",
        "accent_dark": "#db2777",
        "accent_hover": "#be185d",
        "secondary": "#f9a8d4",
        "secondary_bg": "#3b1529",
        "secondary_hover": "#f472b6",
        "violet": "#e879f9",
        "violet_bg": "#2e1438",
        "amber": "#fbcfe8",
        "amber_bg": "#381829",
        "danger": "#fb7185",
        "danger_bg": "#3b121e",
        "success": "#f472b6",
        "success_bg": "#331426",
        "text_primary": "#fdf2f8",
        "text_secondary": "#fbcfe8",
        "text_muted": "#b8829e",
    },
}
def speed_to_tts_rate(speed_factor):
    pct = int(round((float(speed_factor) - 1.0) * 100))
    pct = max(-50, min(100, pct))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"

def pitch_to_tts_str(pitch_hz):
    val = int(round(float(pitch_hz)))
    val = max(-25, min(25, val))
    return f"+{val}Hz" if val >= 0 else f"{val}Hz"

def find_binary(name):
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        exe = f"{name}.exe"
        candidates = [
            ROOT / exe,
            BASE_DIR / exe,
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ffmpeg" / "bin" / exe,
            Path(r"C:\ffmpeg\bin") / exe,
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / exe,
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "chocolatey" / "bin" / exe,
        ]
        for c in candidates:
            if c.exists():
                return str(c)
    return name

FFMPEG_BIN = find_binary("ffmpeg")
FFPROBE_BIN = find_binary("ffprobe")

def check_ffmpeg_available():
    try:
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        p = subprocess.run(
            [FFMPEG_BIN, "-version"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            creationflags=creationflags
        )
        return p.returncode == 0
    except Exception:
        return False

def run_cmd(args):
    cmd = list(args)
    if cmd:
        if cmd[0] == "ffmpeg":
            cmd[0] = FFMPEG_BIN
        elif cmd[0] == "ffprobe":
            cmd[0] = FFPROBE_BIN
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        p = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", creationflags=creationflags
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "រកមិនឃើញកម្មវិធី FFmpeg នៅក្នុងម៉ាស៊ីនទេ!\n"
            "សូមដំឡើង FFmpeg (ឧ. តាម PowerShell: winget install Gyan.FFmpeg ឬ choco install ffmpeg) ហើយបើកកម្មវិធីម្ដងទៀត។"
        ) from exc
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-2500:] or "FFmpeg command failed")
    return p.stdout

def get_media_duration(video_path):
    try:
        out = run_cmd([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)
        ])
        val = float((out or "0").strip())
        return val if val > 0 else None
    except Exception:
        return None

def has_audio_stream(video_path):
    try:
        out = run_cmd([
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=index", "-of", "csv=p=0", str(video_path)
        ])
        return bool((out or "").strip())
    except Exception:
        return False

def get_video_info(video_path):
    info = {"duration": None, "duration_sec": 0.0, "res": "", "fps": "", "size_mb": ""}
    try:
        p = Path(video_path)
        if p.exists():
            mb = p.stat().st_size / (1024 * 1024)
            info["size_mb"] = f"{mb:.1f} MB"
        out = run_cmd([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate",
            "-of", "json", str(video_path)
        ])
        data = json.loads(out or "{}")
        streams = data.get("streams") or []
        if streams:
            w = streams[0].get("width")
            h = streams[0].get("height")
            if w and h:
                info["res"] = f"{w}x{h}"
            rfr = streams[0].get("r_frame_rate", "")
            if "/" in rfr:
                num, den = rfr.split("/", 1)
                if float(den or 1) != 0:
                    fps_val = round(float(num) / float(den), 1)
                    info["fps"] = f"{fps_val} fps"
    except Exception:
        pass
    dur = get_media_duration(video_path)
    if dur:
        info["duration_sec"] = dur
        mins = int(dur // 60)
        secs = int(dur % 60)
        info["duration"] = f"{mins:02d}:{secs:02d}"
    return info

def build_atempo_filter(speed_factor):
    if abs(speed_factor - 1.0) < 1e-6:
        return None
    factors = []
    rem = float(speed_factor)
    while rem > 2.0:
        factors.append(2.0)
        rem /= 2.0
    while rem < 0.5:
        factors.append(0.5)
        rem /= 0.5
    factors.append(round(rem, 4))
    return ",".join(f"atempo={f}" for f in factors)

def build_clean_voice_filter(speed_factor, denoise_strength="medium"):
    nr_map = {
        "light": "afftdn=nf=-26:nr=6:nt=w",
        "medium": "afftdn=nf=-30:nr=9:nt=w",
        "strong": "afftdn=nf=-34:nr=12:nt=w",
    }
    nr_filter = nr_map.get(denoise_strength, nr_map["medium"])
    chain = [
        "highpass=f=65",
        "lowpass=f=14500",
        nr_filter,
        "equalizer=f=150:width_type=o:width=1.2:g=2.8",
        "equalizer=f=420:width_type=o:width=1.3:g=-1.2",
        "equalizer=f=2800:width_type=o:width=1.3:g=2.6",
        "equalizer=f=6800:width_type=o:width=1.4:g=-2.2",
        "acompressor=threshold=-20dB:ratio=2.0:attack=12:release=130:makeup=2.2dB",
        "alimiter=limit=0.95:attack=5:release=50",
    ]
    atempo_expr = build_atempo_filter(speed_factor)
    if atempo_expr:
        chain.append(atempo_expr)
    chain.append("loudnorm=I=-14.0:TP=-1.0:LRA=10")
    return ",".join(chain)

def detect_role_and_clean_line(line_text, default_role="narrator"):
    s = re.sub(r"[ \t]+", " ", (line_text or "")).strip()
    s = s.replace("**", "").replace("__", "").strip()
    if not s:
        return default_role, ""
    s = re.sub(
        r"^(?:\[?(?:តួស្រី|តួប្រុស|អ្នកនិទាន|តួអង្គស្រី|តួអង្គប្រុស)\]?|ស្រី|ប្រុស|អ្នកសម្រាយ|សម្រាយ|អ្នករៀបរាប់|និទាន)\s*[:：\-–—]\s*",
        "",
        s,
    ).strip()
    return default_role, s

def clean_and_format_khmer_script(raw_text):
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = []
    for line in text.split("\n"):
        _role, cleaned = detect_role_and_clean_line(line)
        if cleaned:
            lines.append(cleaned)
    return "\n\n".join(lines)

def infer_character_profile(sentence_text, turn_index=0):
    s = (sentence_text or "").strip()

    if re.match(r"^(តួអង្គ\s*ទី\s*2|តួទី\s*2|អ្នកទី\s*2|នាង|ស្រី|ក្មេង)", s):
        return 1.06, +6, "តួអង្គទី២/សំឡេងខ្ពស់"
    if re.match(r"^(តួអង្គ\s*ទី\s*1|តួទី\s*1|អ្នកទី\s*1|មេទ័ព|ចាស់|ព្រះ|លោក)", s):
        return 0.96, -5, "តួអង្គទី១/សំឡេងទាប"

    fast_keywords = [
        "ភ្លាម", "រត់", "ប្រយុទ្ធ", "វាយ", "ស្ទុះ", "តក់ស្លុត", "ស្រែក",
        "ប្រញាប់", "គ្រោះថ្នាក់", "លោត", "ហោះ", "កំហឹង", "ផ្ទុះ", "ឆាប់"
    ]
    high_pitch_keywords = [
        "ស្រែក", "តក់ស្លុត", "ភ្ញាក់", "សួរ", "ហេតុអ្វី", "អូ", "អ្ហា", "នាង", "ក្មេង"
    ]
    low_pitch_keywords = [
        "យឺត", "កំសត់", "ទឹកភ្នែក", "អាថ៌កំបាំង", "ស្ងប់ស្ងាត់", "គិត",
        "សោកស្ដាយ", "ចាស់", "ព្រះ", "រាជវាំង", "យប់", "សន្យា", "ធ្ងន់"
    ]

    mult = 1.0
    pitch = 0
    mood = "ធម្មតា"

    if any(k in s for k in fast_keywords) or "!" in s or "！" in s:
        mult = 1.10
        mood = "រស់រវើក/រហ័ស"
    elif any(k in s for k in low_pitch_keywords) or "…" in s or "..." in s:
        mult = 0.92
        mood = "ជ្រាលជ្រៅ/មានអារម្មណ៍"
    else:
        mult = 1.02
        mood = "ធម្មជាតិ/រស់រវើក"

    if "?" in s or "？" in s:
        pitch += 6
    elif any(k in s for k in high_pitch_keywords) or "!" in s or "！" in s:
        pitch += 4
    if any(k in s for k in low_pitch_keywords):
        pitch -= 4

    if pitch == 0 and turn_index > 0:
        pitch = 3 if (turn_index % 2 == 1) else -3

    pitch = max(-14, min(14, pitch))
    return mult, pitch, mood

def _resolve_voice_style(selected_voice_id, turn_index=0, gender=None):
    if selected_voice_id == "auto-dialogue":
        if gender == "male":
            return "km-KH-PisethNeural", 0.98, -3, "តួប្រុស (ពិសិដ្ឋ)"
        if gender == "female":
            return "km-KH-SreymomNeural", 1.01, +2, "តួស្រី (ស្រីមុំ)"
        if turn_index % 2 == 0:
            return "km-KH-PisethNeural", 0.98, -3, "សំឡេងទី១ (ពិសិដ្ឋ)"
        return "km-KH-SreymomNeural", 1.01, +2, "សំឡេងទី២ (ស្រីមុំ)"
    if selected_voice_id == "story-dynamic":
        if gender == "female" or (gender is None and turn_index % 3 == 1):
            return "km-KH-SreymomNeural", 1.01, +2, "តួស្រី (ស្រីមុំ)"
        return "km-KH-PisethNeural", 0.97, -3, "អ្នកសម្រាយ (ពិសិដ្ឋ)"
    if selected_voice_id == "sreymom-expressive":
        return "km-KH-SreymomNeural", 1.02, +3, "ស្រីមុំ រស់រវើក"
    if selected_voice_id == "piseth-energetic":
        return "km-KH-PisethNeural", 1.02, -2, "ពិសិដ្ឋ រហ័សរហួន"
    if selected_voice_id == "km-KH-SreymomNeural":
        return "km-KH-SreymomNeural", 0.99, +1, "ស្រីមុំ ទន់ភ្លន់"
    return "km-KH-PisethNeural", 0.97, -3, "ពិសិដ្ឋ ធ្ងន់មាំ"

def build_character_segments(khmer_text, base_speed, pace_mode, selected_voice_id="auto-dialogue"):
    formatted = clean_and_format_khmer_script(khmer_text)
    if not formatted:
        return []
    blocks = [b.strip() for b in formatted.split("\n\n") if b.strip()]
    segments = []
    idx = 0
    for blk in blocks:
        _role, blk_clean = detect_role_and_clean_line(blk)
        if not blk_clean:
            continue
        pieces = re.split(r"(?<=[។!?！？])\s*", blk_clean)
        units = []
        cur = ""
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            while len(piece) > 460:
                cut = piece.rfind(" ", 0, 460)
                if cut < 230:
                    cut = 460
                if cur:
                    units.append(cur.strip())
                    cur = ""
                units.append(piece[:cut].strip())
                piece = piece[cut:].strip()
            if len(cur) + len(piece) + 1 <= 460:
                cur = (cur + " " + piece).strip()
            else:
                if cur:
                    units.append(cur.strip())
                cur = piece
        if cur:
            units.append(cur.strip())

        for u in units:
            if not u:
                continue
            seg_voice, role_mult, role_pitch, role_label = _resolve_voice_style(selected_voice_id, turn_index=idx)

            if pace_mode == "character":
                emo_mult, emo_pitch, mood = infer_character_profile(u, turn_index=idx)
            else:
                emo_mult, emo_pitch, mood = 1.0, 0, "ថេរ"

            voice_base = 1.08 if pace_mode == "character" else 1.05
            eff_speed = max(0.95, min(1.35, round(voice_base * role_mult * emo_mult, 3)))
            eff_pitch = max(-16, min(16, int(role_pitch + emo_pitch)))
            segments.append({
                "text": u,
                "role": "dialogue",
                "role_label": role_label,
                "voice_id": seg_voice,
                "speed": eff_speed,
                "pitch": eff_pitch,
                "mood": f"{role_label} · {mood}",
                "rate_str": speed_to_tts_rate(eff_speed),
                "pitch_str": pitch_to_tts_str(eff_pitch),
            })
            idx += 1
    return segments

def parse_timed_lines(raw_text, chunk_offset_sec=0.0):
    entries = []
    if not raw_text:
        return entries

    def _to_sec(ts):
        parts = [float(x) for x in ts.strip().split(":")]
        if len(parts) == 3:
            return parts[0] * 3600.0 + parts[1] * 60.0 + parts[2]
        if len(parts) == 2:
            return parts[0] * 60.0 + parts[1]
        return float(parts[0])

    ts_pat = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:\.\d+)?"
    line_re = re.compile(
        rf"^[\-\*\•\s]*\[?({ts_pat})\s*[-–~to]+\s*({ts_pat})\]?\s*(?:\[(M|F|MALE|FEMALE|N|NARRATOR)\]|(M|F|MALE|FEMALE)\s*[:：])?\s*(.+)$",
        re.IGNORECASE,
    )

    for line in raw_text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if not s:
            continue
        m = line_re.match(s)
        if m:
            st = chunk_offset_sec + _to_sec(m.group(1))
            en = chunk_offset_sec + _to_sec(m.group(2))
            spk = (m.group(3) or m.group(4) or "").upper()
            gender = "male" if spk.startswith("M") else ("female" if spk.startswith("F") else None)
            txt = clean_and_format_khmer_script(m.group(5))
            if txt:
                if en <= st:
                    en = st + max(1.5, len(txt) * 0.08)
                entries.append({
                    "start": max(0.0, st),
                    "end": max(st + 0.5, en),
                    "gender": gender,
                    "text": txt,
                })
        else:
            cleaned = clean_and_format_khmer_script(s)
            if cleaned:
                entries.append({
                    "start": None,
                    "end": None,
                    "gender": None,
                    "text": cleaned,
                })
    return entries

def build_timed_character_segments(timed_entries, base_speed, pace_mode, selected_voice_id="auto-dialogue", total_duration=None):
    segments = []
    idx = 0
    vid_speed = max(0.5, min(2.5, float(base_speed or 1.0)))

    # Normalize & prevent overlapping intervals for exact lip-sync windows
    cleaned_items = []
    for item in timed_entries:
        txt = (item.get("text") or "").strip()
        if not txt:
            continue
        st = (item["start"] / vid_speed) if item.get("start") is not None else None
        en = (item["end"] / vid_speed) if item.get("end") is not None else None
        if st is not None and en is not None and en <= st:
            en = st + max(0.8, len(txt) / 14.0)
        cleaned_items.append({
            "text": txt,
            "start": st,
            "end": en,
            "gender": item.get("gender"),
        })

    for i_item, item in enumerate(cleaned_items):
        txt = item["text"]
        st = item["start"]
        en = item["end"]
        gender = item["gender"]

        next_st = None
        if i_item + 1 < len(cleaned_items) and cleaned_items[i_item + 1]["start"] is not None:
            next_st = cleaned_items[i_item + 1]["start"]

        pieces = [p.strip() for p in re.split(r"(?<=[។!?！？])\s*", txt) if p.strip()]
        if not pieces:
            pieces = [txt]

        total_chars = max(1, sum(len(p) for p in pieces))
        cur_t = st
        for p_i, piece in enumerate(pieces):
            seg_st = None
            seg_en = None
            if st is not None and en is not None and en > st:
                weight = len(piece) / total_chars
                span = max(0.35, (en - st) * weight)
                seg_st = cur_t
                seg_en = (en if p_i == len(pieces) - 1 else min(en, seg_st + span))
                cur_t = seg_en

            seg_voice, role_mult, role_pitch, role_label = _resolve_voice_style(selected_voice_id, turn_index=idx, gender=gender)

            if pace_mode == "character":
                emo_mult, emo_pitch, mood = infer_character_profile(piece, turn_index=idx)
            else:
                emo_mult, emo_pitch, mood = 1.0, 0, "ថេរ"

            # Keep base speed natural (1.03) so Khmer pronunciation sounds melodic and clear
            voice_base = 1.03 if pace_mode == "character" else 1.00
            eff_speed = max(0.92, min(1.30, round(voice_base * role_mult * emo_mult, 3)))
            eff_pitch = max(-12, min(12, int(role_pitch + emo_pitch)))

            # Lip-sync window fit: ensure spoken audio finishes before mouth closes / next speaker starts
            if seg_st is not None and seg_en is not None:
                hard_end = seg_en
                if next_st is not None and next_st > seg_st + 0.35:
                    hard_end = min(max(seg_en, next_st - 0.05), seg_en + 0.35)
                avail = max(0.40, hard_end - seg_st)
                # Khmer neural TTS averages ~12.8 Khmer chars/sec at 1.0x
                est_dur = max(0.35, len(piece) / (12.8 * eff_speed))
                if est_dur > avail * 0.96:
                    fit_ratio = min(1.55, est_dur / max(0.38, avail * 0.95))
                    eff_speed = max(1.0, min(1.62, round(eff_speed * fit_ratio, 3)))
                elif est_dur < avail * 0.65 and avail <= 3.5:
                    # Slightly relax speed when window is roomy so voice sounds warm and unhurried
                    eff_speed = max(0.92, round(eff_speed * 0.95, 3))

            segments.append({
                "text": piece,
                "start": seg_st,
                "end": seg_en,
                "next_start": next_st if p_i == len(pieces) - 1 else None,
                "role": "dialogue",
                "role_label": role_label,
                "voice_id": seg_voice,
                "speed": eff_speed,
                "pitch": eff_pitch,
                "mood": f"{role_label} · {mood}",
                "rate_str": speed_to_tts_rate(eff_speed),
                "pitch_str": pitch_to_tts_str(eff_pitch),
            })
            idx += 1
    return segments

def concat_quote(path):
    return str(Path(path)).replace("\\", "/").replace("'", r"'\''")

def sanitize_tts_text(raw_txt):
    t = re.sub(r"[\U00010000-\U0010FFFF]", " ", str(raw_txt or ""))
    t = re.sub(r"[*#_~`<>{}\[\]|\\^]+", " ", t)
    t = re.sub(r"\.{2,}|…+", " ។ ", t)
    t = re.sub(r"([,፣;；])", r"\1 ", t)
    t = re.sub(r"([។!?！？])", r"\1 ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not re.search(r"[\u1780-\u17FFa-zA-Z0-9]", t):
        return ""
    return t

async def make_edge_audio_segments(segments, voice_id, out_dir, status_callback):
    out_dir = Path(out_dir)
    total = len(segments)
    sem = asyncio.Semaphore(5)
    done_counter = {"count": 0}
    results_by_idx = {}

    async def _synth_one(i, seg):
        async with sem:
            clean_txt = sanitize_tts_text(seg.get("text", ""))
            if not clean_txt:
                done_counter["count"] += 1
                return i, None
            seg_voice_id = seg.get("voice_id") or voice_id
            target = out_dir / f"khmer_voice_{i:04d}.mp3"
            last_error = None
            strategies = [
                (seg_voice_id, seg["rate_str"], seg["pitch_str"]),
                (seg_voice_id, seg["rate_str"], "+0Hz"),
                (seg_voice_id, "+0%", "+0Hz"),
                ("km-KH-SreymomNeural", "+0%", "+0Hz"),
            ]
            for attempt, (v_id, r_str, p_str) in enumerate(strategies):
                try:
                    if target.exists():
                        target.unlink()
                    communicate = edge_tts.Communicate(
                        clean_txt, str(v_id),
                        rate=r_str, pitch=p_str
                    )
                    await communicate.save(str(target))
                    if target.exists() and target.stat().st_size > 800:
                        last_error = None
                        break
                    raise RuntimeError("Edge TTS បានបង្កើតឯកសារសំឡេងទទេ")
                except Exception as exc:
                    last_error = exc
                    await asyncio.sleep(0.6 * (attempt + 1))

            if last_error:
                try:
                    run_cmd([
                        "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                        "-t", "0.25", "-c:a", "libmp3lame", "-b:a", "64k", str(target)
                    ])
                except Exception:
                    pass

            done_counter["count"] += 1
            status_callback(
                f"🎙️ បង្កើតសំឡេងតួអង្គ {done_counter['count']}/{total} ({seg['mood']})…",
                pct=55 + int(25 * done_counter["count"] / max(1, total))
            )
            if target.exists() and target.stat().st_size > 200:
                return i, target
            raise RuntimeError(f"Edge TTS មិនអាចបង្កើតសំឡេងផ្នែកទី {i} បានទេ៖ {last_error}")

    tasks = [_synth_one(i, seg) for i, seg in enumerate(segments, 1)]
    for coro in asyncio.as_completed(tasks):
        idx_val, file_path = await coro
        if file_path is not None:
            results_by_idx[idx_val] = file_path

    audio_files = [results_by_idx[k] for k in sorted(results_by_idx.keys())]
    if not audio_files:
        raise RuntimeError("Edge TTS មិនអាចបង្កើតសំឡេងបានទេ។ សូមពិនិត្យការភ្ជាប់អ៊ីនធឺណិត ឬអត្ថបទបកប្រែ។")
    return audio_files

def discover_models(client):
    available = []
    try:
        for name in client.list_models():
            clean = name.replace("models/", "").strip()
            if not clean:
                continue
            if any(bad in clean.lower() for bad in ["embedding", "imagen", "veo", "aqa", "bisect", "tts", "robotics", "computer-use", "1.0", "1.5"]):
                continue
            if "gemini" in clean and ("flash" in clean or "pro" in clean):
                if clean not in available:
                    available.append(clean)
    except LicenseError:
        raise
    except Exception:
        pass

    ordered = []
    for pref in PREFERRED_MODELS:
        if pref in available and pref not in ordered:
            ordered.append(pref)
    for item in available:
        if item not in ordered:
            ordered.append(item)
    return ordered or PREFERRED_MODELS


# =========================================================
# CUSTOM ROUNDED CANVAS BUTTON & TOOLTIP UX/UI ENGINE
# =========================================================

class ToolTip:
    """Modern floating tooltip styled to match active theme."""
    def __init__(self, widget, text, get_theme_fn):
        self.widget = widget
        self.text = text
        self.get_theme = get_theme_fn
        self.tip_win = None
        self._after_id = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e=None):
        self._cancel()
        self._after_id = self.widget.after(380, self._show)

    def _cancel(self):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        if self.tip_win or not self.text:
            return
        t = self.get_theme()
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tw.attributes("-topmost", True)
            frame = tk.Frame(tw, bg=t["bg_elevated"], highlightbackground=t["accent_bright"], highlightthickness=1)
            frame.pack()
            tk.Label(
                frame, text=self.text, bg=t["bg_elevated"], fg=t["text_primary"],
                font=("Khmer OS Siemreap", 8), padx=10, pady=5, justify="left"
            ).pack()
            self.tip_win = tw
        except Exception:
            self.tip_win = None

    def _hide(self, _e=None):
        self._cancel()
        if self.tip_win:
            try:
                self.tip_win.destroy()
            except Exception:
                pass
            self.tip_win = None


class StudioButton(tk.Canvas):
    """
    Custom Canvas-drawn Pill / Rounded Button with:
    - True rounded corners
    - Glowing border & subtle 3D highlight rim
    - Smooth Hover & Press states
    - Dynamic theme & active state switching
    """
    def __init__(self, parent, text, command, variant="secondary", height=36, radius=10, font_size=9, width=None):
        self._parent_bg = parent.cget("bg")
        super().__init__(
            parent, height=height, bg=self._parent_bg,
            highlightthickness=0, bd=0, cursor="hand2"
        )
        if width is not None:
            self.configure(width=width)
        self._text = text
        self._command = command
        self._variant = variant
        self._radius = radius
        self._font = ("Khmer OS Siemreap", font_size, "bold")
        self._hovered = False
        self._pressed = False
        self._active = False
        self._colors = {
            "fill": "#162238",
            "hover": "#1e2f4d",
            "press": "#0f172a",
            "border": "#2b3f63",
            "border_hover": "#34d399",
            "fg": "#f8fafc",
            "parent_bg": self._parent_bg,
        }

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def apply_palette(self, colors_dict):
        self._colors.update(colors_dict)
        if "parent_bg" in colors_dict:
            self.configure(bg=colors_dict["parent_bg"])
        self._redraw()

    def set_text(self, new_text):
        self._text = new_text
        self._redraw()

    def set_active(self, is_active: bool):
        self._active = bool(is_active)
        self._redraw()

    def set_variant(self, variant: str):
        self._variant = variant

    @property
    def variant(self):
        return self._variant

    def _on_enter(self, _e):
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e):
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e):
        self._pressed = True
        self._redraw()

    def _on_release(self, _e):
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and self._hovered and callable(self._command):
            self._command()

    def _round_rect_points(self, x1, y1, x2, y2, r):
        r = min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0)
        return [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]

    def _redraw(self):
        self.delete("all")
        w = max(20, self.winfo_width())
        h = max(18, self.winfo_height())

        if self._pressed:
            fill = self._colors.get("press", self._colors["fill"])
            border = self._colors.get("border_hover", self._colors["border"])
        elif self._active:
            fill = self._colors.get("active_fill", self._colors["fill"])
            border = self._colors.get("active_border", self._colors["border_hover"])
        elif self._hovered:
            fill = self._colors.get("hover", self._colors["fill"])
            border = self._colors.get("border_hover", self._colors["border"])
        else:
            fill = self._colors["fill"]
            border = self._colors["border"]

        fg = self._colors.get("active_fg", self._colors["fg"]) if self._active else self._colors["fg"]

        pad = 1.5
        offset_y = 1 if self._pressed else 0
        pts = self._round_rect_points(pad, pad + offset_y, w - pad, h - pad, self._radius)
        self.create_polygon(pts, smooth=True, fill=fill, outline=border, width=1.5)

        # Subtle top specular highlight line for 3D glass feel
        if not self._pressed and w > 30:
            self.create_line(
                pad + self._radius, pad + 2, w - pad - self._radius, pad + 2,
                fill="#ffffff", stipple="gray25", width=1
            )

        self.create_text(
            w / 2.0, (h / 2.0) + offset_y,
            text=self._text, fill=fg, font=self._font, anchor="center"
        )


class EmbeddedVideoPlayer:
    """In-App Studio Monitor Player with custom StudioButton controls & volume slider."""
    def __init__(self, root, canvas_label, time_label, seek_scale, play_btn, cache_dir, on_video_click=None):
        self.root = root
        self.canvas_label = canvas_label
        self.time_label = time_label
        self.seek_scale = seek_scale
        self.play_btn = play_btn
        self.cache_dir = Path(cache_dir)
        self.on_video_click = on_video_click

        self.video_path = ""
        self.duration = 0.0
        self.playing = False
        self.paused = False
        self.seeking = False
        self.current_time = 0.0
        self.photo_ref = None
        self.after_id = None
        self.volume = 1.0
        self.muted = False

        self.wav_path = None
        self.stop_audio_flag = threading.Event()
        self.active_mode = "source"
        self._frame_busy = False
        self._last_frame_render = -999.0
        self._last_tick = 0.0
        self._prep_token = 0

        self.canvas_label.bind("<Button-1>", self._handle_canvas_click)

    def _handle_canvas_click(self, _e=None):
        if self.video_path:
            self.toggle_play()
        elif self.on_video_click:
            self.on_video_click()

    def _fmt_time(self, sec):
        sec = max(0, int(sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def set_volume(self, vol_float, muted=False):
        self.volume = max(0.0, min(1.5, float(vol_float)))
        self.muted = bool(muted)
        if self.playing:
            self._stop_wav()
            self._last_tick = time.monotonic()
            self.stop_audio_flag.clear()
            threading.Thread(target=self._play_wav_segment, args=(self.current_time,), daemon=True).start()

    def jump_by(self, delta_sec):
        if not self.video_path:
            return
        new_t = max(0.0, min(self.duration, self.current_time + float(delta_sec)))
        self.current_time = new_t
        self._request_frame_async(new_t)
        if self.playing:
            self._stop_wav()
            self._last_tick = time.monotonic()
            self.stop_audio_flag.clear()
            threading.Thread(target=self._play_wav_segment, args=(new_t,), daemon=True).start()

    def _prepare_cache_for_video(self, path, mode_tag):
        p = Path(path)
        if not p.exists():
            return
        self.stop()
        self.video_path = str(p)
        self.active_mode = mode_tag
        self._prep_token += 1
        token = self._prep_token

        dur = get_media_duration(p)
        self.duration = dur if dur and dur > 0 else 10.0
        self.current_time = 0.0
        self.seek_scale.config(from_=0.0, to=self.duration)
        self.seek_scale.set(0.0)
        self.time_label.config(text=f"00:00 / {self._fmt_time(self.duration)}")
        self.wav_path = None

        def _bg_prep():
            wav_out = self.cache_dir / f"player_audio_{mode_tag}_{token}.wav"
            extracted_wav = None
            try:
                run_cmd([
                    "ffmpeg", "-y", "-i", str(p),
                    "-vn", "-ac", "1", "-ar", "22050", "-f", "wav", str(wav_out)
                ])
                if wav_out.exists() and wav_out.stat().st_size > 100:
                    extracted_wav = wav_out
            except Exception:
                extracted_wav = None

            if token == self._prep_token:
                self.wav_path = extracted_wav
                self._request_frame_async(0.0)

        threading.Thread(target=_bg_prep, daemon=True).start()

    def _request_frame_async(self, sec):
        if self._frame_busy or not self.video_path or not Path(self.video_path).exists():
            return
        self._frame_busy = True
        v_path = self.video_path
        target_sec = max(0.0, min(sec, self.duration))
        frame_ppm = self.cache_dir / f"frame_{threading.get_ident()}.ppm"

        def _worker():
            try:
                run_cmd([
                    "ffmpeg", "-y", "-ss", f"{target_sec:.3f}", "-i", v_path,
                    "-frames:v", "1", "-vf", "scale=456:256:force_original_aspect_ratio=decrease",
                    str(frame_ppm)
                ])
                if frame_ppm.exists() and frame_ppm.stat().st_size > 0:
                    self.root.after(0, lambda fp=frame_ppm, s=target_sec: self._apply_frame(fp, s))
                else:
                    self._frame_busy = False
            except Exception:
                self._frame_busy = False

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_frame(self, frame_ppm, sec):
        try:
            if frame_ppm.exists() and frame_ppm.stat().st_size > 0:
                photo = tk.PhotoImage(file=str(frame_ppm))
                self.photo_ref = photo
                self.canvas_label.config(image=photo, text="")
        except Exception:
            pass
        finally:
            self._frame_busy = False
        if not self.seeking:
            self.seek_scale.set(sec)
        self.time_label.config(text=f"{self._fmt_time(sec)} / {self._fmt_time(self.duration)}")

    def _play_wav_segment(self, start_sec):
        if os.name != "nt" or self.muted or self.volume <= 0.01:
            return
        if not self.wav_path or not Path(self.wav_path).exists():
            return
        try:
            import winsound
            seg_wav = self.cache_dir / "seg_play.wav"
            cmd = [
                "ffmpeg", "-y", "-ss", f"{start_sec:.2f}", "-i", str(self.wav_path),
            ]
            if abs(self.volume - 1.0) > 0.02:
                cmd.extend(["-af", f"volume={self.volume:.2f}"])
            cmd.extend(["-ac", "1", "-ar", "22050", "-f", "wav", str(seg_wav)])
            run_cmd(cmd)
            if seg_wav.exists() and seg_wav.stat().st_size > 100 and not self.stop_audio_flag.is_set():
                winsound.PlaySound(str(seg_wav), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except Exception:
            pass

    def _stop_wav(self):
        self.stop_audio_flag.set()
        if os.name == "nt":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

    def toggle_play(self):
        if not self.video_path:
            if self.on_video_click:
                self.on_video_click()
            else:
                messagebox.showinfo("Player", "សូមជ្រើសរើសវីដេអូ ឬបង្កើត Preview ជាមុនសិន។")
            return
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        if not self.video_path:
            return
        if self.current_time >= self.duration - 0.1:
            self.current_time = 0.0
        self.playing = True
        self.paused = False
        self.play_btn.set_text("⏸ ផ្អាក")
        self.stop_audio_flag.clear()
        self._last_tick = time.monotonic()
        self._last_frame_render = -999.0
        threading.Thread(target=self._play_wav_segment, args=(self.current_time,), daemon=True).start()
        self._loop()

    def pause(self):
        self.playing = False
        self.paused = True
        self.play_btn.set_text("▶ ចាក់")
        self._stop_wav()
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None

    def stop(self):
        self.playing = False
        self.paused = False
        self.current_time = 0.0
        self.play_btn.set_text("▶ ចាក់")
        self._stop_wav()
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        if self.video_path:
            self._request_frame_async(0.0)

    def on_seek_start(self, _event=None):
        self.seeking = True
        if self.playing:
            self._stop_wav()

    def on_seek_release(self, _event=None):
        if not self.video_path:
            self.seeking = False
            return
        target_sec = float(self.seek_scale.get())
        self.current_time = max(0.0, min(target_sec, self.duration))
        self.seeking = False
        self._request_frame_async(self.current_time)
        if self.playing:
            self._last_tick = time.monotonic()
            self.stop_audio_flag.clear()
            threading.Thread(target=self._play_wav_segment, args=(self.current_time,), daemon=True).start()

    def _loop(self):
        if not self.playing:
            return
        now = time.monotonic()
        dt = now - self._last_tick
        self._last_tick = now
        if not self.seeking:
            self.current_time += dt

        if self.current_time >= self.duration:
            self.current_time = self.duration
            self._request_frame_async(self.current_time)
            self.pause()
            return

        if abs(self.current_time - self._last_frame_render) >= 0.40 and not self._frame_busy:
            self._last_frame_render = self.current_time
            self._request_frame_async(self.current_time)
        else:
            if not self.seeking:
                self.seek_scale.set(self.current_time)
            self.time_label.config(text=f"{self._fmt_time(self.current_time)} / {self._fmt_time(self.duration)}")

        self.after_id = self.root.after(110, self._loop)


class App:
    def __init__(self, root, license_client):
        self.root = root
        self.license_client = license_client
        self.theme_key = "pink"
        self.t = THEMES[self.theme_key]

        self.root.title("💎 សម្រាយរឿង | SAMRAY REUNG — Nexus Studio v31 · Full Style & UX/UI")
        self.root.geometry("1460x960")
        self.root.minsize(1220, 830)
        self.root.configure(bg=self.t["bg_app"])

        self.video = ""
        self.preview_video = ""
        self.saved_output = ""
        self.cached_khmer_text = ""
        self.cached_timed_entries = []
        self.busy = False
        self.preview_dir = Path(tempfile.mkdtemp(prefix="samray_preview_"))
        self.speed_factor_var = tk.DoubleVar(value=1.0)
        self.player_vol_var = tk.DoubleVar(value=100.0)
        self.player_muted = False
        self.font_size = 12
        self._live_speed_timer = None
        self._bg_photo = None
        self._logo_photo = None
        self._toast_win = None
        self._active_player_mode = "source"
        self._active_step = 1
        self._all_buttons = []
        self._theme_swatches = {}

        self.project = {
            "video": "",
            "translation": "",
            "voice": list(VOICE_MAP)[0],
            "pace_mode": list(PACE_MODE_MAP)[0],
            "speed": 1.0,
            "bg_audio": list(BG_AUDIO_MAP)[0],
            "output": "",
            "theme": self.theme_key,
        }
        self._style()
        self._ui()
        self._apply_background_image()
        self.apply_theme(self.theme_key, silent=True)

        self.player = EmbeddedVideoPlayer(
            self.root, self.video_canvas, self.time_label,
            self.seek_scale, self.play_btn, self.preview_dir,
            on_video_click=self.pick_video
        )
        self._bind_shortcuts()
        self._refresh_system_health()
        self._update_workflow_step(1)
        self._update_script_stats()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_background_image(self):
        bg_file = BASE_DIR / "assets" / "khmer_bg.png"
        if Image and ImageTk and bg_file.exists():
            try:
                img = Image.open(bg_file)
                self._bg_photo = ImageTk.PhotoImage(img)
                self.bg_label = tk.Label(self.root, image=self._bg_photo, bd=0)
                self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)
                self.bg_label.lower()
            except Exception:
                pass

    def _on_close(self):
        try:
            self.player.stop()
        except Exception:
            pass
        shutil.rmtree(self.preview_dir, ignore_errors=True)
        self.root.destroy()

    def _style(self):
        style = ttk.Style()
        style.theme_use("clam")
        self._update_ttk_styles()

    def _update_ttk_styles(self):
        t = self.t
        style = ttk.Style()
        style.configure(
            "Studio.Horizontal.TProgressbar",
            troughcolor=t["bg_input"],
            background=t["accent"],
            bordercolor=t["border_subtle"],
            lightcolor=t["accent_bright"],
            darkcolor=t["accent_dark"],
            thickness=8,
        )
        style.configure(
            "TCombobox",
            fieldbackground=t["bg_elevated"],
            background=t["bg_elevated"],
            foreground=t["text_primary"],
            arrowcolor=t["accent_bright"],
            bordercolor=t["border_subtle"],
            lightcolor=t["bg_elevated"],
            darkcolor=t["bg_elevated"],
            padding=6,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", t["bg_elevated"]), ("focus", t["bg_hover"])],
            foreground=[("readonly", t["text_primary"])],
            bordercolor=[("focus", t["accent"])],
        )

    def _bind_shortcuts(self):
        self.root.bind("<Control-o>", lambda _e: self.pick_video())
        self.root.bind("<Control-O>", lambda _e: self.pick_video())
        self.root.bind("<Control-Return>", lambda _e: self.start())
        self.root.bind("<Control-s>", lambda _e: self.save_video_file())
        self.root.bind("<Control-S>", lambda _e: self.save_video_file())
        self.root.bind("<Control-Shift-S>", lambda _e: self.save_project())
        self.root.bind("<F1>", lambda _e: self.show_shortcuts_modal())
        self.root.bind("<Escape>", lambda _e: self.player.stop())
        self.root.bind("<space>", self._on_space_key)
        self.root.bind("<Left>", self._on_left_key)
        self.root.bind("<Right>", self._on_right_key)

    def _is_typing_in_editor(self):
        w = self.root.focus_get()
        return isinstance(w, (tk.Text, tk.Entry, ttk.Entry))

    def _on_space_key(self, _e):
        if self._is_typing_in_editor():
            return
        self.player.toggle_play()
        return "break"

    def _on_left_key(self, _e):
        if self._is_typing_in_editor():
            return
        self.player.jump_by(-5.0)
        return "break"

    def _on_right_key(self, _e):
        if self._is_typing_in_editor():
            return
        self.player.jump_by(5.0)
        return "break"

    def show_toast(self, message, kind="info", duration_ms=2600):
        if self._toast_win:
            try:
                self._toast_win.destroy()
            except Exception:
                pass
            self._toast_win = None

        t = self.t
        palette = {
            "success": (t["success_bg"], t["success"]),
            "warn": (t["amber_bg"], t["amber"]),
            "error": (t["danger_bg"], t["danger"]),
            "info": (t["bg_elevated"], t["accent_bright"]),
        }
        bg_c, fg_c = palette.get(kind, palette["info"])
        try:
            tw = tk.Toplevel(self.root)
            tw.wm_overrideredirect(True)
            tw.attributes("-topmost", True)
            box = tk.Frame(tw, bg=bg_c, highlightbackground=fg_c, highlightthickness=1)
            box.pack()
            tk.Label(
                box, text=message, bg=bg_c, fg=t["text_primary"],
                font=("Khmer OS Siemreap", 9, "bold"), padx=16, pady=9
            ).pack()
            self.root.update_idletasks()
            rx = self.root.winfo_rootx() + self.root.winfo_width() - tw.winfo_reqwidth() - 28
            ry = self.root.winfo_rooty() + self.root.winfo_height() - tw.winfo_reqheight() - 48
            tw.wm_geometry(f"+{max(20, rx)}+{max(20, ry)}")
            self._toast_win = tw
            tw.after(duration_ms, lambda: self._dismiss_toast(tw))
        except Exception:
            pass

    def _dismiss_toast(self, tw):
        try:
            if tw and tw.winfo_exists():
                tw.destroy()
        except Exception:
            pass

    def _make_btn(self, parent, text, command, variant="secondary", height=36, radius=10, font_size=9, width=None, tip=None):
        btn = StudioButton(
            parent, text=text, command=command, variant=variant,
            height=height, radius=radius, font_size=font_size, width=width
        )
        self._all_buttons.append(btn)
        if tip:
            ToolTip(btn, tip, lambda: self.t)
        return btn

    def _ui(self):
        t = self.t

        # =========================================================
        # 1. TOP NEXUS STUDIO HEADER + THEME SWITCHER + STEPPER
        # =========================================================
        self.header = tk.Frame(self.root, bg=t["bg_shell"], height=82, highlightbackground=t["border_card"], highlightthickness=1)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)

        self.left_head = tk.Frame(self.header, bg=t["bg_shell"])
        self.left_head.pack(side="left", padx=16, pady=8)

        logo_file = BASE_DIR / "assets" / "studio_logo.png"
        if Image and ImageTk and logo_file.exists():
            try:
                limg = Image.open(logo_file).resize((48, 48), Image.Resampling.LANCZOS)
                self._logo_photo = ImageTk.PhotoImage(limg)
                self.logo_lbl = tk.Label(self.left_head, image=self._logo_photo, bg=t["bg_shell"], bd=0)
                self.logo_lbl.pack(side="left", padx=(0, 12))
            except Exception:
                self.logo_lbl = tk.Label(self.left_head, text="💎", font=("Segoe UI Emoji", 22), bg=t["bg_shell"])
                self.logo_lbl.pack(side="left", padx=(0, 10))
        else:
            self.logo_lbl = tk.Label(self.left_head, text="💎", font=("Segoe UI Emoji", 22), bg=t["bg_shell"])
            self.logo_lbl.pack(side="left", padx=(0, 10))

        self.title_stack = tk.Frame(self.left_head, bg=t["bg_shell"])
        self.title_stack.pack(side="left")
        self.top_line = tk.Frame(self.title_stack, bg=t["bg_shell"])
        self.top_line.pack(anchor="w")

        self.app_title_lbl = tk.Label(
            self.top_line, text="សម្រាយរឿង", font=("Khmer OS Siemreap", 18, "bold"),
            fg=t["accent_bright"], bg=t["bg_shell"]
        )
        self.app_title_lbl.pack(side="left")

        self.ver_badge = tk.Label(
            self.top_line, text=f"  {APP_VERSION}  ",
            font=("Consolas", 8, "bold"), fg=t["secondary"], bg=t["secondary_bg"], padx=6, pady=2
        )
        self.ver_badge.pack(side="left", padx=(10, 0), pady=(3, 0))

        self.sub_title_lbl = tk.Label(
            self.title_stack,
            text="⏱️ និយាយចំពេលតួអង្គ · ប្ដូរសំឡេងប្រុស/ស្រីស្វ័យប្រវត្តិ · ស្ងាត់ពេលតួអង្គមិននិយាយ",
            font=("Khmer OS Siemreap", 8), fg=t["text_secondary"], bg=t["bg_shell"]
        )
        self.sub_title_lbl.pack(anchor="w")

        # Center Guided Stepper
        self.stepper_wrap = tk.Frame(self.header, bg=t["bg_shell"])
        self.stepper_wrap.pack(side="left", expand=True, padx=8)
        self.step_pills = {}
        self.step_arrows = []
        steps_def = [
            (1, "① វីដេអូ"),
            (2, "② សំឡេង"),
            (3, "③ Preview"),
            (4, "④ Save MP4"),
        ]
        for idx_st, st_text in steps_def:
            lbl = tk.Label(
                self.stepper_wrap, text=st_text, font=("Khmer OS Siemreap", 8, "bold"),
                bg=t["bg_elevated"], fg=t["text_muted"], padx=9, pady=4
            )
            lbl.pack(side="left", padx=2)
            self.step_pills[idx_st] = lbl
            if idx_st < 4:
                arr = tk.Label(self.stepper_wrap, text="›", font=("Consolas", 11, "bold"),
                               bg=t["bg_shell"], fg=t["text_muted"])
                arr.pack(side="left", padx=1)
                self.step_arrows.append(arr)

        # Right Header: Live Color Style Switcher + Health + Custom Pill Buttons
        self.right_head = tk.Frame(self.header, bg=t["bg_shell"])
        self.right_head.pack(side="right", padx=14)



        self.btn_loadp = self._make_btn(
            self.right_head, "📂 Load", self.load_project, variant="pill", height=30, radius=15, font_size=8, width=78,
            tip="បើកគម្រោង (.json) ដែលបានរក្សាទុកពីមុន"
        )
        self.btn_loadp.pack(side="left", padx=2)

        self.btn_savep = self._make_btn(
            self.right_head, "💾 Save", self.save_project, variant="pill", height=30, radius=15, font_size=8, width=78,
            tip="រក្សាទុកគម្រោងទាំងមូល (Ctrl+Shift+S)"
        )
        self.btn_savep.pack(side="left", padx=2)

        self.btn_help = self._make_btn(
            self.right_head, "⌨️", self.show_shortcuts_modal, variant="pill", height=30, radius=15, font_size=8, width=38,
            tip="មើលគ្រាប់ចុចផ្លូវកាត់ (F1)"
        )
        self.btn_help.pack(side="left", padx=(2, 0))

        # =========================================================
        # 2. MAIN 3-COLUMN STUDIO WORKSPACE
        # =========================================================
        self.body = tk.Frame(self.root, bg=t["bg_app"])
        self.body.pack(fill="both", expand=True, padx=14, pady=10)

        # ---------------------------------------------------------
        # COLUMN 1: CONTROLS & SETTINGS
        # ---------------------------------------------------------
        self.left_col = tk.Frame(self.body, bg=t["bg_card"], width=392, highlightbackground=t["border_card"], highlightthickness=1)
        self.left_col.pack(side="left", fill="y", padx=(0, 12))
        self.left_col.pack_propagate(False)

        self._section_header(self.left_col, "🎞️ ១. វីដេអូដើម (Source Video)", badge="STEP 1")
        self.vid_card = tk.Frame(self.left_col, bg=t["bg_elevated"], highlightbackground=t["border_subtle"], highlightthickness=1)
        self.vid_card.pack(fill="x", padx=14, pady=(2, 6))

        self.file_badge = tk.Label(
            self.vid_card,
            text="📁 មិនទាន់បានជ្រើសរើសវីដេអូ\nគាំទ្រ MP4 · MKV · MOV · AVI · WEBM",
            bg=t["bg_elevated"], fg=t["text_secondary"],
            font=("Khmer OS Siemreap", 9), wraplength=340, pady=8, justify="center", cursor="hand2"
        )
        self.file_badge.pack(fill="x", padx=8, pady=(4, 2))
        self.file_badge.bind("<Button-1>", lambda _e: self.pick_video())

        self.file_chips_lbl = tk.Label(
            self.vid_card, text="ចុចប៊ូតុងខាងក្រោម ឬ Ctrl+O ដើម្បីជ្រើសរើសវីដេអូ",
            bg=t["bg_elevated"], fg=t["text_muted"], font=("Khmer OS Siemreap", 8)
        )
        self.file_chips_lbl.pack(fill="x", padx=8, pady=(0, 6))

        self.btn_pick = self._make_btn(
            self.left_col, "➕  ជ្រើសរើសវីដេអូ (Ctrl+O)", self.pick_video,
            variant="primary", height=38, radius=11, font_size=9,
            tip="ជ្រើសរើសឯកសារវីដេអូពីកុំព្យូទ័ររបស់អ្នក (Ctrl+O)"
        )
        self.btn_pick.pack(fill="x", padx=14, pady=(0, 8))

        self._divider(self.left_col)

        self._section_header(self.left_col, "🎭 ២. សំឡេង & ចង្វាក់តាមតួអង្គ", badge="STEP 2")

        self.lbl_voice = tk.Label(self.left_col, text="សំឡេងអ្នកអាន (Khmer AI Voice)", bg=t["bg_card"], fg=t["text_secondary"],
                                  font=("Khmer OS Siemreap", 9))
        self.lbl_voice.pack(anchor="w", padx=16, pady=(1, 1))
        self.voice = tk.StringVar(value=list(VOICE_MAP)[0])
        self.voice_combo = ttk.Combobox(self.left_col, textvariable=self.voice, values=list(VOICE_MAP),
                                        state="readonly", font=("Khmer OS Siemreap", 9))
        self.voice_combo.pack(fill="x", padx=14, pady=(0, 6))
        self.voice_combo.bind("<<ComboboxSelected>>", lambda _e: self._schedule_live_speed_rebuild())

        self.lbl_pace = tk.Label(self.left_col, text="ចង្វាក់លឿនយឺត & Pitch តួអង្គ", bg=t["bg_card"], fg=t["text_secondary"],
                                 font=("Khmer OS Siemreap", 9))
        self.lbl_pace.pack(anchor="w", padx=16, pady=(1, 1))
        self.pace_mode = tk.StringVar(value=list(PACE_MODE_MAP)[0])
        self.pace_combo = ttk.Combobox(self.left_col, textvariable=self.pace_mode, values=list(PACE_MODE_MAP),
                                       state="readonly", font=("Khmer OS Siemreap", 9))
        self.pace_combo.pack(fill="x", padx=14, pady=(0, 6))
        self.pace_combo.bind("<<ComboboxSelected>>", lambda _e: self._schedule_live_speed_rebuild())

        self.speed_header = tk.Frame(self.left_col, bg=t["bg_card"])
        self.speed_header.pack(fill="x", padx=16, pady=(1, 1))
        self.lbl_speed = tk.Label(self.speed_header, text="ល្បឿនវីដេអូមូលដ្ឋាន (Video Speed)", bg=t["bg_card"], fg=t["text_secondary"],
                                  font=("Khmer OS Siemreap", 9, "bold"))
        self.lbl_speed.pack(side="left")
        self.speed_badge = tk.Label(self.speed_header, text="1.0x", bg=t["secondary_bg"], fg=t["accent_bright"],
                                    font=("Consolas", 9, "bold"), padx=9, pady=1)
        self.speed_badge.pack(side="right")

        self.preset_row = tk.Frame(self.left_col, bg=t["bg_card"])
        self.preset_row.pack(fill="x", padx=14, pady=(3, 4))
        self.speed_btns = {}
        for sp in PRESET_SPEEDS:
            sbtn = self._make_btn(
                self.preset_row, f"{sp}x",
                lambda val=sp: self.set_speed_instant(val),
                variant="chip", height=28, radius=8, font_size=8, width=64,
                tip=f"កំណត់ល្បឿនវីដេអូ {sp}x ភ្លាមៗ"
            )
            sbtn.pack(side="left", expand=True, fill="x", padx=2)
            if sp == 1.0:
                sbtn.set_active(True)
            self.speed_btns[sp] = sbtn

        self.speed_scale = tk.Scale(
            self.left_col, from_=0.8, to=2.0, resolution=0.05, orient="horizontal",
            variable=self.speed_factor_var, showvalue=False,
            bg=t["bg_card"], fg=t["accent_bright"], troughcolor=t["bg_input"],
            highlightthickness=0, activebackground=t["accent"], sliderrelief="flat",
            command=self._on_speed_slider
        )
        self.speed_scale.pack(fill="x", padx=14, pady=(0, 1))

        self.speed_hint = tk.Label(
            self.left_col, text="🎬 ល្បឿនវីដេអូ 1.0x · សំឡេង AI រហ័សរហួនចំពេល",
            bg=t["bg_card"], fg=t["text_muted"], font=("Khmer OS Siemreap", 8)
        )
        self.speed_hint.pack(anchor="w", padx=16, pady=(0, 6))

        self.lbl_bg = tk.Label(self.left_col, text="សំឡេងដើមក្នុងវីដេអូ (Original Audio)", bg=t["bg_card"], fg=t["text_secondary"],
                               font=("Khmer OS Siemreap", 9))
        self.lbl_bg.pack(anchor="w", padx=16, pady=(1, 1))
        self.bg_audio = tk.StringVar(value=list(BG_AUDIO_MAP)[0])
        self.bg_combo = ttk.Combobox(self.left_col, textvariable=self.bg_audio, values=list(BG_AUDIO_MAP),
                                     state="readonly", font=("Khmer OS Siemreap", 9))
        self.bg_combo.pack(fill="x", padx=14, pady=(0, 6))
        self.bg_combo.bind("<<ComboboxSelected>>", lambda _e: self._schedule_live_speed_rebuild())

        self.clean_voice_var = tk.BooleanVar(value=True)
        self.chk_clean = tk.Checkbutton(
            self.left_col, text="✨ ជម្រះសំឡេងរំខាន & ធ្វើឱ្យសំឡេងច្បាស់ (Studio EQ)",
            variable=self.clean_voice_var, bg=t["bg_card"], fg=t["text_primary"],
            selectcolor=t["bg_input"], activebackground=t["bg_card"], activeforeground=t["accent_bright"],
            font=("Khmer OS Siemreap", 8), anchor="w", cursor="hand2",
            command=self._schedule_live_speed_rebuild
        )
        self.chk_clean.pack(anchor="w", padx=14, pady=(1, 6))

        self._divider(self.left_col)

        self._section_header(self.left_col, "🚀 ៣. បង្កើត និងរក្សាទុក", badge="STEP 3-4")
        self.btn_translate = self._make_btn(
            self.left_col, "✦  បកប្រែ និងបង្កើត Preview (Ctrl+Enter)", self.start,
            variant="primary", height=40, radius=11, font_size=9,
            tip="ចាប់ផ្ដើមស្ដាប់ បកប្រែជាភាសាខ្មែរ និងបង្កើតសំឡេង AI ភ្លាមៗ"
        )
        self.btn_translate.pack(fill="x", padx=14, pady=3)

        self.btn_save_mp4 = self._make_btn(
            self.left_col, "💾  Save វីដេអូ (MP4) (Ctrl+S)", self.save_video_file,
            variant="accent_secondary", height=38, radius=11, font_size=9,
            tip="រក្សាទុកវីដេអូ Preview ជាឯកសារ MP4 ផ្លូវការ"
        )
        self.btn_save_mp4.pack(fill="x", padx=14, pady=3)

        # ---------------------------------------------------------
        # COLUMN 2: IN-APP STUDIO MONITOR / PLAYER
        # ---------------------------------------------------------
        self.center_col = tk.Frame(self.body, bg=t["bg_card"], width=488, highlightbackground=t["border_card"], highlightthickness=1)
        self.center_col.pack(side="left", fill="both", padx=(0, 12))
        self.center_col.pack_propagate(False)

        self.top_mon = tk.Frame(self.center_col, bg=t["bg_card"])
        self.top_mon.pack(fill="x", padx=14, pady=(10, 4))
        self._section_header(self.top_mon, "🖥️ ចាក់វីដេអូផ្ទាល់ (In-App Studio Monitor)", pad_x=0, pad_y=0)

        self.mode_row = tk.Frame(self.center_col, bg=t["bg_card"])
        self.mode_row.pack(fill="x", padx=14, pady=(2, 6))

        self.src_mode_btn = self._make_btn(
            self.mode_row, "🎞️ វីដេអូដើម (Original)", self.switch_to_source_player,
            variant="chip", height=30, radius=9, font_size=8, width=180,
            tip="បង្ហាញ និងចាក់វីដេអូដើម"
        )
        self.src_mode_btn.pack(side="left", padx=(0, 6))
        self.src_mode_btn.set_active(True)

        self.prv_mode_btn = self._make_btn(
            self.mode_row, "🎧 Preview សំឡេងខ្មែរ", self.switch_to_preview_player,
            variant="chip", height=30, radius=9, font_size=8, width=180,
            tip="បង្ហាញ និងចាក់វីដេអូដែលបានបញ្ចូលសំឡេងខ្មែររួច"
        )
        self.prv_mode_btn.pack(side="left")

        self.monitor_box = tk.Frame(self.center_col, bg="#04070d", height=264, highlightbackground=t["border_card"], highlightthickness=1)
        self.monitor_box.pack(fill="x", padx=14, pady=(0, 6))
        self.monitor_box.pack_propagate(False)

        self.video_canvas = tk.Label(
            self.monitor_box,
            text="🎬\nចុចទីនេះដើម្បីជ្រើសរើសវីដេអូ\nឬចុច '✦ បកប្រែ និងបង្កើត Preview'",
            bg="#04070d", fg=t["text_muted"], font=("Khmer OS Siemreap", 10),
            justify="center", cursor="hand2"
        )
        self.video_canvas.pack(fill="both", expand=True)

        self.seek_scale = tk.Scale(
            self.center_col, from_=0.0, to=10.0, resolution=0.1, orient="horizontal",
            showvalue=False, bg=t["bg_card"], fg="#ffffff", troughcolor=t["bg_input"],
            highlightthickness=0, activebackground=t["accent"], sliderrelief="flat"
        )
        self.seek_scale.pack(fill="x", padx=14, pady=(2, 2))
        self.seek_scale.bind("<ButtonPress-1>", lambda e: self.player.on_seek_start(e))
        self.seek_scale.bind("<ButtonRelease-1>", lambda e: self.player.on_seek_release(e))

        self.ctrl_row = tk.Frame(self.center_col, bg=t["bg_card"])
        self.ctrl_row.pack(fill="x", padx=14, pady=(0, 6))

        self.btn_back5 = self._make_btn(
            self.ctrl_row, "⏪ 5s", lambda: self.player.jump_by(-5.0),
            variant="secondary", height=30, radius=8, font_size=8, width=64,
            tip="ថយក្រោយ 5 វិនាទី (←)"
        )
        self.btn_back5.pack(side="left", padx=(0, 4))

        self.play_btn = self._make_btn(
            self.ctrl_row, "▶ ចាក់", lambda: self.player.toggle_play(),
            variant="primary", height=30, radius=8, font_size=8, width=84,
            tip="ចាក់ ឬ ផ្អាកវីដេអូ (Spacebar)"
        )
        self.play_btn.pack(side="left", padx=(0, 4))

        self.btn_stop = self._make_btn(
            self.ctrl_row, "⏹ បញ្ឈប់", lambda: self.player.stop(),
            variant="danger", height=30, radius=8, font_size=8, width=82,
            tip="បញ្ឈប់ និងត្រឡប់ទៅដើមវីដេអូ (Esc)"
        )
        self.btn_stop.pack(side="left", padx=(0, 4))

        self.btn_fwd5 = self._make_btn(
            self.ctrl_row, "5s ⏩", lambda: self.player.jump_by(5.0),
            variant="secondary", height=30, radius=8, font_size=8, width=64,
            tip="ទៅមុខ 5 វិនាទី (→)"
        )
        self.btn_fwd5.pack(side="left")

        self.time_label = tk.Label(
            self.ctrl_row, text="00:00 / 00:00", bg=t["bg_elevated"], fg=t["accent_bright"],
            font=("Consolas", 9, "bold"), padx=8, pady=4
        )
        self.time_label.pack(side="right")

        self.vol_row = tk.Frame(self.center_col, bg=t["bg_elevated"], highlightbackground=t["border_subtle"], highlightthickness=1)
        self.vol_row.pack(fill="x", padx=14, pady=(0, 8))

        self.mute_btn = self._make_btn(
            self.vol_row, "🔊", self._toggle_player_mute,
            variant="pill", height=26, radius=7, font_size=9, width=36,
            tip="បិទ/បើកសំឡេង Monitor"
        )
        self.mute_btn.pack(side="left", padx=4, pady=2)

        self.lbl_vol_title = tk.Label(self.vol_row, text="កម្រិតសំឡេង Monitor", bg=t["bg_elevated"], fg=t["text_secondary"],
                                      font=("Khmer OS Siemreap", 8))
        self.lbl_vol_title.pack(side="left", padx=(2, 6))

        self.vol_scale = tk.Scale(
            self.vol_row, from_=0, to=150, resolution=5, orient="horizontal",
            variable=self.player_vol_var, showvalue=False,
            bg=t["bg_elevated"], fg=t["accent"], troughcolor=t["bg_input"],
            highlightthickness=0, activebackground=t["accent"], sliderrelief="flat",
            command=self._on_player_volume
        )
        self.vol_scale.pack(side="left", fill="x", expand=True, padx=4)

        self.vol_lbl = tk.Label(self.vol_row, text="100%", bg=t["bg_elevated"], fg=t["text_primary"],
                                font=("Consolas", 8, "bold"), width=5)
        self.vol_lbl.pack(side="right", padx=(0, 6))

        self.meta_card = tk.Frame(self.center_col, bg=t["bg_elevated"], highlightbackground=t["border_subtle"], highlightthickness=1)
        self.meta_card.pack(fill="x", padx=14, pady=(0, 8))
        self.meta_label = tk.Label(
            self.meta_card, text="📊 ព័ត៌មានវីដេអូ៖ មិនទាន់មានទិន្នន័យ",
            bg=t["bg_elevated"], fg=t["text_secondary"], font=("Khmer OS Siemreap", 9),
            padx=10, pady=7, anchor="w"
        )
        self.meta_label.pack(fill="x")

        self.preview_state_label = tk.Label(
            self.center_col,
            text="🎧 ស្ថានភាព Preview៖ មិនទាន់បានបង្កើត",
            bg=t["bg_elevated"], fg=t["text_primary"], font=("Khmer OS Siemreap", 9, "bold"),
            padx=12, pady=10, anchor="w", highlightbackground=t["border_subtle"], highlightthickness=1
        )
        self.preview_state_label.pack(fill="x", padx=14, pady=(0, 10))

        # ---------------------------------------------------------
        # COLUMN 3: SMART KHMER SCRIPT STUDIO
        # ---------------------------------------------------------
        self.right_col = tk.Frame(self.body, bg=t["bg_card"], highlightbackground=t["border_card"], highlightthickness=1)
        self.right_col.pack(side="left", fill="both", expand=True)

        self.top_right = tk.Frame(self.right_col, bg=t["bg_card"])
        self.top_right.pack(fill="x", padx=14, pady=(8, 2))
        self._section_header(self.top_right, "📝 អត្ថបទបកប្រែភាសាខ្មែរ (Script Studio)", pad_x=0, pad_y=0)

        self.tb = tk.Frame(self.top_right, bg=t["bg_card"])
        self.tb.pack(side="right")

        self.btn_fminus = self._make_btn(
            self.tb, "A-", lambda: self._change_font_size(-1),
            variant="pill", height=26, radius=7, font_size=8, width=36, tip="បង្រួមទំហំអក្សរ"
        )
        self.btn_fminus.pack(side="left", padx=2)

        self.btn_fplus = self._make_btn(
            self.tb, "A+", lambda: self._change_font_size(1),
            variant="pill", height=26, radius=7, font_size=8, width=36, tip="ពង្រីកទំហំអក្សរ"
        )
        self.btn_fplus.pack(side="left", padx=2)

        self.btn_clean = self._make_btn(
            self.tb, "✨ សម្អាត", self._clean_editor_text,
            variant="pill", height=26, radius=7, font_size=8, width=78, tip="រៀបចំបន្ទាត់ និងសម្អាតអត្ថបទ"
        )
        self.btn_clean.pack(side="left", padx=2)

        self.btn_copy = self._make_btn(
            self.tb, "📋 ចម្លង", self._copy_script_text,
            variant="pill", height=26, radius=7, font_size=8, width=74, tip="ចម្លងអត្ថបទទាំងអស់"
        )
        self.btn_copy.pack(side="left", padx=2)

        self.btn_clear = self._make_btn(
            self.tb, "🗑️ លុប", self._clear_script_text,
            variant="danger", height=26, radius=7, font_size=8, width=64, tip="សម្អាតអត្ថបទក្នុងប្រអប់"
        )
        self.btn_clear.pack(side="left", padx=(2, 0))

        self.status_box = tk.Frame(self.right_col, bg=t["bg_elevated"], highlightbackground=t["border_subtle"], highlightthickness=1)
        self.status_box.pack(fill="x", padx=14, pady=(4, 6))

        self.st_top = tk.Frame(self.status_box, bg=t["bg_elevated"])
        self.st_top.pack(fill="x", padx=10, pady=(6, 4))
        self.status = tk.Label(
            self.st_top, text="⏳ រង់ចាំជ្រើសរើសវីដេអូ… (ចុច Ctrl+O ឬប៊ូតុង 'ជ្រើសរើសវីដេអូ')",
            bg=t["bg_elevated"], fg=t["text_primary"], font=("Khmer OS Siemreap", 9), anchor="w"
        )
        self.status.pack(side="left", fill="x", expand=True)

        self.pct_label = tk.Label(
            self.st_top, text="", bg=t["bg_elevated"], fg=t["accent_bright"], font=("Consolas", 9, "bold")
        )
        self.pct_label.pack(side="right")

        self.progress = ttk.Progressbar(self.status_box, mode="indeterminate", style="Studio.Horizontal.TProgressbar")
        self.progress.pack(fill="x", padx=10, pady=(0, 7))

        self.editor_wrap = tk.Frame(self.right_col, bg=t["bg_input"], highlightbackground=t["border_subtle"], highlightthickness=1)
        self.editor_wrap.pack(fill="both", expand=True, padx=14, pady=(0, 6))

        self.scrollbar = tk.Scrollbar(self.editor_wrap, bg=t["bg_elevated"], troughcolor=t["bg_input"], relief="flat")
        self.scrollbar.pack(side="right", fill="y")

        self.text = tk.Text(
            self.editor_wrap, bg=t["bg_input"], fg=t["text_primary"], insertbackground=t["accent_bright"],
            selectbackground=t["accent_dark"], selectforeground="#ffffff",
            font=("Khmer OS Siemreap", self.font_size), relief="flat", wrap="word",
            padx=16, pady=14, spacing1=4, spacing2=6, spacing3=8,
            yscrollcommand=self.scrollbar.set, undo=True
        )
        self.text.pack(side="left", fill="both", expand=True)
        self.scrollbar.config(command=self.text.yview)
        self.text.bind("<KeyRelease>", lambda _e: self._update_script_stats())

        self.stats_bar = tk.Label(
            self.right_col,
            text="📄 0 បន្ទាត់ · 0 តួអក្សរ · ⏱️ ពេលអានប៉ាន់ស្មាន ~00:00",
            bg=t["bg_card"], fg=t["text_muted"], font=("Khmer OS Siemreap", 8), anchor="w"
        )
        self.stats_bar.pack(fill="x", padx=16, pady=(0, 6))

        self.bottom_bar = tk.Frame(self.right_col, bg=t["bg_card"])
        self.bottom_bar.pack(fill="x", padx=14, pady=(0, 12))

        self.btn_rebuild = self._make_btn(
            self.bottom_bar, "🔊  បង្កើតសំឡេងពីអត្ថបទនេះ", self.rebuild_from_editor_text,
            variant="primary", height=36, radius=10, font_size=9, width=215,
            tip="បង្កើតសំឡេង AI ឡើងវិញបន្ទាប់ពីអ្នកកែអត្ថបទខ្មែរ"
        )
        self.btn_rebuild.pack(side="left")

        self.btn_savetxt = self._make_btn(
            self.bottom_bar, "💾  រក្សាទុកអត្ថបទ (.txt)", self.save_text,
            variant="secondary", height=36, radius=10, font_size=9, width=175,
            tip="រក្សាទុកអត្ថបទបកប្រែជាឯកសារ .txt"
        )
        self.btn_savetxt.pack(side="left", padx=8)

        self.btn_openf = self._make_btn(
            self.bottom_bar, "📂  បើក Folder", self.open_output,
            variant="secondary", height=36, radius=10, font_size=9, width=130,
            tip="បើកទីតាំង Folder ដែលបានរក្សាទុកវីដេអូ"
        )
        self.btn_openf.pack(side="left")

    # =========================================================
    # DYNAMIC FULL-APP THEME & BUTTON PALETTE ENGINE
    # =========================================================
    def apply_theme(self, theme_key, silent=False):
        if theme_key not in THEMES:
            return
        self.theme_key = theme_key
        self.t = THEMES[theme_key]
        self.project["theme"] = theme_key
        t = self.t

        self.root.configure(bg=t["bg_app"])
        self.body.configure(bg=t["bg_app"])

        # Header
        self.header.configure(bg=t["bg_shell"], highlightbackground=t["border_card"])
        for w in [self.left_head, self.title_stack, self.top_line, self.stepper_wrap, self.right_head]:
            w.configure(bg=t["bg_shell"])
        if hasattr(self, "logo_lbl"):
            self.logo_lbl.configure(bg=t["bg_shell"])
        self.app_title_lbl.configure(bg=t["bg_shell"], fg=t["accent_bright"])
        self.ver_badge.configure(bg=t["secondary_bg"], fg=t["secondary"])
        self.sub_title_lbl.configure(bg=t["bg_shell"], fg=t["text_secondary"])
        for arr in self.step_arrows:
            arr.configure(bg=t["bg_shell"], fg=t["text_muted"])



        # Columns & Cards
        for col in [self.left_col, self.center_col, self.right_col]:
            col.configure(bg=t["bg_card"], highlightbackground=t["border_card"])

        for card in [self.vid_card, self.vol_row, self.meta_card, self.status_box, self.st_top]:
            card.configure(bg=t["bg_elevated"])
        for bordered in [self.vid_card, self.vol_row, self.meta_card, self.status_box, self.editor_wrap]:
            bordered.configure(highlightbackground=t["border_subtle"])

        self.monitor_box.configure(highlightbackground=t["border_card"])
        self.video_canvas.configure(fg=t["text_muted"])

        # Labels & Containers
        for frm in [self.speed_header, self.preset_row, self.top_mon, self.mode_row, self.ctrl_row, self.top_right, self.tb, self.bottom_bar]:
            frm.configure(bg=t["bg_card"])

        for lbl in [self.lbl_voice, self.lbl_pace, self.lbl_speed, self.lbl_bg]:
            lbl.configure(bg=t["bg_card"], fg=t["text_secondary"])

        self.speed_hint.configure(bg=t["bg_card"], fg=t["text_muted"])
        self.stats_bar.configure(bg=t["bg_card"], fg=t["text_muted"])
        self.chk_clean.configure(bg=t["bg_card"], fg=t["text_primary"], selectcolor=t["bg_input"], activebackground=t["bg_card"], activeforeground=t["accent_bright"])

        self.file_badge.configure(bg=t["bg_elevated"], fg=t["text_primary"] if self.video else t["text_secondary"])
        self.file_chips_lbl.configure(bg=t["bg_elevated"], fg=t["secondary"] if self.video else t["text_muted"])
        self.speed_badge.configure(bg=t["secondary_bg"], fg=t["accent_bright"])
        self.time_label.configure(bg=t["bg_elevated"], fg=t["accent_bright"])
        self.lbl_vol_title.configure(bg=t["bg_elevated"], fg=t["text_secondary"])
        self.vol_lbl.configure(bg=t["bg_elevated"], fg=t["text_primary"])
        self.meta_label.configure(bg=t["bg_elevated"], fg=t["text_secondary"])

        if self.preview_video:
            self.preview_state_label.configure(bg=t["success_bg"], fg=t["success"], highlightbackground=t["success"])
        else:
            self.preview_state_label.configure(bg=t["bg_elevated"], fg=t["text_primary"], highlightbackground=t["border_subtle"])

        self.status.configure(bg=t["bg_elevated"], fg=t["text_primary"])
        self.pct_label.configure(bg=t["bg_elevated"], fg=t["accent_bright"])

        # Scales & Editor
        self.speed_scale.configure(bg=t["bg_card"], fg=t["accent_bright"], troughcolor=t["bg_input"], activebackground=t["accent"])
        self.seek_scale.configure(bg=t["bg_card"], troughcolor=t["bg_input"], activebackground=t["accent"])
        self.vol_scale.configure(bg=t["bg_elevated"], fg=t["accent"], troughcolor=t["bg_input"], activebackground=t["accent"])

        self.editor_wrap.configure(bg=t["bg_input"])
        self.scrollbar.configure(bg=t["bg_elevated"], troughcolor=t["bg_input"])
        self.text.configure(bg=t["bg_input"], fg=t["text_primary"], insertbackground=t["accent_bright"], selectbackground=t["accent_dark"])

        # Section headers & dividers
        if hasattr(self, "_sec_headers"):
            for row, title_lbl, badge_lbl in self._sec_headers:
                p_bg = row.master.cget("bg")
                row.configure(bg=p_bg)
                title_lbl.configure(bg=p_bg, fg=t["accent_bright"])
                if badge_lbl:
                    badge_lbl.configure(bg=t["bg_elevated"], fg=t["text_muted"])
        if hasattr(self, "_dividers"):
            for dv in self._dividers:
                dv.configure(bg=t["border_subtle"])

        # Update every StudioButton palette
        for btn in self._all_buttons:
            p_bg = btn.master.cget("bg")
            v = btn.variant
            if v == "primary":
                btn.apply_palette({
                    "parent_bg": p_bg,
                    "fill": t["accent_dark"],
                    "hover": t["accent"],
                    "press": t["bg_input"],
                    "border": t["accent_bright"],
                    "border_hover": "#ffffff",
                    "fg": "#ffffff",
                })
            elif v == "accent_secondary":
                btn.apply_palette({
                    "parent_bg": p_bg,
                    "fill": t["secondary_bg"],
                    "hover": t["secondary_hover"],
                    "press": t["bg_input"],
                    "border": t["secondary"],
                    "border_hover": t["accent_bright"],
                    "fg": "#ffffff",
                })
            elif v == "danger":
                btn.apply_palette({
                    "parent_bg": p_bg,
                    "fill": t["danger_bg"],
                    "hover": t["danger"],
                    "press": t["bg_input"],
                    "border": t["danger"],
                    "border_hover": "#ffffff",
                    "fg": "#ffffff",
                })
            elif v == "chip":
                btn.apply_palette({
                    "parent_bg": p_bg,
                    "fill": t["bg_elevated"],
                    "hover": t["bg_hover"],
                    "press": t["bg_input"],
                    "border": t["border_subtle"],
                    "border_hover": t["accent"],
                    "active_fill": t["accent_dark"],
                    "active_border": t["accent_bright"],
                    "active_fg": "#ffffff",
                    "fg": t["text_secondary"],
                })
            elif v == "pill":
                btn.apply_palette({
                    "parent_bg": p_bg,
                    "fill": t["bg_elevated"],
                    "hover": t["bg_hover"],
                    "press": t["bg_input"],
                    "border": t["border_subtle"],
                    "border_hover": t["accent_bright"],
                    "fg": t["text_primary"],
                })
            else:
                btn.apply_palette({
                    "parent_bg": p_bg,
                    "fill": t["bg_elevated"],
                    "hover": t["bg_hover"],
                    "press": t["bg_input"],
                    "border": t["border_card"],
                    "border_hover": t["accent_bright"],
                    "fg": t["text_primary"],
                })

        self._update_ttk_styles()
        self._update_workflow_step(self._active_step)
        self._refresh_system_health()
        if not silent:
            self.show_toast(f"🎨 បានប្ដូរទៅ Style៖ {t['label']}", kind="info", duration_ms=1600)

    def _section_header(self, parent, title, badge=None, pad_x=14, pad_y=4):
        if not hasattr(self, "_sec_headers"):
            self._sec_headers = []
        row = tk.Frame(parent, bg=parent["bg"])
        row.pack(fill="x", padx=pad_x, pady=(8 if pad_y else 0, pad_y))
        tl = tk.Label(
            row, text=title, bg=parent["bg"], fg=self.t["accent_bright"],
            font=("Khmer OS Siemreap", 10, "bold")
        )
        tl.pack(side="left")
        bl = None
        if badge:
            bl = tk.Label(
                row, text=badge, bg=self.t["bg_elevated"], fg=self.t["text_muted"],
                font=("Consolas", 7, "bold"), padx=6, pady=2
            )
            bl.pack(side="right")
        self._sec_headers.append((row, tl, bl))

    def _divider(self, parent):
        if not hasattr(self, "_dividers"):
            self._dividers = []
        dv = tk.Frame(parent, bg=self.t["border_subtle"], height=1)
        dv.pack(fill="x", padx=14, pady=6)
        self._dividers.append(dv)

    def _update_workflow_step(self, active_step):
        self._active_step = active_step
        t = self.t
        for step_num, pill in self.step_pills.items():
            if step_num < active_step:
                pill.config(bg=t["success_bg"], fg=t["success"])
            elif step_num == active_step:
                pill.config(bg=t["accent_dark"], fg="#ffffff")
            else:
                pill.config(bg=t["bg_elevated"], fg=t["text_muted"])

    def _refresh_system_health(self):
        if not check_ffmpeg_available():
            self.set_status("⚠️ រកមិនឃើញ FFmpeg ទេ! សូមដំឡើង FFmpeg ជាមុនសិន ដើម្បីអាចដំណើរការវីដេអូបាន។")

    def _change_font_size(self, delta):
        self.font_size = max(9, min(22, self.font_size + delta))
        self.text.config(font=("Khmer OS Siemreap", self.font_size))
        self.show_toast(f"ទំហំអក្សរ៖ {self.font_size}pt", kind="info", duration_ms=1200)

    def _clean_editor_text(self):
        raw = self.text.get("1.0", "end-1c")
        if not raw.strip():
            return
        cleaned = clean_and_format_khmer_script(raw)
        self._set_text(cleaned)
        self.show_toast("✨ បានសម្អាត និងរៀបចំអត្ថបទរួចរាល់", kind="success")

    def _copy_script_text(self):
        raw = self.text.get("1.0", "end-1c").strip()
        if not raw:
            self.show_toast("មិនមានអត្ថបទសម្រាប់ចម្លងទេ", kind="warn")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(raw)
        self.show_toast("📋 បានចម្លងអត្ថបទទៅ Clipboard រួចរាល់!", kind="success")

    def _clear_script_text(self):
        if not self.text.get("1.0", "end-1c").strip():
            return
        if messagebox.askyesno("លុបអត្ថបទ", "តើអ្នកពិតជាចង់លុបអត្ថបទក្នុងប្រអប់នេះមែនទេ?"):
            self._set_text("")
            self.cached_khmer_text = ""
            self.cached_timed_entries = []
            self.show_toast("🗑️ បានសម្អាតអត្ថបទរួចរាល់", kind="info")

    def _update_script_stats(self):
        txt = self.text.get("1.0", "end-1c").strip()
        if not txt:
            self.stats_bar.config(text="📄 0 បន្ទាត់ · 0 តួអក្សរ · ⏱️ ពេលអានប៉ាន់ស្មាន ~00:00")
            return
        lines = [ln for ln in txt.split("\n") if ln.strip()]
        chars = len(txt.replace("\n", "").replace(" ", ""))
        est_sec = int(round(chars / 14.5))
        mm, ss = est_sec // 60, est_sec % 60
        self.stats_bar.config(
            text=f"📄 {len(lines)} បន្ទាត់ · 🔤 {chars} តួអក្សរ · ⏱️ ពេលអានប៉ាន់ស្មាន ~{mm:02d}:{ss:02d}"
        )

    def _on_player_volume(self, val):
        v = float(val)
        self.vol_lbl.config(text=f"{int(v)}%")
        if v <= 0:
            self.player_muted = True
            self.mute_btn.set_text("🔇")
        else:
            self.player_muted = False
            self.mute_btn.set_text("🔊")
        if hasattr(self, "player"):
            self.player.set_volume(v / 100.0, muted=self.player_muted)

    def _toggle_player_mute(self):
        self.player_muted = not self.player_muted
        if self.player_muted:
            self.mute_btn.set_text("🔇")
            self.player.set_volume(0.0, muted=True)
        else:
            v = max(20.0, float(self.player_vol_var.get()))
            self.player_vol_var.set(v)
            self.vol_lbl.config(text=f"{int(v)}%")
            self.mute_btn.set_text("🔊")
            self.player.set_volume(v / 100.0, muted=False)

    def show_shortcuts_modal(self):
        t = self.t
        win = tk.Toplevel(self.root)
        win.title("⌨️ គ្រាប់ចុចផ្លូវកាត់ & ការណែនាំ — សម្រាយរឿង Studio")
        win.geometry("510x410")
        win.resizable(False, False)
        win.configure(bg=t["bg_card"])
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win, text="⌨️ គ្រាប់ចុចផ្លូវកាត់រហ័ស (Keyboard Shortcuts)",
            bg=t["bg_card"], fg=t["accent_bright"], font=("Khmer OS Siemreap", 12, "bold")
        ).pack(anchor="w", padx=20, pady=(16, 10))

        shortcuts = [
            ("Ctrl + O", "ជ្រើសរើសវីដេអូដើម (Open Video)"),
            ("Ctrl + Enter", "ចាប់ផ្ដើមបកប្រែ និងបង្កើត Preview"),
            ("Ctrl + S", "រក្សាទុកវីដេអូ MP4 (Save Video)"),
            ("Ctrl + Shift + S", "រក្សាទុកគម្រោង (.json)"),
            ("Spacebar", "ចាក់ ឬ ផ្អាកវីដេអូក្នុង Monitor"),
            ("ព្រួញឆ្វេង / ស្ដាំ (← / →)", "ថយក្រោយ ឬ ទៅមុខ 5 វិនាទី"),
            ("Esc", "បញ្ឈប់ការចាក់វីដេអូ"),
            ("F1", "បើកផ្ទាំងជំនួយនេះ"),
        ]
        box = tk.Frame(win, bg=t["bg_elevated"], highlightbackground=t["border_subtle"], highlightthickness=1)
        box.pack(fill="both", expand=True, padx=20, pady=(0, 14))

        for k, desc in shortcuts:
            r = tk.Frame(box, bg=t["bg_elevated"])
            r.pack(fill="x", padx=12, pady=5)
            tk.Label(
                r, text=k, bg=t["bg_card"], fg=t["secondary"],
                font=("Consolas", 9, "bold"), padx=8, pady=2, width=22, anchor="w"
            ).pack(side="left")
            tk.Label(
                r, text=desc, bg=t["bg_elevated"], fg=t["text_primary"],
                font=("Khmer OS Siemreap", 9), anchor="w"
            ).pack(side="left", padx=(10, 0))

        btn_ok = StudioButton(win, text="យល់ព្រម (Close)", command=win.destroy, variant="primary", height=36, radius=10, width=160)
        btn_ok.apply_palette({
            "parent_bg": t["bg_card"],
            "fill": t["accent_dark"],
            "hover": t["accent"],
            "press": t["bg_input"],
            "border": t["accent_bright"],
            "border_hover": "#ffffff",
            "fg": "#ffffff",
        })
        btn_ok.pack(pady=(0, 14))

    def _highlight_preset_button(self, factor):
        for sp, btn in self.speed_btns.items():
            btn.set_active(abs(sp - factor) < 0.01)

    def set_speed_instant(self, factor):
        factor = round(float(factor), 2)
        self.speed_factor_var.set(factor)
        self._update_speed_ui(factor)
        self._schedule_live_speed_rebuild()

    def _on_speed_slider(self, value):
        factor = round(float(value), 2)
        self._update_speed_ui(factor)
        self._schedule_live_speed_rebuild()

    def _update_speed_ui(self, factor):
        self.speed_badge.config(text=f"{factor}x")
        self._highlight_preset_button(factor)
        self.project["speed"] = factor
        mode_key = PACE_MODE_MAP.get(self.pace_mode.get(), "character")
        if mode_key == "character":
            self.speed_hint.config(text=f"🎬 ល្បឿនវីដេអូ {factor}x · សំឡេង AI រហ័សរហួនចំពេល")
        else:
            self.speed_hint.config(text=f"🎬 ល្បឿនវីដេអូ {factor}x · សំឡេង AI ល្បឿនធម្មជាតិរហ័ស")

    def _schedule_live_speed_rebuild(self):
        if self._live_speed_timer:
            self.root.after_cancel(self._live_speed_timer)
        if self.busy or not self.video:
            return
        has_script = bool((self.cached_khmer_text or self.text.get("1.0", "end-1c")).strip())
        if not has_script:
            return
        self._live_speed_timer = self.root.after(450, self._trigger_live_speed_rebuild)

    def _trigger_live_speed_rebuild(self):
        self._live_speed_timer = None
        if self.busy or not self.video:
            return
        editor_txt = clean_and_format_khmer_script(self.text.get("1.0", "end-1c"))
        khmer = clean_and_format_khmer_script(self.cached_khmer_text or editor_txt)
        if not khmer:
            return
        self.player.stop()
        self.busy = True
        self._set_progress(indeterminate=True)
        factor = round(float(self.speed_factor_var.get()), 2)
        pace_key = PACE_MODE_MAP.get(self.pace_mode.get(), "character")
        threading.Thread(
            target=self._rebuild_preview_from_script,
            args=(khmer, factor, pace_key, self.voice.get(), self.bg_audio.get(), self.clean_voice_var.get(), self.cached_timed_entries if editor_txt == self.cached_khmer_text else None),
            daemon=True
        ).start()

    def rebuild_from_editor_text(self):
        if self.busy:
            return
        if not self.video:
            messagebox.showwarning("សម្រាយរឿង", "សូមជ្រើសរើសវីដេអូជាមុនសិន។")
            return
        edited = clean_and_format_khmer_script(self.text.get("1.0", "end-1c"))
        if not edited:
            messagebox.showinfo("អត្ថបទ", "មិនមានអត្ថបទសម្រាប់បង្កើតសំឡេងទេ។")
            return
        self.cached_khmer_text = edited
        self._set_text(edited)
        self.player.stop()
        self.busy = True
        self._set_progress(indeterminate=True)
        factor = round(float(self.speed_factor_var.get()), 2)
        pace_key = PACE_MODE_MAP.get(self.pace_mode.get(), "character")
        threading.Thread(
            target=self._rebuild_preview_from_script,
            args=(edited, factor, pace_key, self.voice.get(), self.bg_audio.get(), self.clean_voice_var.get()),
            daemon=True
        ).start()

    def _set_player_mode_ui(self, mode):
        self._active_player_mode = mode
        self.src_mode_btn.set_active(mode == "source")
        self.prv_mode_btn.set_active(mode == "preview")

    def switch_to_source_player(self):
        if not self.video or not Path(self.video).exists():
            messagebox.showinfo("វីដេអូដើម", "សូមជ្រើសរើសវីដេអូជាមុនសិន។")
            return
        self._set_player_mode_ui("source")
        self.player._prepare_cache_for_video(self.video, "source")

    def switch_to_preview_player(self):
        if not self.preview_video or not Path(self.preview_video).exists():
            messagebox.showinfo("Preview", "មិនទាន់មានវីដេអូ Preview ទេ។ សូមចុច '✦ បកប្រែ និងបង្កើត Preview' ជាមុនសិន។")
            return
        self._set_player_mode_ui("preview")
        self.player._prepare_cache_for_video(self.preview_video, "preview")

    def _load_video_path(self, chosen_path):
        p = Path(chosen_path)
        if not p.exists():
            return
        t = self.t
        self.video = str(p)
        self.preview_video = ""
        self.cached_khmer_text = ""
        self.cached_timed_entries = []
        self.project["video"] = str(p)
        self.file_badge.config(text=f"🎬 {p.name}", fg=t["text_primary"], font=("Khmer OS Siemreap", 9, "bold"))
        self.preview_state_label.config(
            text="🎧 ស្ថានភាព Preview៖ មិនទាន់បានបង្កើត",
            bg=t["bg_elevated"], fg=t["text_primary"], highlightbackground=t["border_subtle"]
        )

        info = get_video_info(p)
        parts = []
        if info["res"]:
            parts.append(info["res"])
        if info["fps"]:
            parts.append(info["fps"])
        if info["duration"]:
            parts.append(f"រយៈពេល {info['duration']}")
        if info["size_mb"]:
            parts.append(info["size_mb"])
        summary = " · ".join(parts) if parts else p.suffix
        self.file_chips_lbl.config(text=summary, fg=t["secondary"])
        self.meta_label.config(text=f"📊 ព័ត៌មានវីដេអូ៖ {summary}")

        self._set_player_mode_ui("source")
        self.player._prepare_cache_for_video(p, "source")
        self._update_workflow_step(2)
        self.set_status("✅ បានដាក់វីដេអូរួចរាល់! សូមកំណត់សំឡេង ឬចុច '✦ បកប្រែ និងបង្កើត Preview'។", pct=0)
        self.show_toast(f"🎬 បានផ្ទុកវីដេអូ៖ {p.name}", kind="success")

    def pick_video(self):
        chosen = filedialog.askopenfilename(
            filetypes=[("Video files", "*.mp4 *.mkv *.mov *.avi *.webm"), ("All files", "*.*")]
        )
        if chosen:
            self._load_video_path(chosen)

    def _set_progress(self, pct=None, indeterminate=False):
        def _apply():
            if indeterminate:
                self.progress.stop()
                self.progress.config(mode="indeterminate")
                self.progress.start(12)
                self.pct_label.config(text="")
            elif pct is not None:
                self.progress.stop()
                self.progress.config(mode="determinate", maximum=100, value=max(0, min(100, int(pct))))
                self.pct_label.config(text=f"{int(pct)}%" if pct > 0 else "")
            else:
                self.progress.stop()
                self.progress.config(mode="determinate", value=0)
                self.pct_label.config(text="")
        self.root.after(0, _apply)

    def set_status(self, message, pct=None):
        self.root.after(0, lambda: self.status.config(text=message))
        if pct is not None:
            self._set_progress(pct=pct, indeterminate=False)

    def start(self):
        if self.busy:
            return
        if not self.video:
            messagebox.showwarning("សម្រាយរឿង", "សូមជ្រើសរើសវីដេអូជាមុនសិន។")
            return
        if not check_ffmpeg_available():
            messagebox.showerror(
                "រកមិនឃើញ FFmpeg",
                "កម្មវិធីត្រូវការ FFmpeg ដើម្បីដកស្រង់សំឡេង និងផ្គុំវីដេអូ!\n\n"
                "សូមបើក PowerShell ហើយវាយ៖\nwinget install Gyan.FFmpeg\n"
                "រួចបិទកម្មវិធីនេះហើយបើកម្ដងទៀត។"
            )
            return
        if not self.license_client.license_key:
            messagebox.showerror("License", "មិនទាន់មាន License Key ទេ។ សូមបិទហើយបើកកម្មវិធីឡើងវិញដើម្បី Activate។")
            return
        self.player.stop()
        self._update_workflow_step(3)
        factor = round(float(self.speed_factor_var.get()), 2)
        pace_key = PACE_MODE_MAP.get(self.pace_mode.get(), "character")
        self.project["voice"] = self.voice.get()
        self.project["pace_mode"] = self.pace_mode.get()
        self.project["speed"] = factor
        self.project["bg_audio"] = self.bg_audio.get()
        self.busy = True
        self._set_progress(pct=5)
        threading.Thread(
            target=self.process,
            args=(self.license_client, self.voice.get(), factor, pace_key, self.bg_audio.get(), self.clean_voice_var.get()),
            daemon=True
        ).start()

    def _generate_with_retry(self, client, models_list, audio_bytes, system_prompt, part_idx, total_parts):
        last_err = None
        for model_name in models_list:
            for attempt in range(4):
                try:
                    self.set_status(
                        f"🤖 Gemini ({model_name}) កំពុងស្ដាប់ និងបកប្រែតាមតួអង្គ… ({part_idx}/{total_parts})",
                        pct=20 + int(30 * (part_idx - 1) / max(1, total_parts))
                    )
                    return client.generate_content(model_name, audio_bytes, system_prompt)
                except Exception as exc:
                    last_err = exc
                    if isinstance(exc, LicenseError):
                        if exc.code not in {"gemini_model_error", "gemini_temporarily_unavailable"}:
                            raise
                        if exc.status in {400, 404}:
                            break
                        if exc.status in {429, 503} and attempt < 3:
                            wait_sec = 3 * (attempt + 1)
                            self.set_status(f"⏳ Server Gemini មមាញឹក រង់ចាំ {wait_sec} វិនាទី ({attempt + 1}/4)…")
                            time.sleep(wait_sec)
                            continue
                        break
                    err_str = str(exc)
                    if any(code in err_str for code in ["API_KEY_INVALID", "PERMISSION_DENIED", "401", "403"]):
                        raise
                    if "404" in err_str or "NOT_FOUND" in err_str or "400" in err_str or "INVALID_ARGUMENT" in err_str:
                        break
                    if "503" in err_str or "UNAVAILABLE" in err_str or "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                        if attempt < 3:
                            wait_sec = 3 * (attempt + 1)
                            self.set_status(f"⏳ Server Gemini មមាញឹក រង់ចាំ {wait_sec} វិនាទី ({attempt + 1}/4)…")
                            time.sleep(wait_sec)
                            continue
                        break
                    raise
        raise last_err

    def _render_narration_and_preview(self, work, khmer, voice_label, speed_factor, pace_key, bg_audio_label, clean_voice, timed_entries=None):
        video_path = Path(self.video)
        bg_mode = BG_AUDIO_MAP.get(bg_audio_label, "mute")
        voice_id = VOICE_MAP[voice_label]
        orig_dur = get_media_duration(video_path)
        vid_speed = max(0.5, min(2.5, float(speed_factor)))
        scaled_vid_dur = (orig_dur / vid_speed) if orig_dur else None

        if timed_entries:
            segments = build_timed_character_segments(
                timed_entries, vid_speed, pace_key, selected_voice_id=voice_id, total_duration=scaled_vid_dur
            )
        else:
            segments = build_character_segments(khmer, vid_speed, pace_key, selected_voice_id=voice_id)
        if not segments:
            raise RuntimeError("មិនមានអត្ថបទខ្មែរសម្រាប់បង្កើតសំឡេងទេ។")

        tts_dir = work / "tts"
        tts_dir.mkdir(exist_ok=True)
        tts_files = asyncio.run(make_edge_audio_segments(segments, voice_id, tts_dir, self.set_status))

        raw_narration = work / "khmer_narration_raw.mp3"
        has_timestamps = any(s.get("start") is not None for s in segments)

        if has_timestamps and len(tts_files) == len(segments):
            self.set_status("💋 កំពុងតម្រឹមសំឡេង AI ឱ្យស៊ីមាត់តួអង្គចំវិនាទី…", pct=82)
            timeline_parts = []
            cursor_sec = 0.0
            for idx_s, (seg, clip_p) in enumerate(zip(segments, tts_files)):
                # Trim dead air at start/end of TTS clip so voice hits the exact millisecond lips move
                trimmed_p = tts_dir / f"trim_{idx_s:04d}.mp3"
                try:
                    run_cmd([
                        "ffmpeg", "-y", "-i", str(clip_p),
                        "-af", "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_duration=0.03:start_threshold=-42dB,areverse",
                        "-c:a", "libmp3lame", "-b:a", "128k", str(trimmed_p)
                    ])
                    if trimmed_p.exists() and trimmed_p.stat().st_size > 400:
                        clip_p = trimmed_p
                except Exception:
                    pass

                st_sec = seg.get("start")
                en_sec = seg.get("end")
                next_st = seg.get("next_start")
                if st_sec is None:
                    st_sec = cursor_sec
                target_start = max(cursor_sec, float(st_sec))
                gap = target_start - cursor_sec
                if gap > 0.04:
                    sil_p = tts_dir / f"sil_{idx_s:04d}.mp3"
                    run_cmd([
                        "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                        "-t", f"{gap:.3f}", "-c:a", "libmp3lame", "-b:a", "128k", str(sil_p)
                    ])
                    timeline_parts.append(sil_p)
                    cursor_sec += gap

                clip_dur = get_media_duration(clip_p) or 0.5
                # If clip slightly overflows the character's mouth-open window, micro-time-stretch cleanly to fit lip-sync
                max_end = None
                if en_sec is not None:
                    max_end = float(en_sec) + 0.18
                if next_st is not None:
                    max_end = min(max_end, float(next_st) - 0.03) if max_end is not None else (float(next_st) - 0.03)

                if max_end is not None and (cursor_sec + clip_dur) > max_end:
                    allowed_dur = max(0.30, max_end - cursor_sec)
                    stretch = clip_dur / allowed_dur
                    if 1.03 < stretch <= 1.48:
                        fitted_p = tts_dir / f"fit_{idx_s:04d}.mp3"
                        atempo_fit = build_atempo_filter(stretch)
                        if atempo_fit:
                            try:
                                run_cmd([
                                    "ffmpeg", "-y", "-i", str(clip_p),
                                    "-filter:a", atempo_fit,
                                    "-c:a", "libmp3lame", "-b:a", "128k", str(fitted_p)
                                ])
                                if fitted_p.exists() and fitted_p.stat().st_size > 400:
                                    clip_p = fitted_p
                                    clip_dur = get_media_duration(clip_p) or allowed_dur
                            except Exception:
                                pass

                timeline_parts.append(clip_p)
                cursor_sec += clip_dur

            if scaled_vid_dur and scaled_vid_dur > cursor_sec + 0.15:
                tail_gap = scaled_vid_dur - cursor_sec
                tail_p = tts_dir / "sil_tail.mp3"
                run_cmd([
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", f"{tail_gap:.3f}", "-c:a", "libmp3lame", "-b:a", "128k", str(tail_p)
                ])
                timeline_parts.append(tail_p)

            concat_file = work / "concat_timed.txt"
            concat_file.write_text(
                "".join("file '" + concat_quote(p) + "'\n" for p in timeline_parts),
                encoding="utf-8"
            )
            run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                     "-c:a", "libmp3lame", "-b:a", "128k", str(raw_narration)])
        else:
            concat_file = work / "concat.txt"
            concat_file.write_text(
                "".join("file '" + concat_quote(p) + "'\n" for p in tts_files),
                encoding="utf-8"
            )
            run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                     "-c:a", "libmp3lame", "-b:a", "128k", str(raw_narration)])

        narration = work / "khmer_narration.mp3"
        if clean_voice:
            self.set_status("✨ កំពុងជម្រះសំឡេងរំខាន និងកែគុណភាពសំឡេងតួអង្គ…", pct=88)
            voice_filter = build_clean_voice_filter(1.0, denoise_strength="medium")
            run_cmd([
                "ffmpeg", "-y", "-i", str(raw_narration),
                "-filter:a", voice_filter,
                "-c:a", "libmp3lame", "-b:a", "192k", str(narration)
            ])
        else:
            shutil.copy2(str(raw_narration), str(narration))

        has_orig_audio = has_audio_stream(video_path)
        preview_path = Path(self.preview_dir) / f"{video_path.stem}_preview_{pace_key}_{vid_speed}x.mp4"

        bg_vol = 0.0
        if bg_mode == "low":
            bg_vol = 0.12
        elif bg_mode == "soft":
            bg_vol = 0.25

        self.set_status("🎬 កំពុងផ្គុំវីដេអូ Preview និងសំឡេងរហ័សរហួន…", pct=93)
        has_vid_speed_change = abs(vid_speed - 1.0) > 1e-4

        cmd = ["ffmpeg", "-y", "-i", str(video_path), "-i", str(narration)]
        fc_parts = []
        v_map = "0:v:0"
        if has_vid_speed_change:
            fc_parts.append(f"[0:v]setpts=PTS/{vid_speed:.4f}[vout]")
            v_map = "[vout]"

        if bg_mode != "mute" and has_orig_audio and bg_vol > 0:
            if has_vid_speed_change:
                bg_atempo = build_atempo_filter(vid_speed)
                bg_chain = f"volume={bg_vol}" + (f",{bg_atempo}" if bg_atempo else "")
                fc_parts.append(f"[0:a]{bg_chain}[bg];[1:a]apad[fg];[bg][fg]amix=inputs=2:duration=first:dropout_transition=2[aout]")
            else:
                fc_parts.append(f"[0:a]volume={bg_vol}[bg];[1:a]apad[fg];[bg][fg]amix=inputs=2:duration=first:dropout_transition=2[aout]")
            cmd.extend(["-filter_complex", ";".join(fc_parts), "-map", v_map, "-map", "[aout]"])
        else:
            if has_vid_speed_change:
                fc_parts.append("[1:a]apad[aout]")
                cmd.extend(["-filter_complex", ";".join(fc_parts), "-map", v_map, "-map", "[aout]"])
            else:
                cmd.extend(["-map", v_map, "-map", "1:a:0", "-af", "apad"])

        if has_vid_speed_change:
            cmd.extend(["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-shortest", str(preview_path)])
        else:
            cmd.extend(["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(preview_path)])
        run_cmd(cmd)

        return str(preview_path)

    def _rebuild_preview_from_script(self, khmer, speed_factor, pace_key, voice_label, bg_audio_label, clean_voice, timed_entries=None):
        work = Path(tempfile.mkdtemp(prefix="samray_pace_"))
        try:
            pv = self._render_narration_and_preview(work, khmer, voice_label, speed_factor, pace_key, bg_audio_label, clean_voice, timed_entries=timed_entries)
            self.preview_video = pv
            self.root.after(0, lambda sf=speed_factor, path=pv: self._on_preview_ready(sf, path))
        except Exception as exc:
            self.set_status("❌ មិនអាចកែល្បឿន/Pitch តាមតួអង្គបានទេ", pct=0)
            self.root.after(0, lambda m=str(exc): messagebox.showerror("បញ្ហាកែល្បឿន", m))
        finally:
            self.busy = False
            self._set_progress(pct=0)
            shutil.rmtree(work, ignore_errors=True)

    def process(self, license_client, voice_label, speed_factor, pace_key, bg_audio_label, clean_voice):
        work = Path(tempfile.mkdtemp(prefix="samray_reung_"))
        try:
            client = license_client
            models_list = discover_models(client)

            video_path = Path(self.video)
            if not has_audio_stream(video_path):
                raise RuntimeError("វីដេអូនេះមិនមានសំឡេងដើម (Audio Track) សម្រាប់បកប្រែទេ។")

            audio = work / "source.mp3"
            self.set_status("⚡ កំពុងដកស្រង់សំឡេងល្បឿនលឿនពីវីដេអូ…", pct=12)
            run_cmd(["ffmpeg", "-y", "-threads", "0", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000",
                     "-b:a", "32k", str(audio)])

            from concurrent.futures import ThreadPoolExecutor, as_completed

            chunk_sec = 240.0
            chunks_dir = work / "audio_chunks"
            chunks_dir.mkdir()
            run_cmd([
                "ffmpeg", "-y", "-i", str(audio),
                "-f", "segment", "-segment_time", str(int(chunk_sec)),
                "-reset_timestamps", "1",
                "-c:a", "libmp3lame", "-b:a", "32k",
                str(chunks_dir / "part_%03d.mp3")
            ])
            parts = sorted(chunks_dir.glob("part_*.mp3"))
            if not parts:
                raise RuntimeError("មិនអាចដកស្រង់សំឡេងពីវីដេអូបានទេ។ សូមពិនិត្យថាវីដេអូមានសំឡេងឬអត់។")

            timed_map = {}
            system_prompt = (
                "អ្នកជាអ្នកបញ្ចូលសំឡេងភាពយន្ត និងបកប្រែសំឡេងនិយាយកម្រិត Lip-Sync (High-Precision Lip-Sync Dubbing Translator) ជាភាសាខ្មែរ។ "
                "ច្បាប់សំខាន់បំផុតសម្រាប់ការស៊ីមាត់ (Lip-Sync)៖ "
                "១) កំណត់ម៉ោង [MM:SS.ms - MM:SS.ms] (ឧទាហរណ៍ [00:03.2 - 00:05.8]) ឱ្យចំវិនាទីដែលតួអង្គហាមាត់និយាយ និងបិទមាត់ឈប់និយាយយ៉ាងជាក់លាក់បំផុត! "
                "២) បកប្រែតែពេលដែលតួអង្គកំពុងនិយាយពិតៗប៉ុណ្ណោះ! បើស្ងាត់ ឬមានតែភ្លេង ត្រូវរំលងចោលទាំងស្រុង កុំបន្ថែមពាក្យអ្វីទាំងអស់។ "
                "៣) បកប្រែជាភាសាខ្មែរនិយាយធម្មជាតិ ពិរោះ មានមនោសញ្ចេតនា និងប្រើប្រវែងពាក្យខ្លីល្មមសមាមាត្រនឹងរយៈពេលដែលតួអង្គនិយាយ ដើម្បីឱ្យសំឡេងខ្មែរចប់ចំពេលតួអង្គបិទមាត់។ "
                "៤) រៀបចំបន្ទាត់នីមួយៗក្នុងទម្រង់៖ [MM:SS.ms - MM:SS.ms] [M] អត្ថបទខ្មែរ (តួប្រុស) ឬ [MM:SS.ms - MM:SS.ms] [F] អត្ថបទខ្មែរ (តួស្រី)។ "
                "កុំដាក់ពាក្យ 'តួប្រុស' ឬ 'តួស្រី' ឬឈ្មោះតួអង្គនៅក្នុងអត្ថបទខ្មែរឡើយ។ ឆ្លើយតែបន្ទាត់ពេលវេលា និងអត្ថបទបកប្រែប៉ុណ្ណោះ។"
            )

            max_workers = min(4, len(parts))
            completed_count = 0
            lock = threading.Lock()

            def _translate_one(idx_and_part):
                part_idx, p_file = idx_and_part
                a_bytes = p_file.read_bytes()
                resp = self._generate_with_retry(client, models_list, a_bytes, system_prompt, part_idx, len(parts))
                offset_s = (part_idx - 1) * chunk_sec
                return part_idx, parse_timed_lines(resp.strip(), chunk_offset_sec=offset_s)

            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(_translate_one, (i, part)) for i, part in enumerate(parts, 1)]
                for fut in as_completed(futures):
                    p_idx, parsed_items = fut.result()
                    with lock:
                        completed_count += 1
                        if parsed_items:
                            timed_map[p_idx] = parsed_items
                        self.set_status(
                            f"⚡ បកប្រែបាន {completed_count}/{len(parts)} ផ្នែករួចរាល់…",
                            pct=20 + int(32 * completed_count / max(1, len(parts)))
                        )

            all_timed = []
            for k in sorted(timed_map.keys()):
                all_timed.extend(timed_map[k])

            khmer = clean_and_format_khmer_script("\n\n".join(x["text"] for x in all_timed if x.get("text")))
            if not khmer:
                raise RuntimeError("Gemini មិនបានផ្ដល់អត្ថបទបកប្រែទេ។ សូមពិនិត្យថាតើវីដេអូមានសំឡេងនិយាយឬអត់។")

            self.cached_timed_entries = all_timed
            self.cached_khmer_text = khmer
            self.root.after(0, lambda value=khmer: self._set_text(value))
            self.project["translation"] = khmer

            pv = self._render_narration_and_preview(work, khmer, voice_label, speed_factor, pace_key, bg_audio_label, clean_voice, timed_entries=all_timed)
            self.preview_video = pv
            self.root.after(0, lambda sf=speed_factor, path=pv: self._on_preview_ready(sf, path))
        except Exception as exc:
            message = str(exc)
            if "license_expired" in message or "license_revoked" in message:
                message = "License Key ផុតកំណត់ ឬត្រូវបានបិទ។ សូមទាក់ទងអ្នកលក់ដើម្បីបន្តប្រើប្រាស់។\n\n" + message
            elif "device_unassigned" in message:
                message = "អ្នកលក់បានកំណត់ License Key ឱ្យផ្ទេរទៅម៉ាស៊ីនថ្មី។ សូមបើកកម្មវិធីឡើងវិញ ហើយ Activate ឃីម្តងទៀត។\n\n" + message
            elif "monthly_quota_exceeded" in message:
                message = "បានប្រើអស់ Gemini quota ប្រចាំខែសម្រាប់ License Key នេះហើយ។\n\n" + message
            elif "gemini_upstream_error" in message:
                message = "មានបញ្ហាក្នុងការភ្ជាប់ទៅសេវា Gemini។ សូមសាកល្បងម្ដងទៀតពេលក្រោយ។\n\n" + message
            elif "503" in message or "UNAVAILABLE" in message:
                message = "Server របស់ Google Gemini កំពុងមមាញឹកខ្លាំងបណ្ដោះអាសន្ន។ សូមរង់ចាំ ១ នាទី រួចចុចសាកល្បងម្ដងទៀត។\n\n" + message
            elif "429" in message or "RESOURCE_EXHAUSTED" in message:
                message = "បានដល់កម្រិតប្រើប្រាស់ Gemini API បណ្ដោះអាសន្ន។ សូមរង់ចាំបន្តិចហើយសាកល្បងម្ដងទៀត។\n\n" + message
            self.set_status("❌ មានបញ្ហាក្នុងដំណើរការ", pct=0)
            self.root.after(0, lambda m=message: messagebox.showerror("មិនអាចបញ្ចប់បាន", m))
        finally:
            self.busy = False
            shutil.rmtree(work, ignore_errors=True)

    def _on_preview_ready(self, speed_factor, preview_path):
        t = self.t
        pace_label = "តាមតួអង្គ + Pitch" if PACE_MODE_MAP.get(self.pace_mode.get()) == "character" else "ថេរ"
        self.preview_state_label.config(
            text=f"✅ ស្ថានភាព Preview៖ រួចរាល់ ({pace_label} · {speed_factor}x)",
            bg=t["success_bg"], fg=t["success"], highlightbackground=t["success"]
        )
        self._set_player_mode_ui("preview")
        self.player._prepare_cache_for_video(preview_path, "preview")
        self._update_workflow_step(4)
        self.set_status(f"✅ Preview ({pace_label} {speed_factor}x) រួចរាល់! អាចចុច ▶ ចាក់មើលផ្ទាល់ ឬចុច Save វីដេអូ (MP4)។", pct=100)
        self.show_toast("🎉 Preview សំឡេងខ្មែររួចរាល់ហើយ!", kind="success")

    def save_video_file(self):
        if not self.preview_video or not Path(self.preview_video).exists():
            messagebox.showwarning("Save វីដេអូ", "មិនទាន់មានវីដេអូ Preview សម្រាប់ Save ទេ។ សូមបង្កើត Preview ជាមុនសិន។")
            return
        self.player.stop()
        video_path = Path(self.video) if self.video else None
        default_name = f"{video_path.stem}_សម្រាយខ្មែរ.mp4" if video_path else "សម្រាយខ្មែរ.mp4"
        initial_dir = str(video_path.parent) if video_path else str(ROOT)
        target = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            initialfile=default_name,
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4"), ("All files", "*.*")]
        )
        if target:
            shutil.copy2(str(self.preview_video), str(target))
            self.saved_output = str(target)
            self.project["output"] = str(target)
            self._update_workflow_step(5)
            self.set_status(f"✅ បាន Save វីដេអូរួចរាល់៖ {Path(target).name}")
            self.show_toast(f"💾 បាន Save វីដេអូ៖ {Path(target).name}", kind="success")

    def _set_text(self, value):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", value)
        self._update_script_stats()

    def save_text(self):
        content = self.text.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showinfo("សម្រាយរឿង", "មិនទាន់មានអត្ថបទទេ។")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt",
                                            filetypes=[("Text", "*.txt")],
                                            initialfile="អត្ថបទសម្រាយ.txt")
        if path:
            Path(path).write_text(content, encoding="utf-8")
            self.show_toast("💾 បានរក្សាទុកអត្ថបទ (.txt)", kind="success")

    def save_project(self):
        if not self.project.get("video") and not self.text.get("1.0", "end-1c").strip():
            messagebox.showinfo("Save Project", "មិនទាន់មានទិន្នន័យសម្រាប់រក្សាទុកទេ។")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("Samray project", "*.json")],
                                            initialfile="samray_project.json")
        if path:
            self.project["voice"] = self.voice.get()
            self.project["pace_mode"] = self.pace_mode.get()
            self.project["speed"] = round(float(self.speed_factor_var.get()), 2)
            self.project["bg_audio"] = self.bg_audio.get()
            self.project["translation"] = self.text.get("1.0", "end-1c")
            self.project["theme"] = self.theme_key
            Path(path).write_text(json.dumps(self.project, ensure_ascii=False, indent=2), encoding="utf-8")
            self.show_toast("💾 បានរក្សាទុកគម្រោង (.json)", kind="success")

    def load_project(self):
        path = filedialog.askopenfilename(filetypes=[("Samray project", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.apply_theme("pink", silent=True)
            if data.get("voice") in VOICE_MAP:
                self.voice.set(data["voice"])
            if data.get("pace_mode") in PACE_MODE_MAP:
                self.pace_mode.set(data["pace_mode"])
            if data.get("bg_audio") in BG_AUDIO_MAP:
                self.bg_audio.set(data["bg_audio"])
            if "speed" in data:
                sp = round(float(data["speed"]), 2)
                self.speed_factor_var.set(sp)
                self._update_speed_ui(sp)
            if data.get("translation"):
                self.cached_khmer_text = data["translation"]
                self._set_text(data["translation"])
            if data.get("video") and Path(data["video"]).exists():
                self._load_video_path(data["video"])
            self.show_toast("📂 បានបើកគម្រោងរួចរាល់!", kind="success")
        except Exception as exc:
            messagebox.showerror("Load Project", f"មិនអាចបើកគម្រោងបានទេ៖\n{exc}")

    def open_output(self):
        path = self.saved_output or self.project.get("output") or self.preview_video
        if path and Path(path).exists():
            os.startfile(str(Path(path).parent))
        else:
            messagebox.showinfo("លទ្ធផល", "មិនទាន់មានវីដេអូលទ្ធផលទេ។")


def authorize_license(root, license_client):
    if license_client.license_key:
        try:
            license_client.validate()
            return True
        except LicenseError as exc:
            if exc.code not in {"license_expired", "license_revoked", "license_not_found", "device_unassigned"}:
                raise
            license_client.clear_license_key()
            warning = (
                "អ្នកលក់បាន Reset ឃីនេះសម្រាប់ម៉ាស៊ីនថ្មី។ សូមបញ្ចូលឃីដដែលម្ដងទៀតដើម្បី Activate។"
                if exc.code == "device_unassigned"
                else "License Key ដែលបានរក្សាទុកផុតកំណត់ ឬមិនដំណើរការទៀត។ សូមបញ្ចូលឃីថ្មី។"
            )
            messagebox.showwarning(
                "License",
                warning,
                parent=root,
            )

    while True:
        license_key = simpledialog.askstring(
            "Activate License",
            "សូមបញ្ចូល License Key ដើម្បីបើកកម្មវិធី:",
            parent=root,
        )
        if license_key is None:
            return False
        if not license_key.strip():
            continue
        try:
            result = license_client.activate(license_key)
            messagebox.showinfo(
                "License Activated",
                f"បាន Activate រួចរាល់។ ផុតកំណត់៖ {result['expires_at']}",
                parent=root,
            )
            return True
        except LicenseError as exc:
            messagebox.showerror("Activate License", str(exc), parent=root)


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    try:
        license_client = LicenseClient()
        if not authorize_license(root, license_client):
            root.destroy()
            raise SystemExit(0)
    except LicenseError as exc:
        messagebox.showerror("License", str(exc), parent=root)
        root.destroy()
        raise SystemExit(1) from exc
    root.deiconify()
    App(root, license_client)
    root.mainloop()
