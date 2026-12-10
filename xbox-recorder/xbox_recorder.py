"""
Xbox Recorder - enregistre ta Xbox sur PC SANS carte de capture.

Principe :
  1. L'appli Xbox (Windows) diffuse ta console sur le PC via le reseau
     ("Jeu a distance" / Remote Play).
  2. Ce programme capture l'ecran (Desktop Duplication, tres leger) + le son
     du PC (loopback WASAPI) et encode en direct avec ta carte graphique :
       NVIDIA -> h264_nvenc / hevc_nvenc
       AMD    -> h264_amf   / hevc_amf
       Intel  -> h264_qsv   / hevc_qsv
     (repli automatique sur x264 CPU si aucun encodeur GPU ne marche)

Utilisation :
  python xbox_recorder.py                 # 1080p60, detection auto du GPU
  python xbox_recorder.py --codec hevc --bitrate 20M
  python xbox_recorder.py --monitor 1 --fps 30
  python xbox_recorder.py --list
Touche Ctrl+C (ou Entree) pour arreter l'enregistrement.
"""
import argparse
import datetime as dt
import os
import shutil
import subprocess
import sys
import threading

SAMPLE_RATE = 48000
CHANNELS = 2

ENCODERS = {
    "nvidia": {"h264": "h264_nvenc", "hevc": "hevc_nvenc"},
    "amd":    {"h264": "h264_amf",   "hevc": "hevc_amf"},
    "intel":  {"h264": "h264_qsv",   "hevc": "hevc_qsv"},
    "cpu":    {"h264": "libx264",    "hevc": "libx265"},
}


def find_ffmpeg():
    local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg.exe")
    if os.path.isfile(local):
        return local
    path = shutil.which("ffmpeg")
    if not path:
        sys.exit("ffmpeg introuvable. Installe-le :  winget install Gyan.FFmpeg\n"
                 "ou mets ffmpeg.exe dans le meme dossier que ce script.")
    return path


def encoder_works(ffmpeg, enc):
    """Teste reellement l'encodeur sur 1 frame (un encodeur liste n'est pas forcement utilisable)."""
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
           "-i", "color=black:s=1280x720:d=0.1", "-frames:v", "1",
           "-c:v", enc, "-f", "null", "-"]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=20).returncode == 0
    except Exception:
        return False


def pick_encoder(ffmpeg, vendor, codec):
    order = [vendor] if vendor != "auto" else ["nvidia", "amd", "intel"]
    for v in order:
        enc = ENCODERS[v][codec]
        if encoder_works(ffmpeg, enc):
            return v, enc
    print("! Aucun encodeur GPU fonctionnel trouve, repli sur le CPU (plus lourd).")
    return "cpu", ENCODERS["cpu"][codec]


def encoder_args(vendor, enc, bitrate, fps):
    gop = str(fps * 2)
    if vendor == "nvidia":
        return ["-c:v", enc, "-preset", "p5", "-tune", "hq", "-rc", "vbr",
                "-b:v", bitrate, "-maxrate", bitrate, "-bufsize", bitrate, "-g", gop]
    if vendor == "amd":
        return ["-c:v", enc, "-quality", "quality", "-rc", "vbr_peak",
                "-b:v", bitrate, "-maxrate", bitrate, "-g", gop]
    if vendor == "intel":
        return ["-c:v", enc, "-preset", "medium", "-b:v", bitrate,
                "-maxrate", bitrate, "-g", gop]
    return ["-c:v", enc, "-preset", "veryfast", "-b:v", bitrate,
            "-maxrate", bitrate, "-bufsize", bitrate, "-g", gop]


def list_devices():
    try:
        import soundcard as sc
        print("Sorties audio (son capture en loopback) :")
        for i, s in enumerate(sc.all_speakers()):
            print(f"  [{i}] {s.name}")
        print(f"Par defaut : {sc.default_speaker().name}")
    except ImportError:
        print("Module 'soundcard' manquant :  pip install -r requirements.txt")
    ffmpeg = find_ffmpeg()
    print("\nEncodeurs GPU disponibles :")
    for v in ("nvidia", "amd", "intel"):
        for c, enc in ENCODERS[v].items():
            print(f"  {enc:12s} {'OK' if encoder_works(ffmpeg, enc) else '--'}")


def audio_pump(proc, speaker_index, stop):
    """Capture le son du PC (loopback) et l'envoie en PCM float32 dans ffmpeg (stdin)."""
    import soundcard as sc
    import numpy as np
    speakers = sc.all_speakers()
    spk = speakers[speaker_index] if speaker_index is not None else sc.default_speaker()
    mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
    block = SAMPLE_RATE // 100  # 10 ms
    try:
        with mic.recorder(samplerate=SAMPLE_RATE, channels=CHANNELS, blocksize=block) as rec:
            while not stop.is_set():
                data = rec.record(numframes=block)
                if data.shape[1] == 1:
                    data = np.repeat(data, 2, axis=1)
                proc.stdin.write(data.astype("<f4").tobytes())
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser(description="Enregistre ta Xbox (via l'appli Xbox Remote Play) avec ton GPU.")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--bitrate", default="15M", help="ex: 10M, 15M, 25M (defaut 15M)")
    ap.add_argument("--codec", choices=["h264", "hevc"], default="h264")
    ap.add_argument("--gpu", choices=["auto", "nvidia", "amd", "intel", "cpu"], default="auto")
    ap.add_argument("--monitor", type=int, default=0, help="index de l'ecran a capturer (0 = principal)")
    ap.add_argument("--crop", help="zone a garder : largeur:hauteur:x:y (ex: 1920:1080:0:0)")
    ap.add_argument("--scale", help="redimensionner, ex: 1920:1080")
    ap.add_argument("--speaker", type=int, help="index de la sortie audio a capturer (voir --list)")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.path.expanduser("~"), "Videos", "XboxRecords"))
    ap.add_argument("--list", action="store_true", help="liste sorties audio et encodeurs GPU")
    a = ap.parse_args()

    if os.name != "nt":
        sys.exit("Ce programme fonctionne sous Windows (capture Desktop Duplication + appli Xbox).")
    if a.list:
        return list_devices()

    ffmpeg = find_ffmpeg()
    print("Detection de l'encodeur GPU...")
    vendor, enc = (("cpu", ENCODERS["cpu"][a.codec]) if a.gpu == "cpu"
                   else pick_encoder(ffmpeg, a.gpu, a.codec))
    print(f"-> Encodeur : {enc} ({vendor})")

    os.makedirs(a.out, exist_ok=True)
    outfile = os.path.join(a.out, f"xbox_{dt.datetime.now():%Y-%m-%d_%H-%M-%S}.mkv")

    # Video : Desktop Duplication API (capture GPU, quasi sans impact sur les perfs)
    vf = ["hwdownload", "format=bgra"]
    if a.crop:
        vf.append(f"crop={a.crop}")
    if a.scale:
        vf.append(f"scale={a.scale}:flags=lanczos")
    vf.append("format=nv12" if vendor != "cpu" else "format=yuv420p")

    cmd = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-stats", "-y",
           "-thread_queue_size", "1024",
           "-f", "lavfi", "-i",
           f"ddagrab=output_idx={a.monitor}:framerate={a.fps}:draw_mouse=0"]
    if not a.no_audio:
        cmd += ["-thread_queue_size", "1024", "-f", "f32le",
                "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "-i", "pipe:0"]
    cmd += ["-vf", ",".join(vf)]
    cmd += encoder_args(vendor, enc, a.bitrate, a.fps)
    if not a.no_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += [outfile]

    # Groupe de process separe : Ctrl+C n'arrive qu'a nous, et on arrete ffmpeg
    # proprement avec CTRL_BREAK (ffmpeg finalise alors le fichier).
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if not a.no_audio else None,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    stop = threading.Event()
    if not a.no_audio:
        t = threading.Thread(target=audio_pump, args=(proc, a.speaker, stop), daemon=True)
        t.start()

    print(f"\n● ENREGISTREMENT en cours -> {outfile}")
    print("  Appuie sur Entree (ou Ctrl+C) pour arreter.\n")
    try:
        threading.Thread(target=lambda: (input(), stop.set()), daemon=True).start()
        while not stop.is_set() and proc.poll() is None:
            stop.wait(0.2)
    except KeyboardInterrupt:
        pass
    stop.set()

    # Fin propre : on ferme l'audio puis on demande a ffmpeg de finaliser le fichier
    if not a.no_audio:
        t.join(timeout=2)
    if proc.poll() is None:
        try:
            import signal
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        except Exception:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.terminate()
    print(f"\nTermine. Fichier : {outfile}")
    print("(MKV = fichier recuperable meme en cas de crash. Pour du MP4 :"
          f' ffmpeg -i "{outfile}" -c copy video.mp4 )')


if __name__ == "__main__":
    main()
