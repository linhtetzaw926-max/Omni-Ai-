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

app = FastAPI(title="Omni AI Local TTS & Sync Server (13 Real Neural Voices)", version="4.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SAMPLE_TEXT = "မင်္ဂလာပါ အသံနမူနာအသံဖြစ်ပါသည် ရွေးချယ်လိုပါသလားခင်ဗျ"


def _make_af(eq: str = "") -> str:
    """Clean mastering chain (NO pitch shift — preserves 100% authentic neural voice timbre)."""
    parts = ["aresample=24000"]
    if eq:
        parts.append(eq)
    parts.append("acompressor=threshold=-18dB:ratio=2.2:attack=10:release=120")
    parts.append("alimiter=limit=0.95")
    return ",".join(parts)


# 13 REAL, DISTINCT Microsoft Edge Neural Voices (8 Male + 5 Female, ZERO duplicates, ZERO API key!)
VOICE_PRESETS: Dict[str, dict] = {
    # --- 8 Real Distinct Male Voices (Top Section) ---
    "thiha": {
        "id": "thiha", "name_mm": "သီဟ (Thiha)", "gender": "male", "style": "Native Burmese",
        "base_voice": "my-MM-ThihaNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "andrew": {
        "id": "andrew", "name_mm": "Andrew", "gender": "male", "style": "Warm & Confident",
        "base_voice": "en-US-AndrewMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "brian": {
        "id": "brian", "name_mm": "Brian", "gender": "male", "style": "Calm & Deep",
        "base_voice": "en-US-BrianMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "william": {
        "id": "william", "name_mm": "William", "gender": "male", "style": "Smooth Storyteller",
        "base_voice": "en-AU-WilliamMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "remy": {
        "id": "remy", "name_mm": "Remy", "gender": "male", "style": "Expressive Recap",
        "base_voice": "fr-FR-RemyMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "florian": {
        "id": "florian", "name_mm": "Florian", "gender": "male", "style": "Clear Documentary",
        "base_voice": "de-DE-FlorianMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "giuseppe": {
        "id": "giuseppe", "name_mm": "Giuseppe", "gender": "male", "style": "Rich Dramatic",
        "base_voice": "it-IT-GiuseppeMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "hyunsu": {
        "id": "hyunsu", "name_mm": "Hyunsu", "gender": "male", "style": "Crisp Modern",
        "base_voice": "ko-KR-HyunsuMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    # --- 5 Real Distinct Female Voices (Bottom Section) ---
    "nilar": {
        "id": "nilar", "name_mm": "နီလာ (Nilar)", "gender": "female", "style": "Native Burmese",
        "base_voice": "my-MM-NilarNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "ava": {
        "id": "ava", "name_mm": "Ava", "gender": "female", "style": "Expressive & Warm",
        "base_voice": "en-US-AvaMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "emma": {
        "id": "emma", "name_mm": "Emma", "gender": "female", "style": "Bright & Clear",
        "base_voice": "en-US-EmmaMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "seraphina": {
        "id": "seraphina", "name_mm": "Seraphina", "gender": "female", "style": "Smooth Narrative",
        "base_voice": "de-DE-SeraphinaMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
    "vivienne": {
        "id": "vivienne", "name_mm": "Vivienne", "gender": "female", "style": "Crisp Presenter",
        "base_voice": "fr-FR-VivienneMultilingualNeural", "rate": "+0%",
        "af": _make_af(),
    },
}

VOICE_ALIASES = {"male": "thiha", "female": "nilar"}

OUTPUT_DIR = Path(tempfile.gettempdir()) / "omni_ai_local_outputs"
SAMPLES_DIR = OUTPUT_DIR / "samples"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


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
        wav_clip = work_dir / f"cue_{idx:04d}.wav"
        await synthesize_shaped_cue_wav(cue.text, preset, rate_override, wav_clip)
        dur = probe_duration(wav_clip)

        placed_start = max(last_end + (gap_sec if idx > 0 else 0.0), cue.start)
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
        return FileResponse(app_file, media_type="text/html")
    return JSONResponse({"status": "ok", "message": "Place omni_ai_premium.html in the same folder and refresh http://127.0.0.1:8000/"})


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
    # Prefer local ./samples folder next to server script, fallback to temp cache
    local_dir = Path(__file__).parent / "samples"
    for p in (local_dir / filename, SAMPLES_DIR / filename):
        if p.exists():
            return FileResponse(p, media_type="audio/wav", filename=filename)
    raise HTTPException(status_code=404, detail="Sample not found")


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
    out_wav = SAMPLES_DIR / (f"{preset['id']}.wav" if is_default else f"{preset['id']}_{uuid.uuid4().hex[:8]}.wav")

    if not is_default or not out_wav.exists():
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8000")))
