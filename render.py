"""Render jobs for the hub. Inputs come from env: JOB, URL, ARGS. Outputs go to ./out."""
import os, subprocess, shlex, json, sys, urllib.request
JOB = os.environ.get("JOB", "selftest")
URL = os.environ.get("URL", "")
ARGS = shlex.split(os.environ.get("ARGS", ""))
opt = dict(a.split("=", 1) for a in ARGS if "=" in a)
os.makedirs("out", exist_ok=True)

def sh(*c):
    print("+", " ".join(c), flush=True)
    subprocess.run(c, check=True)

def fetch(url, dest):
    if not url.startswith(("http://", "https://")):
        sys.exit("bad url")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b)

def ts(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h:02}:{m:02}:{s:06.3f}".replace(".", ",")

def transcribe(src, base):
    from faster_whisper import WhisperModel
    model = WhisperModel(opt.get("model", "small"), device="cpu", compute_type="int8")
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    segs, info = model.transcribe(audio, language=opt.get("language") or None, vad_filter=True)
    out, txt = [], []
    for i, s in enumerate(segs, 1):
        out.append(f"{i}\n{ts(s.start)} --> {ts(s.end)}\n{s.text.strip()}\n")
        txt.append(s.text.strip())
    open(base + ".srt", "w", encoding="utf-8").write("\n".join(out))
    open(base + ".txt", "w", encoding="utf-8").write("\n".join(txt))
    json.dump({"language": info.language, "duration": info.duration}, open(base + ".json", "w"))
    print("language", info.language, "duration", info.duration)

FONT = "Noto Sans Arabic"
def burn(src, srt, out):
    sh("ffmpeg", "-y", "-i", src, "-vf", "subtitles=%s:force_style='FontName=%s,FontSize=26,Outline=2,MarginV=40'" % (srt, FONT),
       "-c:a", "copy", out)

if JOB == "selftest":
    sh("espeak-ng", "-w", "t.wav", "This is a test of the render pipeline. One two three.")
    sh("ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x101030:s=640x360:d=6", "-i", "t.wav",
       "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "out/selftest.mp4")
    transcribe("t.wav", "out/selftest")
    # Arabic burn-in check with a fixed Arabic line (tests fonts and right-to-left shaping)
    open("ar.srt", "w", encoding="utf-8").write("1\n00:00:00,000 --> 00:00:05,000\nمرحبا بكم في قناة البرية عن قرب\nاختبار الترجمة العربية 123\n")
    burn("out/selftest.mp4", "ar.srt", "out/selftest_arabic_burn.mp4")
elif JOB == "transcribe":
    fetch(URL, "in.media")
    transcribe("in.media", "out/transcript")
elif JOB == "subtitle":
    fetch(URL, "in.media")
    transcribe("in.media", "out/transcript")
    burn("in.media", "out/transcript.srt", "out/subtitled.mp4")
elif JOB == "ffmpeg":
    fetch(URL, "in.media")
    extra = shlex.split(opt.get("ffmpeg", ""))
    sh("ffmpeg", "-y", "-i", "in.media", *extra, "out/result." + opt.get("ext", "mp4"))
else:
    sys.exit("unknown job")
