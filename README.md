# YouTube Audio Downloader and Demucs Splitter

This script downloads audio from YouTube, converts it to MP3, and uses Demucs to split each track into vocals and instrumental files.

## Requirements

- Python 3.10+ recommended
- FFmpeg installed and available in `PATH`

## Setup

1. Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install Python dependencies:

```bash
pip install -r requirements.txt
```

3. Install FFmpeg if needed:

```bash
brew install ffmpeg
```

If you are not on macOS, install FFmpeg using your system package manager and make sure `ffmpeg` works in the terminal.

## Run

```bash
python main.py
```

The script will ask for:

- a YouTube URL
- whether to treat it as a playlist

## Output

- Downloaded MP3 files go into `downloads/`
- Demucs output goes into `separated/`
- Split files are renamed to:
  - `<track name> - vocals.mp3`
  - `<track name> - instrumental.mp3`

## Move To Another Computer

On another computer, you need to:

1. Copy this project folder
2. Install Python
3. Install FFmpeg
4. Create a virtual environment
5. Run `pip install -r requirements.txt`

Demucs must be installed in the same Python environment that runs `main.py`, which is handled by the `requirements.txt` file above.
