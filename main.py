import sys
import shutil
import subprocess
from pathlib import Path
import threading
from tkinter import *
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from PIL import Image, ImageTk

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


class YouTubeAudioSplitterGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Audio Splitter")
        self.root.geometry("700x600")
        self.root.resizable(True, True)

        # Set window icon
        try:
            icon_path = Path("icon.png")
            if icon_path.exists():
                icon_image = Image.open(icon_path)
                icon_photo = ImageTk.PhotoImage(icon_image)
                self.root.iconphoto(False, icon_photo)
        except Exception as e:
            print(f"Warning: Could not load icon: {e}")

        # Check dependencies at startup
        try:
            ensure_dependencies()
        except RuntimeError as e:
            messagebox.showerror("Dependencies Error", str(e))

        self.processing = False
        self.setup_ui()

    def setup_ui(self):
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(N, S, E, W))

        # URL input section
        ttk.Label(main_frame, text="YouTube URL:", font=("Arial", 10, "bold")).grid(
            row=0, column=0, sticky=W, pady=(0, 5))

        self.url_entry = ttk.Entry(main_frame, width=70)
        self.url_entry.grid(row=0, column=1, sticky=(E, W), pady=(0, 5))

        # Playlist checkbox
        self.playlist_var = BooleanVar()
        ttk.Checkbutton(main_frame, text="Process as Playlist",
                        variable=self.playlist_var).grid(row=1, column=0, columnspan=2, sticky=W, pady=(0, 10))

        # Download button
        self.download_btn = ttk.Button(main_frame, text="Download & Separate Audio",
                                       command=self.start_processing)
        self.download_btn.grid(
            row=2, column=0, columnspan=2, sticky=(E, W), pady=(0, 10))

        # Progress bar
        ttk.Label(main_frame, text="Progress:", font=("Arial", 10, "bold")).grid(
            row=3, column=0, sticky=W, pady=(10, 5))

        self.progress_var = StringVar(value="Ready")
        ttk.Label(main_frame, textvariable=self.progress_var).grid(
            row=3, column=1, sticky=W, pady=(10, 5))

        # Status text area
        ttk.Label(main_frame, text="Status Log:", font=("Arial", 10, "bold")).grid(
            row=4, column=0, sticky=W, pady=(10, 5))

        # Scrollbar for text widget
        scrollbar = ttk.Scrollbar(main_frame)
        scrollbar.grid(row=5, column=2, sticky=(N, S))

        self.status_text = Text(main_frame, height=18,
                                width=80, yscrollcommand=scrollbar.set)
        self.status_text.grid(row=5, column=0, columnspan=2,
                              sticky=(N, S, E, W), pady=(0, 10))
        scrollbar.config(command=self.status_text.yview)

        # Open folders button
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=6, column=0, columnspan=2,
                          sticky=(E, W), pady=(10, 0))

        ttk.Button(button_frame, text="Open Downloads Folder",
                   command=self.open_downloads).pack(side=LEFT, padx=5)
        ttk.Button(button_frame, text="Open Separated Folder",
                   command=self.open_separated).pack(side=LEFT, padx=5)

        # Configure grid weights for responsiveness
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(5, weight=1)

    def log(self, message):
        """Add message to status log with timestamp"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.status_text.insert(END, f"[{timestamp}] {message}\n")
        self.status_text.see(END)
        self.root.update()

    def start_processing(self):
        """Start the download and separation in a separate thread"""
        url = self.url_entry.get().strip()

        if not url:
            messagebox.showwarning("Input Error", "Please enter a YouTube URL")
            return

        if self.processing:
            messagebox.showwarning(
                "Already Processing", "Please wait for the current operation to complete")
            return

        self.processing = True
        self.download_btn.config(state=DISABLED)
        self.status_text.delete("1.0", END)

        # Run in separate thread to keep GUI responsive
        thread = threading.Thread(target=self.process_audio, args=(
            url, self.playlist_var.get()), daemon=True)
        thread.start()

    def process_audio(self, url, playlist):
        """Process audio download and separation"""
        try:
            self.progress_var.set("Downloading audio...")
            self.log(f"Starting download from: {url}")
            self.log(f"Playlist mode: {'Yes' if playlist else 'No'}")

            mp3_files = download_to_mp3(url, DOWNLOAD_DIR, playlist=playlist)

            if not mp3_files:
                self.log("ERROR: No MP3 files found after download/conversion")
                messagebox.showerror(
                    "Download Error", "No MP3 files were created")
                return

            self.log(f"\nSuccessfully created {len(mp3_files)} MP3 file(s):")
            for f in mp3_files:
                self.log(f"  • {f.name}")

            self.progress_var.set(f"Separating {len(mp3_files)} file(s)...")

            successful = 0
            failed = 0

            for idx, mp3 in enumerate(mp3_files, 1):
                self.log(f"\n[{idx}/{len(mp3_files)}] Separating: {mp3.name}")
                try:
                    vocals_path, instrumental_path = run_demucs(
                        mp3, SEPARATED_DIR)
                    self.log(f"  ✓ Vocals: {vocals_path.name}")
                    self.log(f"  ✓ Instrumental: {instrumental_path.name}")
                    successful += 1
                except Exception as e:
                    self.log(f"  ✗ Error: {str(e)}")
                    failed += 1

            self.log(f"\n{'='*50}")
            self.log(f"Processing Complete!")
            self.log(f"  Successful: {successful}/{len(mp3_files)}")
            if failed > 0:
                self.log(f"  Failed: {failed}/{len(mp3_files)}")

            self.progress_var.set("Complete!")
            messagebox.showinfo(
                "Success", f"Processing complete!\nSuccessful: {successful}/{len(mp3_files)}")

        except Exception as e:
            self.log(f"FATAL ERROR: {str(e)}")
            self.progress_var.set("Error occurred")
            messagebox.showerror("Error", f"An error occurred:\n{str(e)}")
        finally:
            self.processing = False
            self.download_btn.config(state=NORMAL)

    def open_downloads(self):
        """Open downloads folder in file explorer"""
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        import platform
        import subprocess

        if platform.system() == "Darwin":
            subprocess.run(["open", str(DOWNLOAD_DIR.resolve())])
        elif platform.system() == "Windows":
            subprocess.run(["explorer", str(DOWNLOAD_DIR.resolve())])
        else:
            subprocess.run(["xdg-open", str(DOWNLOAD_DIR.resolve())])

    def open_separated(self):
        """Open separated folder in file explorer"""
        SEPARATED_DIR.mkdir(parents=True, exist_ok=True)
        import platform
        import subprocess

        if platform.system() == "Darwin":
            subprocess.run(["open", str(SEPARATED_DIR.resolve())])
        elif platform.system() == "Windows":
            subprocess.run(["explorer", str(SEPARATED_DIR.resolve())])
        else:
            subprocess.run(["xdg-open", str(SEPARATED_DIR.resolve())])


def main():
    root = Tk()
    app = YouTubeAudioSplitterGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
