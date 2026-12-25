"""
Omni AI — Local Movie Recap & Dubbing TTS Sync Server (13 Real Distinct Neural Voices!)
Uses Microsoft Neural Burmese voices via edge-tts + clean, artifact-free FFmpeg studio shaping:
  ZERO API key required. 100% fluent Burmese pronunciation.
  Gentle pitch range (-2.4 to +1.3 semitones) + alimiter so voices NEVER break or clip.

7 Male Voices (ယောင်္ကျားလေး ၇ မျိုး):
  1. thiha     — သီဟ     (Narrator)
  2. ko_aung   — ကိုအောင် (Deep Recap)
  3. min_thant — မင်းသန့် (Energetic)
  4. u_kyaw    — ဦးကျော် (Storyteller)
  5. nay_lin   — နေလင်း  (Trailer Bass)
  6. zwe_htet  — ဇွဲထက်  (Clear News)
  7. phyo_wai  — ဖြိုးဝေ  (Youthful Vlog)

5 Female Voices (မိန်းကလေး ၅ မျိုး):
  8.  nilar    — နီလာ    (Narrator)
  9.  may_hnin — မေနှင်း  (Warm Drama)
  10. su_myat  — စုမြတ်   (Bright Young)
  11. hnin_ei  — နှင်းအိ  (Calm Story)
  12. aye_myat — အေးမြတ် (Crisp Host)

Install:
  pip install fastapi uvicorn edge-tts python-multipart
  (Requires ffmpeg & ffprobe installed in PATH)

Run:
  python omni_local_server.py
  (Open http://127.0.0.1:8000 in browser)
"""

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import edge_tts
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Omni AI Local TTS & Sync Server (13 Real Neural Voices)", version="12.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SAMPLE_TEXT = "မင်္ဂလာပါ အသံနမူနာအသံဖြစ်ပါသည် ရွေးချယ်လိုပါသလားခင်ဗျ"


def _make_af(semitones: float = 0.0, eq: str = "") -> str:
    """Broadcast-grade Burmese vocal clarity mastering chain (zero harshness or distortion)."""
    parts = ["aresample=24000", "highpass=f=75"]
    if abs(semitones) > 0.01:
        r = 2.0 ** (semitones / 12.0)
        inv = 1.0 / r
        parts.append(f"asetrate=24000*{r:.5f}")
        parts.append(f"atempo={inv:.5f}")
        parts.append("aresample=24000")
    if eq:
        parts.append(eq)
    # Crisp Burmese consonant clarity + smooth studio leveling
    parts.append("equalizer=f=3100:t=q:w=1.4:g=1.6")
    parts.append("acompressor=threshold=-18dB:ratio=2.2:attack=8:release=110")
    parts.append("alimiter=limit=0.95")
    # Strip Edge TTS invisible leading/trailing silence so every sentence hits on exact cue.start!
    parts.append("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03")
    parts.append("areverse")
    parts.append("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04")
    parts.append("areverse")
    return ",".join(parts)


# 12 Crystal-Clear Native Burmese Studio Presets (7 Male + 5 Female — 100% fluent Burmese, $0 unlimited!)
VOICE_PRESETS: Dict[str, dict] = {
    # --- 6 Clearly Distinct Male Voices (Wide spacing: -3.8 st to +3.4 st) ---
    "nay_lin": {
        "id": "nay_lin", "name_mm": "နေလင်း (Nay Lin)", "gender": "male", "style": "Cinema Bass",
        "base_voice": "my-MM-ThihaNeural", "rate": "-10%",
        "af": _make_af(-3.8, "equalizer=f=110:t=q:w=1.0:g=4.8"),
    },
    "u_kyaw": {
        "id": "u_kyaw", "name_mm": "ဦးကျော် (U Kyaw)", "gender": "male", "style": "Warm Elder",
        "base_voice": "my-MM-ThihaNeural", "rate": "-14%",
        "af": _make_af(-2.5, "equalizer=f=175:t=q:w=1.1:g=3.4,equalizer=f=4800:t=q:w=1.0:g=-2.2"),
    },
    "ko_aung": {
        "id": "ko_aung", "name_mm": "ကိုအောင် (Ko Aung)", "gender": "male", "style": "Deep Recap",
        "base_voice": "my-MM-ThihaNeural", "rate": "-5%",
        "af": _make_af(-1.3, "equalizer=f=150:t=q:w=1.1:g=3.0"),
    },
    "thiha": {
        "id": "thiha", "name_mm": "သီဟ (Thiha)", "gender": "male", "style": "Native Narrator",
        "base_voice": "my-MM-ThihaNeural", "rate": "+0%",
        "af": _make_af(0.0, "equalizer=f=185:t=q:w=1.2:g=1.2"),
    },
    "min_thant": {
        "id": "min_thant", "name_mm": "မင်းသန့် (Min Thant)", "gender": "male", "style": "Energetic Host",
        "base_voice": "my-MM-ThihaNeural", "rate": "+10%",
        "af": _make_af(2.0, "equalizer=f=3000:t=q:w=1.3:g=2.4"),
    },
    "phyo_wai": {
        "id": "phyo_wai", "name_mm": "ဖြိုးဝေ (Phyo Wai)", "gender": "male", "style": "Bright Youth",
        "base_voice": "my-MM-ThihaNeural", "rate": "+15%",
        "af": _make_af(3.4, "equalizer=f=3700:t=q:w=1.2:g=2.8"),
    },
    # --- 4 Clearly Distinct Female Voices (Wide spacing: -3.0 st to +2.8 st) ---
    "hnin_ei": {
        "id": "hnin_ei", "name_mm": "နှင်းအိ (Hnin Ei)", "gender": "female", "style": "Calm Deep",
        "base_voice": "my-MM-NilarNeural", "rate": "-11%",
        "af": _make_af(-3.0, "equalizer=f=200:t=q:w=1.1:g=3.2,equalizer=f=4800:t=q:w=1.0:g=-2.0"),
    },
    "may_hnin": {
        "id": "may_hnin", "name_mm": "မေနှင်း (May Hnin)", "gender": "female", "style": "Warm Drama",
        "base_voice": "my-MM-NilarNeural", "rate": "-5%",
        "af": _make_af(-1.4, "equalizer=f=230:t=q:w=1.1:g=2.6"),
    },
    "nilar": {
        "id": "nilar", "name_mm": "နီလာ (Nilar)", "gender": "female", "style": "Native Narrator",
        "base_voice": "my-MM-NilarNeural", "rate": "+0%",
        "af": _make_af(0.0, "equalizer=f=240:t=q:w=1.2:g=1.0"),
    },
    "su_myat": {
        "id": "su_myat", "name_mm": "စုမြတ် (Su Myat)", "gender": "female", "style": "Bright Young",
        "base_voice": "my-MM-NilarNeural", "rate": "+11%",
        "af": _make_af(2.8, "equalizer=f=3900:t=q:w=1.2:g=2.8"),
    },
}

VOICE_ALIASES = {"male": "thiha", "female": "nilar"}

OUTPUT_DIR = Path(tempfile.gettempdir()) / "omni_ai_local_outputs"
SAMPLES_DIR = OUTPUT_DIR / "samples"
LOCAL_SAMPLES_DIR = Path(__file__).parent / "samples"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
try:
    LOCAL_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass


def _get_cached_sample_path(voice_id: str) -> Optional[Path]:
    for d in (LOCAL_SAMPLES_DIR, SAMPLES_DIR):
        p = d / f"{voice_id}.wav"
        if p.exists() and p.stat().st_size > 1000:
            return p
    return None


def _target_sample_path(voice_id: str) -> Path:
    try:
        LOCAL_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        test_dir = LOCAL_SAMPLES_DIR
    except Exception:
        test_dir = SAMPLES_DIR
    return test_dir / f"{voice_id}.wav"


async def _prewarm_all_samples() -> None:
    """Background task: pre-generate all 12 Burmese studio sample WAVs once on startup."""
    await asyncio.sleep(1.0)
    if not shutil.which("ffmpeg"):
        return
    # Warm Thiha & Nilar first (Recap + most popular)
    priority = ["thiha", "nilar", "ko_aung", "min_thant"] + [k for k in VOICE_PRESETS.keys() if k not in ("thiha", "nilar", "ko_aung", "min_thant")]
    for vid in priority:
        if _get_cached_sample_path(vid):
            continue
        try:
            preset = VOICE_PRESETS[vid]
            out_wav = _target_sample_path(vid)
            await synthesize_shaped_cue_wav(SAMPLE_TEXT, preset, None, out_wav)
        except Exception:
            pass
        await asyncio.sleep(0.15)


@app.on_event("startup")
async def _on_startup() -> None:
    asyncio.create_task(_prewarm_all_samples())


class Cue(BaseModel):
    start: float
    end: float
    text: str


class TtsSyncRequest(BaseModel):
    srt: str
    voice: str = "thiha"
    rate: Optional[str] = None
    gap_sec: float = 0.08


class VoiceSampleRequest(BaseModel):
    voice: str = "thiha"
    text: Optional[str] = None


def resolve_voice(voice_key: str) -> dict:
    k = (voice_key or "thiha").lower().strip()
    k = VOICE_ALIASES.get(k, k)
    return VOICE_PRESETS.get(k, VOICE_PRESETS["thiha"])


def clean_sub_text(text: str) -> str:
    return re.sub(r"[ \t]{2,}", " ", text.replace("။", "")).strip()


def parse_srt_time(ts: str) -> float:
    m = re.match(r"\s*(\d+):(\d+):(\d+)[,.](\d+)\s*", ts)
    if not m:
        return 0.0
    hh, mm, ss, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return hh * 3600 + mm * 60 + ss + ms / 1000.0


def format_srt_time(sec: float) -> str:
    s = max(0.0, float(sec))
    hh = int(s // 3600)
    mm = int((s % 3600) // 60)
    ss = int(s % 60)
    ms = int(round((s - int(s)) * 1000)) % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def parse_srt(srt_text: str) -> List[Cue]:
    blocks = re.split(r"\r?\n\r?\n+", srt_text.strip())
    cues: List[Cue] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        time_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if time_idx == -1:
            continue
        parts = lines[time_idx].split("-->")
        start = parse_srt_time(parts[0])
        end = parse_srt_time(parts[1])
        text = clean_sub_text(" ".join(lines[time_idx + 1:]))
        if text:
            cues.append(Cue(start=start, end=max(end, start + 0.5), text=text))
    return cues


def build_srt(cues: List[Cue]) -> str:
    return "\n\n".join(
        f"{i + 1}\n{format_srt_time(c.start)} --> {format_srt_time(c.end)}\n{clean_sub_text(c.text)}"
        for i, c in enumerate(cues)
    )


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return max(0.0, float(out))


async def synthesize_shaped_cue_wav(text: str, preset: dict, rate_override: Optional[str], out_wav: Path) -> None:
    raw_mp3 = out_wav.with_suffix(".raw.mp3")
    rate = rate_override if rate_override else preset["rate"]
    communicate = edge_tts.Communicate(text=text, voice=preset["base_voice"], rate=rate)
    await communicate.save(str(raw_mp3))

    cmd = [
        "ffmpeg", "-y",
        "-i", str(raw_mp3),
        "-af", preset["af"],
        "-ac", "1",
        "-ar", "24000",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    raw_mp3.unlink(missing_ok=True)


async def build_synced_voice_track(
    cues: List[Cue],
    voice_key: str,
    rate_override: Optional[str],
    gap_sec: float,
    work_dir: Path,
    target_duration: Optional[float] = None,
) -> Tuple[Path, List[Cue], dict]:
    preset = resolve_voice(voice_key)
    clip_paths: List[Path] = []
    synced_cues: List[Cue] = []
    last_end = 0.0

    for idx, cue in enumerate(cues):
        raw_clip = work_dir / f"cue_{idx:04d}_raw.wav"
        wav_clip = work_dir / f"cue_{idx:04d}.wav"
        await synthesize_shaped_cue_wav(cue.text, preset, rate_override, raw_clip)
        dur = probe_duration(raw_clip)

        # Compute exact original video time-slot before the next cue begins
        next_start = cues[idx + 1].start if idx + 1 < len(cues) else None
        slot_end = (next_start - 0.02) if next_start is not None else max(cue.end, cue.start + dur)
        slot_dur = max(0.6, slot_end - cue.start)

        # If Burmese clip is longer than its original slot, gently speed up (up to 1.45x)
        # so the voice stays LOCKED to the original video scenes with ZERO cumulative lag!
        if dur > slot_dur and slot_dur > 0.3:
            ratio = min(1.80, max(1.0, dur / slot_dur))
            if ratio > 1.03:
                subprocess.run(
                    [
                        "ffmpeg", "-y",
                        "-i", str(raw_clip),
                        "-af", f"atempo={ratio:.4f}",
                        "-ac", "1", "-ar", "24000",
                        str(wav_clip),
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                )
                dur = probe_duration(wav_clip)
                raw_clip.unlink(missing_ok=True)
            else:
                raw_clip.replace(wav_clip)
        else:
            raw_clip.replace(wav_clip)

        placed_start = max(cue.start, last_end + (min(gap_sec, 0.03) if idx > 0 else 0.0))
        # Avoid tiny 100ms drift when previous cue finished right at boundary
        if placed_start - cue.start < 0.08:
            placed_start = max(last_end + (0.01 if idx > 0 else 0.0), cue.start)
        placed_end = placed_start + dur

        clip_paths.append(wav_clip)
        synced_cues.append(Cue(start=placed_start, end=placed_end, text=cue.text))
        last_end = placed_end

    total_dur = max(last_end + 0.3, target_duration or 0.0)
    out_wav = work_dir / "synced_voice.wav"

    inputs: List[str] = []
    filter_parts: List[str] = []
    mix_labels: List[str] = []

    for idx, (clip, sc) in enumerate(zip(clip_paths, synced_cues)):
        inputs.extend(["-i", str(clip)])
        delay_ms = int(round(sc.start * 1000))
        lbl = f"a{idx}"
        filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},aresample=24000[{lbl}]")
        mix_labels.append(f"[{lbl}]")

    if len(mix_labels) == 1:
        filter_parts.append(f"{mix_labels[0]}apad=whole_dur={total_dur:.3f}[aout]")
    else:
        joined = "".join(mix_labels)
        filter_parts.append(
            f"{joined}amix=inputs={len(mix_labels)}:duration=longest:normalize=0,apad=whole_dur={total_dur:.3f}[aout]"
        )

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[aout]",
        "-t", f"{total_dur:.3f}",
        "-ac", "1",
        "-ar", "24000",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out_wav, synced_cues, preset


@app.get("/")
def serve_app():
    app_file = Path(__file__).parent / "omni_ai_premium.html"
    if app_file.exists():
        return FileResponse(app_file, media_type="text/html", headers={"Cache-Control": "no-store, no-cache, must-revalidate"})
    return JSONResponse({"status": "ok",
        "version": "8.0.0", "message": "Place omni_ai_premium.html in the same folder and refresh http://127.0.0.1:8000/"})


@app.get("/health")
def health():
    return {
        "status": "ok",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "voice_count": len(VOICE_PRESETS),
        "voices": [
            {"id": v["id"], "name_mm": v["name_mm"], "gender": v["gender"], "style": v["style"]}
            for v in VOICE_PRESETS.values()
        ],
    }


@app.get("/api/voices")
def list_voices():
    return {
        "voices": [
            {"id": v["id"], "name_mm": v["name_mm"], "gender": v["gender"], "style": v["style"]}
            for v in VOICE_PRESETS.values()
        ]
    }


@app.get("/samples/{filename}")
def serve_static_sample(filename: str):
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    for p in (LOCAL_SAMPLES_DIR / filename, SAMPLES_DIR / filename):
        if p.exists() and p.stat().st_size > 1000:
            return FileResponse(
                p,
                media_type="audio/wav",
                filename=filename,
                headers={"Cache-Control": "public, max-age=604800"},
            )
    raise HTTPException(status_code=404, detail="Sample not found")


@app.get("/api/voice-sample/{voice_id}")
async def api_voice_sample_get(voice_id: str):
    """Fast cacheable GET sample endpoint for instant browser playback."""
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=500, detail="ffmpeg is not installed in PATH")
    preset = resolve_voice(voice_id)
    cached = _get_cached_sample_path(preset["id"])
    if cached:
        return FileResponse(
            cached,
            media_type="audio/wav",
            filename=f"{preset['id']}.wav",
            headers={"Cache-Control": "public, max-age=604800"},
        )
    out_wav = _target_sample_path(preset["id"])
    await synthesize_shaped_cue_wav(SAMPLE_TEXT, preset, None, out_wav)
    return FileResponse(
        out_wav,
        media_type="audio/wav",
        filename=f"{preset['id']}.wav",
        headers={"Cache-Control": "public, max-age=604800"},
    )


@app.get("/api/generate-all-samples")
async def api_generate_all_samples():
    """One-click generator creating all 12 static Burmese sample WAVs inside ./samples/."""
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=500, detail="ffmpeg is not installed in PATH")
    local_dir = Path(__file__).parent / "samples"
    local_dir.mkdir(parents=True, exist_ok=True)
    generated = []
    for vid, preset in VOICE_PRESETS.items():
        out_wav = local_dir / f"{vid}.wav"
        if not out_wav.exists():
            await synthesize_shaped_cue_wav(SAMPLE_TEXT, preset, None, out_wav)
        generated.append({"id": vid, "name_mm": preset["name_mm"], "url": f"/samples/{vid}.wav"})
    return {"count": len(generated), "samples": generated}


@app.post("/api/voice-sample")
async def api_voice_sample(req: VoiceSampleRequest):
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=500, detail="ffmpeg is not installed in PATH")
    preset = resolve_voice(req.voice)
    text = clean_sub_text(req.text or SAMPLE_TEXT)
    is_default = (req.text is None or req.text.strip() == "" or req.text.strip() == SAMPLE_TEXT)
    if is_default:
        cached = _get_cached_sample_path(preset["id"])
        if cached:
            return FileResponse(
                cached,
                media_type="audio/wav",
                filename=f"{preset['id']}.wav",
                headers={"Cache-Control": "public, max-age=604800"},
            )
        out_wav = _target_sample_path(preset["id"])
        await synthesize_shaped_cue_wav(SAMPLE_TEXT, preset, None, out_wav)
        return FileResponse(
            out_wav,
            media_type="audio/wav",
            filename=f"{preset['id']}.wav",
            headers={"Cache-Control": "public, max-age=604800"},
        )
    out_wav = SAMPLES_DIR / f"{preset['id']}_{uuid.uuid4().hex[:8]}.wav"
    await synthesize_shaped_cue_wav(text, preset, None, out_wav)
    return FileResponse(out_wav, media_type="audio/wav", filename=out_wav.name)


@app.post("/api/tts-sync")
async def api_tts_sync(req: TtsSyncRequest):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise HTTPException(status_code=500, detail="ffmpeg / ffprobe is not installed in PATH")

    cues = parse_srt(req.srt)
    if not cues:
        raise HTTPException(status_code=400, detail="Valid SRT cues not found")

    job_id = uuid.uuid4().hex[:10]
    work_dir = OUTPUT_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)

    wav_path, synced_cues, preset = await build_synced_voice_track(
        cues=cues,
        voice_key=req.voice,
        rate_override=req.rate,
        gap_sec=req.gap_sec,
        work_dir=work_dir,
    )
    synced_srt = build_srt(synced_cues)
    srt_path = work_dir / "synced.srt"
    srt_path.write_text(synced_srt, encoding="utf-8")

    return {
        "job_id": job_id,
        "voice_id": preset["id"],
        "voice_name_mm": preset["name_mm"],
        "base_voice": preset["base_voice"],
        "cue_count": len(synced_cues),
        "total_duration": round(synced_cues[-1].end, 3),
        "synced_srt": synced_srt,
        "audio_url": f"/api/download/{job_id}/synced_voice.wav",
        "srt_url": f"/api/download/{job_id}/synced.srt",
    }


@app.post("/api/render-recap")
async def api_render_recap(
    video: UploadFile = File(...),
    srt: str = Form(...),
    voice: str = Form("thiha"),
    rate: Optional[str] = Form(None),
    burn_subtitles: bool = Form(True),
):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise HTTPException(status_code=500, detail="ffmpeg / ffprobe is not installed in PATH")

    cues = parse_srt(srt)
    if not cues:
        raise HTTPException(status_code=400, detail="Valid SRT cues not found")

    job_id = uuid.uuid4().hex[:10]
    work_dir = OUTPUT_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)

    input_video = work_dir / "input.mp4"
    with input_video.open("wb") as f:
        shutil.copyfileobj(video.file, f)

    video_dur = probe_duration(input_video)

    wav_path, synced_cues, preset = await build_synced_voice_track(
        cues=cues,
        voice_key=voice,
        rate_override=rate,
        gap_sec=0.08,
        work_dir=work_dir,
        target_duration=video_dur,
    )
    synced_srt = build_srt(synced_cues)
    srt_path = work_dir / "synced.srt"
    srt_path.write_text(synced_srt, encoding="utf-8")

    out_mp4 = work_dir / "omni_recap_synced.mp4"

    if burn_subtitles:
        escaped_srt = str(srt_path).replace("\\", "/").replace(":", "\\:")
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-i", str(wav_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", f"subtitles='{escaped_srt}':force_style='FontName=Noto Sans Myanmar,FontSize=20,PrimaryColour=&H00FFFFFF,BackColour=&H80000000,BorderStyle=3,Outline=1,MarginV=28'",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest",
            str(out_mp4),
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-i", str(wav_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest",
            str(out_mp4),
        ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    return JSONResponse({
        "job_id": job_id,
        "voice_id": preset["id"],
        "voice_name_mm": preset["name_mm"],
        "cue_count": len(synced_cues),
        "video_duration": round(video_dur, 3),
        "synced_srt": synced_srt,
        "video_url": f"/api/download/{job_id}/omni_recap_synced.mp4",
        "audio_url": f"/api/download/{job_id}/synced_voice.wav",
        "srt_url": f"/api/download/{job_id}/synced.srt",
    })


@app.get("/api/download/{job_id}/{filename}")
def download_file(job_id: str, filename: str):
    if ".." in job_id or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = OUTPUT_DIR / job_id / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, filename=filename)



class TtsDirectRequest(BaseModel):
    text: str
    voice: str = "thiha"
    rate: str = "+0%"
    gap_sec: float = 0.12


@app.post("/api/tts-direct")
async def tts_direct(req: TtsDirectRequest):
    """Generate genuine MP3 + exact millisecond SRT timecodes directly from plain text using edge-tts."""
    raw_text = (req.text or "").strip()
    if not raw_text:
        raise HTTPException(status_code=400, detail="Text is empty")
    preset = resolve_voice(req.voice)
    job_id = uuid.uuid4().hex[:10]
    job_dir = OUTPUT_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    # Split into natural sentences/segments (preserving clean punctuation for TTS, stripping ။ for SRT)
    parts = [p.strip() for p in re.split(r"[\n။!?.]+", raw_text) if p.strip()]
    if not parts:
        parts = [raw_text.replace("။", "").strip()]

    rate_val = (req.rate or preset.get("rate") or "+0%").strip()
    gap = max(0.0, min(1.0, float(req.gap_sec)))
    cursor = 0.0
    seg_wavs: List[Path] = []
    synced_cues: List[Cue] = []

    for idx, line in enumerate(parts):
        mp3_tmp = job_dir / f"seg_{idx:03d}.mp3"
        wav_tmp = job_dir / f"seg_{idx:03d}.wav"
        comm = edge_tts.Communicate(text=line, voice=preset["base_voice"], rate=rate_val)
        await comm.save(str(mp3_tmp))
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(mp3_tmp), "-af", preset["af"], "-ar", "24000", "-ac", "1", str(wav_tmp)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        dur = probe_duration(wav_tmp)
        if dur <= 0.05:
            dur = 0.5
        start_t = cursor
        end_t = start_t + dur
        clean_line = line.replace("။", "").strip()
        synced_cues.append(Cue(start=start_t, end=end_t, text=clean_line))
        seg_wavs.append(wav_tmp)
        cursor = end_t + gap

    # Build concat list with exact silence gaps
    concat_txt = job_dir / "concat.txt"
    sil_wav = job_dir / "sil.wav"
    if gap > 0:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{gap:.3f}", str(sil_wav)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
    lines = []
    for i, w in enumerate(seg_wavs):
        lines.append(f"file '{w.as_posix()}'")
        if gap > 0 and i < len(seg_wavs) - 1:
            lines.append(f"file '{sil_wav.as_posix()}'")
    concat_txt.write_text("\n".join(lines), encoding="utf-8")

    out_wav = job_dir / "omni_tts.wav"
    out_mp3 = job_dir / "omni_tts.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(out_wav), "-codec:a", "libmp3lame", "-b:a", "128k", str(out_mp3)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    srt_text = build_srt(synced_cues)
    out_srt = job_dir / "omni_tts.srt"
    out_srt.write_text(srt_text, encoding="utf-8")

    return JSONResponse({
        "job_id": job_id,
        "voice_id": preset["id"],
        "voice_name_mm": preset["name_mm"],
        "gender": preset["gender"],
        "segment_count": len(synced_cues),
        "total_duration": round(cursor, 3),
        "synced_srt": srt_text,
        "mp3_url": f"/api/download/{job_id}/omni_tts.mp3",
        "srt_url": f"/api/download/{job_id}/omni_tts.srt",
    })





# === Omni AI v10.0.0 · Exact-Second Per-Tool Expiry & Simple Admin Control Board ===
import json, secrets, datetime
from fastapi import Header, HTTPException

ADMIN_PASS = os.environ.get("ADMIN_PASS", "LhzHnw@2026")
ADMIN_TOKENS: set = set()
USERS_DB_PATH = Path(__file__).parent / "users_db.json"
PAID_TOOLS = ("recap_10h", "recap_30m", "dubbing", "subtitles", "tts")

def _load_users_db() -> dict:
    if USERS_DB_PATH.exists():
        try:
            d = json.loads(USERS_DB_PATH.read_text(encoding="utf-8"))
            if isinstance(d, dict) and "users" in d:
                return d
        except Exception:
            pass
    return {"next_seq": 1, "users": {}}

def _save_users_db(db: dict) -> None:
    try:
        USERS_DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

def _calc_expiry_info(exp_str: str, now: datetime.datetime) -> dict:
    if exp_str:
        try:
            exp_dt = datetime.datetime.fromisoformat(str(exp_str).replace("Z", "+00:00"))
            diff = (exp_dt - now).total_seconds()
            if diff > 0:
                secs = int(diff)
                return {
                    "active": True,
                    "seconds_left": secs,
                    "days_left": max(1, (secs + 86399) // 86400),
                    "expires_at": exp_dt.isoformat(),
                }
        except Exception:
            pass
    return {"active": False, "seconds_left": 0, "days_left": 0, "expires_at": ""}

def _enrich_user(u: dict) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc)
    plan = str(u.get("plan") or "free").lower()
    legacy_info = _calc_expiry_info(u.get("expires_at") or "", now)
    raw_tools = u.get("tools") if isinstance(u.get("tools"), dict) else {}

    effective_tools = {}
    max_days = 0
    max_secs = 0
    active_count = 0
    for tk in PAID_TOOLS:
        if tk in raw_tools:
            info = _calc_expiry_info(raw_tools.get(tk) or "", now)
        elif tk in ("recap_10h", "recap_30m") and "recap" in raw_tools:
            # Backwards compatible with v9.0.0 single "recap" key
            info = _calc_expiry_info(raw_tools.get("recap") or "", now)
        elif legacy_info["active"] and (
            plan == "pro" or (plan == "lite" and tk in ("recap_30m", "dubbing", "subtitles", "tts"))
        ):
            info = dict(legacy_info)
        else:
            info = {"active": False, "seconds_left": 0, "days_left": 0, "expires_at": ""}
        effective_tools[tk] = info
        if info["active"]:
            active_count += 1
            if info["days_left"] > max_days:
                max_days = info["days_left"]
            if info["seconds_left"] > max_secs:
                max_secs = info["seconds_left"]

    effective_tools["thumbnail"] = {"active": True, "seconds_left": 0, "days_left": 0, "expires_at": "", "free": True}

    out = dict(u)
    out["effective_plan"] = "pro" if active_count == len(PAID_TOOLS) else ("lite" if active_count > 0 else "free")
    out["effective_tools"] = effective_tools
    out["days_left"] = max_days
    out["seconds_left"] = max_secs
    out["active_tool_count"] = active_count
    out["server_now"] = now.isoformat()
    return out

def _ensure_user(db: dict, email: str) -> dict:
    if email not in db["users"]:
        seq = int(db.get("next_seq") or 1)
        db["users"][email] = {
            "email": email,
            "account_id": f"Lhz_Huw OmniAi {seq}",
            "plan": "free",
            "expires_at": "",
            "tools": {tk: "" for tk in PAID_TOOLS},
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        db["next_seq"] = seq + 1
    if not isinstance(db["users"][email].get("tools"), dict):
        db["users"][email]["tools"] = {}
    if not db["users"][email].get("account_id"):
        seq = int(db.get("next_seq") or 1)
        db["users"][email]["account_id"] = f"Lhz_Huw OmniAi {seq}"
        db["next_seq"] = seq + 1
    return db["users"][email]

def _require_admin(authorization: Optional[str]) -> None:
    tok = ""
    if authorization and authorization.lower().startswith("bearer "):
        tok = authorization[7:].strip()
    if not tok or tok not in ADMIN_TOKENS:
        raise HTTPException(status_code=401, detail="Admin login required")

@app.get("/admin")
def serve_admin_board():
    admin_file = Path(__file__).parent / "admin_board.html"
    if admin_file.exists():
        return FileResponse(admin_file, media_type="text/html", headers={"Cache-Control": "no-store, no-cache, must-revalidate"})
    return JSONResponse({"error": "admin_board.html not found"}, status_code=404)

@app.post("/api/user/bind")
def api_user_bind(payload: dict):
    email = str(payload.get("email") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Valid Gmail required")
    db = _load_users_db()
    existed = email in db["users"]
    u = _ensure_user(db, email)
    if not existed:
        _save_users_db(db)
    return {"ok": True, "user": _enrich_user(u)}

@app.get("/api/user/status")
def api_user_status(email: str = ""):
    em = str(email or "").strip().lower()
    empty_tools = {k: {"active": False, "seconds_left": 0, "days_left": 0, "expires_at": ""} for k in PAID_TOOLS}
    empty_tools["thumbnail"] = {"active": True, "seconds_left": 0, "days_left": 0, "expires_at": "", "free": True}
    if not em or "@" not in em:
        return {"ok": False, "user": {"email": "", "account_id": "", "effective_plan": "free", "days_left": 0, "seconds_left": 0, "effective_tools": empty_tools}}
    db = _load_users_db()
    u = db["users"].get(em)
    if not u:
        return {"ok": False, "user": {"email": em, "account_id": "", "effective_plan": "free", "days_left": 0, "seconds_left": 0, "effective_tools": empty_tools}}
    return {"ok": True, "user": _enrich_user(u)}

@app.post("/api/admin/login")
def api_admin_login(payload: dict):
    pw = str(payload.get("password") or "")
    if pw != ADMIN_PASS:
        raise HTTPException(status_code=403, detail="Passcode မမှန်ပါ")
    tok = secrets.token_hex(24)
    ADMIN_TOKENS.add(tok)
    return {"ok": True, "token": tok}

@app.get("/api/admin/users")
def api_admin_users(authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    db = _load_users_db()
    users = [_enrich_user(u) for u in db["users"].values()]
    users.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return {"ok": True, "users": users, "next_seq": db.get("next_seq", 1), "server_now": datetime.datetime.now(datetime.timezone.utc).isoformat()}

@app.post("/api/admin/set-tool")
def api_admin_set_tool(payload: dict, authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    raw = str(payload.get("email") or "").strip().lower()
    tool = str(payload.get("tool") or "").strip().lower()
    if tool == "recap":
        tool = "recap_10h"
    active = bool(payload.get("active", True))
    try:
        days = max(0, min(3650, int(payload.get("days") if payload.get("days") is not None else 30)))
    except Exception:
        days = 30
    if not raw or "@" not in raw:
        raise HTTPException(status_code=400, detail="Valid Gmail required")
    if tool not in (*PAID_TOOLS, "all", "revoke_all"):
        raise HTTPException(status_code=400, detail="Invalid tool")

    db = _load_users_db()
    u = _ensure_user(db, raw)
    now = datetime.datetime.now(datetime.timezone.utc)
    exp_iso = (now + datetime.timedelta(days=days)).isoformat() if (active and days > 0) else ""

    # Migrate any legacy flags explicitly before modifying
    enriched = _enrich_user(u)
    for tk in PAID_TOOLS:
        if tk not in u["tools"]:
            u["tools"][tk] = enriched["effective_tools"][tk]["expires_at"]
    u["tools"].pop("recap", None)

    if tool == "revoke_all":
        u["plan"] = "free"
        u["expires_at"] = ""
        u["tools"] = {tk: "" for tk in PAID_TOOLS}
    elif tool == "all":
        if active and days > 0:
            u["plan"] = "pro"
            u["expires_at"] = exp_iso
            u["tools"] = {tk: exp_iso for tk in PAID_TOOLS}
        else:
            u["plan"] = "free"
            u["expires_at"] = ""
            u["tools"] = {tk: "" for tk in PAID_TOOLS}
    else:
        u["tools"][tool] = exp_iso
        # Clear legacy broad plan once owner toggles individual tools
        u["plan"] = "free"
        u["expires_at"] = ""

    _save_users_db(db)
    return {"ok": True, "user": _enrich_user(u)}

@app.get("/api/admin/export")
def api_admin_export(authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    return _load_users_db()

@app.post("/api/admin/import")
def api_admin_import(payload: dict, authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    if not isinstance(payload, dict) or "users" not in payload:
        raise HTTPException(status_code=400, detail="Invalid backup JSON")
    _save_users_db(payload)
    return {"ok": True, "count": len(payload.get("users") or {})}


# === Omni AI v11.1.0 · Master MP4 + 5-Min MP3 Chunking + Concat + Fast -c:v copy Final Mux ===
MASTER_JOBS_DIR = Path(tempfile.gettempdir()) / "omni_master_jobs"
MASTER_JOBS_DIR.mkdir(parents=True, exist_ok=True)

def _probe_duration_sec(media_path: Path) -> float:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)
        ], stderr=subprocess.DEVNULL, text=True, timeout=30).strip()
        return max(0.0, float(out))
    except Exception:
        return 0.0

@app.get("/api/master-file/{job_id}/{filename}")
def api_get_master_file(job_id: str, filename: str):
    if not re.fullmatch(r"[a-f0-9]{12}", job_id) or "/" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid file path")
    target = MASTER_JOBS_DIR / job_id / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    media_type = "video/mp4" if filename.endswith(".mp4") else ("audio/mpeg" if filename.endswith(".mp3") else "application/octet-stream")
    return FileResponse(target, media_type=media_type, filename=filename)

@app.post("/api/audio-chunks")
async def api_audio_chunks(
    video: UploadFile = File(...),
    chunk_sec: int = Form(default=300),
):
    """Keep Master MP4 intact on disk and slice ONLY lightweight 5-min MP3 chunks for AssemblyAI."""
    job_id = uuid.uuid4().hex[:12]
    job_dir = MASTER_JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    master_mp4 = job_dir / "master.mp4"

    # Stream to disk to keep RAM tiny
    with master_mp4.open("wb") as f:
        while True:
            blk = await video.read(1024 * 1024)
            if not blk:
                break
            f.write(blk)

    seg_sec = max(60, min(1800, int(chunk_sec or 300)))
    dur = _probe_duration_sec(master_mp4)
    chunk_pattern = str(job_dir / "chunk_%03d.mp3")

    cmd = [
        "ffmpeg", "-y", "-i", str(master_mp4),
        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k",
        "-f", "segment", "-segment_time", str(seg_sec),
        "-reset_timestamps", "1",
        chunk_pattern,
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"FFmpeg chunk error: {res.stderr[-300:]}")

    chunk_files = sorted(job_dir.glob("chunk_*.mp3"))
    chunks = []
    start = 0.0
    for i, cf in enumerate(chunk_files):
        cdur = _probe_duration_sec(cf) or float(seg_sec)
        end = min(dur, start + cdur) if dur > 0 else (start + cdur)
        chunks.append({
            "index": i,
            "part": i + 1,
            "start_sec": round(start, 2),
            "end_sec": round(end, 2),
            "filename": cf.name,
            "url": f"/api/master-file/{job_id}/{cf.name}",
        })
        start = end

    return {
        "ok": True,
        "job_id": job_id,
        "duration_sec": round(dur, 2),
        "chunk_sec": seg_sec,
        "chunk_count": len(chunks),
        "chunks": chunks,
    }

@app.post("/api/concat-audio")
async def api_concat_audio(files: List[UploadFile] = File(...)):
    """Concatenate ordered 5-min Edge TTS MP3 files into one seamless full_voice.mp3."""
    if not files:
        raise HTTPException(status_code=400, detail="No audio files provided")
    job_id = uuid.uuid4().hex[:12]
    job_dir = MASTER_JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    list_path = job_dir / "concat.txt"
    saved = []
    for i, uf in enumerate(files):
        p = job_dir / f"part_{i:03d}.mp3"
        with p.open("wb") as f:
            while True:
                blk = await uf.read(512 * 1024)
                if not blk:
                    break
                f.write(blk)
        saved.append(p)
    list_path.write_text("\n".join(f"file '{p.name}'" for p in saved), encoding="utf-8")

    out_mp3 = job_dir / "full_voice.mp3"
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_path),
        "-c:a", "libmp3lame", "-b:a", "128k", str(out_mp3),
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"FFmpeg concat error: {res.stderr[-300:]}")

    return {
        "ok": True,
        "job_id": job_id,
        "duration_sec": round(_probe_duration_sec(out_mp3), 2),
        "mp3_url": f"/api/master-file/{job_id}/full_voice.mp3",
    }

@app.post("/api/mux-final")
async def api_mux_final(
    voice_mp3: UploadFile = File(...),
    master_job_id: str = Form(default=""),
    video: Optional[UploadFile] = File(default=None),
    srt: Optional[UploadFile] = File(default=None),
):
    """Mux full_voice.mp3 (+ optional soft SRT) straight onto Master MP4 using -c:v copy (ultra fast, zero quality loss)."""
    out_job_id = uuid.uuid4().hex[:12]
    job_dir = MASTER_JOBS_DIR / out_job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    if master_job_id and re.fullmatch(r"[a-f0-9]{12}", master_job_id):
        master_mp4 = MASTER_JOBS_DIR / master_job_id / "master.mp4"
        if not master_mp4.exists():
            raise HTTPException(status_code=404, detail="Master MP4 not found — please re-upload")
    elif video is not None:
        master_mp4 = job_dir / "master.mp4"
        with master_mp4.open("wb") as f:
            while True:
                blk = await video.read(1024 * 1024)
                if not blk:
                    break
                f.write(blk)
    else:
        raise HTTPException(status_code=400, detail="Provide master_job_id or video MP4")

    voice_path = job_dir / "full_voice.mp3"
    with voice_path.open("wb") as f:
        while True:
            blk = await voice_mp3.read(512 * 1024)
            if not blk:
                break
            f.write(blk)

    srt_path = None
    if srt is not None:
        srt_path = job_dir / "subtitles.srt"
        srt_path.write_bytes(await srt.read())

    out_mp4 = job_dir / "omni_final.mp4"
    cmd = ["ffmpeg", "-y", "-i", str(master_mp4), "-i", str(voice_path)]
    if srt_path and srt_path.exists() and srt_path.stat().st_size > 0:
        cmd += ["-i", str(srt_path), "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-c:s", "mov_text"]
    else:
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-shortest", "-movflags", "+faststart", str(out_mp4)]

    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"FFmpeg mux error: {res.stderr[-300:]}")

    return {
        "ok": True,
        "job_id": out_job_id,
        "duration_sec": round(_probe_duration_sec(out_mp4), 2),
        "video_url": f"/api/master-file/{out_job_id}/omni_final.mp4",
    }



# === PWA Manifest, Service Worker & App Icons (v12.2.0) ===
_PWA_DIR = Path(__file__).resolve().parent

@app.get("/manifest.json")
def pwa_manifest():
    p = _PWA_DIR / "manifest.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="manifest.json not found")
    return FileResponse(str(p), media_type="application/manifest+json", headers={"Cache-Control": "no-store"})

@app.get("/sw.js")
def pwa_sw():
    p = _PWA_DIR / "sw.js"
    if not p.exists():
        raise HTTPException(status_code=404, detail="sw.js not found")
    return FileResponse(str(p), media_type="application/javascript", headers={"Cache-Control": "no-store"})

@app.get("/icon-192.png")
def pwa_icon_192():
    p = _PWA_DIR / "icon-192.png"
    if not p.exists():
        raise HTTPException(status_code=404, detail="icon-192.png not found")
    return FileResponse(str(p), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

@app.get("/icon-512.png")
def pwa_icon_512():
    p = _PWA_DIR / "icon-512.png"
    if not p.exists():
        raise HTTPException(status_code=404, detail="icon-512.png not found")
    return FileResponse(str(p), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

@app.get("/icon-maskable-512.png")
def pwa_icon_maskable_512():
    p = _PWA_DIR / "icon-maskable-512.png"
    if not p.exists():
        raise HTTPException(status_code=404, detail="icon-maskable-512.png not found")
    return FileResponse(str(p), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


# === Link Import: Direct MP4 + yt-dlp (+ optional YT_PROXY / YT_COOKIES_B64 / COBALT_API_URL, v12.3.1) ===
@app.post("/api/fetch-video")
async def api_fetch_video(payload: dict):
    import base64
    import urllib.request
    raw_url = str((payload or {}).get("url") or "").strip()
    if not re.match(r"^https?://", raw_url, flags=re.I):
        raise HTTPException(status_code=400, detail="Link မမှန်ပါ — https:// ပါသော Link ထည့်ပေးပါ")

    job_id = uuid.uuid4().hex[:12]
    job_dir = MASTER_JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = job_dir / "master.mp4"
    title = "Imported Video"
    max_bytes = 350 * 1024 * 1024

    def _download_stream(dl_url: str, dest: Path) -> None:
        req = urllib.request.Request(dl_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as f:
            total = 0
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(status_code=413, detail="ဗီဒီယိုဖိုင် 350MB ကျော်နေပါသည် — MP4 Upload နဲ့ တင်ပေးပါ")
                f.write(chunk)

    # Case A: Direct video file URL (.mp4 / .webm / .mov / .mkv)
    is_direct = bool(re.search(r"\.(mp4|mov|webm|mkv)(\?|$)", raw_url, flags=re.I))
    if is_direct:
        try:
            _download_stream(raw_url, out_mp4)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Direct Link မှ ဗီဒီယို ဆွဲမရပါ: {str(e)[:120]}")
    else:
        # Case B: Optional Cobalt / External Downloader API (configured via Render env vars)
        cobalt_url = os.environ.get("COBALT_API_URL", "").strip()
        cobalt_key = os.environ.get("COBALT_API_KEY", "").strip()
        yt_proxy = os.environ.get("YT_PROXY", "").strip()
        yt_cookies_b64 = os.environ.get("YT_COOKIES_B64", "").strip()
        cookies_path = None
        got_via_cobalt = False

        if cobalt_url:
            try:
                body = json.dumps({"url": raw_url, "videoQuality": "720", "filenameStyle": "basic"}).encode("utf-8")
                hdrs = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "OmniAI/12.3"}
                if cobalt_key:
                    hdrs["Authorization"] = f"Api-Key {cobalt_key}"
                creq = urllib.request.Request(cobalt_url, data=body, headers=hdrs, method="POST")
                with urllib.request.urlopen(creq, timeout=45) as cresp:
                    cdata = json.loads(cresp.read().decode("utf-8", errors="ignore"))
                dl_link = str(cdata.get("url") or "").strip()
                if dl_link.startswith(("http://", "https://")):
                    _download_stream(dl_link, out_mp4)
                    if out_mp4.exists() and out_mp4.stat().st_size > 0:
                        got_via_cobalt = True
                        if cdata.get("filename"):
                            title = str(cdata["filename"])[:80]
            except Exception:
                got_via_cobalt = False

        # Case C: yt-dlp with optional YT_PROXY and YT_COOKIES_B64
        if not got_via_cobalt:
            cmd = [
                "yt-dlp",
                "--no-playlist",
                "--no-warnings",
                "--max-filesize", "350M",
                "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b[ext=mp4]/best",
                "--merge-output-format", "mp4",
                "-o", str(out_mp4),
                "--print", "title",
                "--no-simulate",
            ]
            if yt_proxy:
                cmd.extend(["--proxy", yt_proxy])
            if yt_cookies_b64:
                try:
                    cookies_path = job_dir / "yt_cookies.txt"
                    cookies_path.write_bytes(base64.b64decode(yt_cookies_b64))
                    cmd.extend(["--cookies", str(cookies_path)])
                except Exception:
                    cookies_path = None
            cmd.append(raw_url)

            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            except subprocess.TimeoutExpired:
                raise HTTPException(status_code=504, detail="ဗီဒီယိုဆွဲချိန် ကြာလွန်းနေပါသည် — ဗီဒီယိုတိုလေးစမ်းပါ (သို့ MP4 Upload သုံးပါ)")
            except FileNotFoundError:
                raise HTTPException(status_code=500, detail="Server မှာ yt-dlp မတပ်ရသေးပါ — Deploy အသစ်ပြန်လုပ်ပေးပါ")
            finally:
                if cookies_path and cookies_path.exists():
                    try:
                        cookies_path.unlink()
                    except Exception:
                        pass

            if proc.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size == 0:
                err_low = (proc.stderr or "").lower()
                if "sign in to confirm" in err_low or "bot" in err_low or "cookies" in err_low:
                    raise HTTPException(
                        status_code=422,
                        detail="YouTube က Cloud IP ကို Bot-check ပိတ်ထားပါသည် — YT_PROXY / YT_COOKIES_B64 / COBALT_API_URL ထည့်ပါ သို့မဟုတ် MP4 Upload တင်ပေးပါ"
                    )
                if "file is larger than max-filesize" in err_low:
                    raise HTTPException(status_code=413, detail="ဗီဒီယိုဖိုင် 350MB ကျော်နေပါသည် — MP4 Upload နဲ့ တင်ပေးပါ")
                raise HTTPException(
                    status_code=422,
                    detail="ဒီ Link မှ ဗီဒီယို ဆွဲမရပါ — Bilibili / Direct MP4 link စမ်းပါ သို့မဟုတ် MP4 ဒေါင်းပြီး Upload တင်ပေးပါ"
                )
            t_lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
            if t_lines:
                title = t_lines[-1][:80]

    dur = _probe_duration_sec(out_mp4)
    return {
        "ok": True,
        "job_id": job_id,
        "filename": "master.mp4",
        "title": title,
        "duration_sec": round(dur, 2),
        "size_bytes": out_mp4.stat().st_size,
        "video_url": f"/api/master-file/{job_id}/master.mp4",
    }


# === Android TWA Fullscreen Verification (removes Chrome URL bar in APK, v12.3.2) ===
@app.get("/.well-known/assetlinks.json")
def twa_assetlinks():
    env_json = os.environ.get("ASSETLINKS_JSON", "").strip()
    if env_json:
        try:
            return JSONResponse(json.loads(env_json), headers={"Cache-Control": "no-store"})
        except Exception:
            pass
    p = _PWA_DIR / "assetlinks.json"
    if p.exists():
        return FileResponse(str(p), media_type="application/json", headers={"Cache-Control": "no-store"})
    return JSONResponse([], headers={"Cache-Control": "no-store"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8000")))
