import sys
import shutil
import subprocess
from pathlib import Path

import yt_dlp


DOWNLOAD_DIR = Path("downloads")
SEPARATED_DIR = Path("separated")


def ensure_dependencies():
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found in PATH. Install FFmpeg first.")


def download_to_mp3(url: str, output_dir: Path, playlist: bool = False) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    ydl_opts = {
        "format": "bestaudio/best",
        # yt-dlp downloads the source audio first, then FFmpegExtractAudio
        # converts it to MP3 in the same output folder.
        "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
        "noplaylist": not playlist,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
    }

    mp3_files = []

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

        entries = info["entries"] if "entries" in info and info["entries"] else [
            info]

        for entry in entries:
            # This is the original downloaded file path before postprocessing.
            raw_path = Path(ydl.prepare_filename(entry))
            # After FFmpegExtractAudio, extension becomes .mp3
            mp3_path = raw_path.with_suffix(".mp3")

            if mp3_path.exists():
                mp3_files.append(mp3_path)
            else:
                # Some extractors can produce a final file path that differs from
                # the original template, so fall back to the newest MP3 we find.
                candidates = sorted(output_dir.glob(
                    "*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
                if candidates:
                    mp3_files.append(candidates[0])

    # dedupe while preserving order
    seen = set()
    result = []
    for p in mp3_files:
        rp = p.resolve()
        if rp not in seen and p.exists():
            seen.add(rp)
            result.append(p)

    return result


def run_demucs(input_file: Path, output_root: Path) -> tuple[Path, Path]:
    output_root.mkdir(parents=True, exist_ok=True)

    # Run Demucs via its CLI so this script uses the installed command-line
    # interface in the current Python environment.
    cmd = [
        sys.executable,
        "-m",
        "demucs",
        "--two-stems=vocals",
        "--mp3",
        "-o",
        str(output_root),
        str(input_file),
    ]

    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)

    # Demucs usually creates something like:
    # separated/htdemucs/<track_name>/vocals.mp3
    # separated/htdemucs/<track_name>/no_vocals.mp3
    track_name = input_file.stem

    vocals = list(output_root.rglob(f"{track_name}/vocals.mp3"))
    instrumental = list(output_root.rglob(f"{track_name}/no_vocals.mp3"))

    if not vocals:
        raise FileNotFoundError(
            f"Demucs finished, but vocals.mp3 was not found under {output_root.resolve()}"
        )
    if not instrumental:
        raise FileNotFoundError(
            f"Demucs finished, but no_vocals.mp3 was not found under {output_root.resolve()}"
        )

    vocals_path = vocals[0]
    instrumental_path = instrumental[0]

    # Rename Demucs's generic stem names so each track is self-describing.
    renamed_vocals = vocals_path.with_name(f"{track_name} - vocals.mp3")
    renamed_instrumental = instrumental_path.with_name(
        f"{track_name} - instrumental.mp3")

    vocals_path.replace(renamed_vocals)
    instrumental_path.replace(renamed_instrumental)

    return renamed_vocals, renamed_instrumental


def main():
    ensure_dependencies()

    url = input("YouTube URL: ").strip()
    playlist = input("Treat as playlist? (y/N): ").strip().lower() == "y"

    mp3_files = download_to_mp3(url, DOWNLOAD_DIR, playlist=playlist)

    if not mp3_files:
        print("No MP3 files found after download/conversion.")
        return

    print("\nCreated MP3 files:")
    for f in mp3_files:
        print(" -", f.resolve())

    for mp3 in mp3_files:
        print(f"\nSeparating: {mp3.name}")
        try:
            vocals_path, instrumental_path = run_demucs(mp3, SEPARATED_DIR)
            print("Vocals:", vocals_path.resolve())
            print("Instrumental:", instrumental_path.resolve())
        except Exception as e:
            print("Error:", e)


if __name__ == "__main__":
    main()
