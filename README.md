# StreamGrab — GUI Video Downloader

A small desktop app that downloads videos from streaming URLs via a graphical
interface. Paste a link, pick a quality, choose where to save, and click
**Download**. Built with Python, tkinter, and [yt-dlp](https://github.com/yt-dlp/yt-dlp),
which supports YouTube, Vimeo, X/Twitter, Twitch, and roughly a thousand other sites.

## Features

- Paste any supported streaming URL and download it
- Quality presets, including **"Best available"** — see below for why this
  matches what your browser streams
- Browse-to-select destination folder
- Live progress bar with download speed and ETA
- Optional whole-playlist download
- Audio-only mode (extracts MP3)
- Cancel button, background-threaded downloads, resumable partial files

## How the "browser quality" works

Modern streaming sites use adaptive streaming (HLS/DASH): the browser picks
the highest-quality video and audio tracks your connection can handle, often
as *separate* streams. StreamGrab's default preset uses yt-dlp's
`bestvideo*+bestaudio/best` selector, which downloads the best video track and
best audio track available and merges them into a single MP4 with ffmpeg —
i.e., the same top quality the browser player would request, or better.

If you want a specific cap instead, pick 1080p / 720p / 480p from the dropdown.

## Installation

### 1. Python dependencies

Requires Python 3.9+.

```bash
pip install -r requirements.txt
```

### 2. ffmpeg (required for merging and audio extraction)

| OS | Command |
|---|---|
| Windows | `winget install ffmpeg` (or download a build from gyan.dev and add `bin` to PATH) |
| macOS | `brew install ffmpeg` |
| Debian/Ubuntu | `sudo apt install ffmpeg` |

Verify with `ffmpeg -version`.

### 3. JavaScript runtime (required for YouTube)

Since yt-dlp 2025.11.12, YouTube extraction needs an external JavaScript
runtime. Install **Deno** (recommended, enabled by default):

| OS | Command |
|---|---|
| Windows | `winget install deno` |
| macOS | `brew install deno` |
| Linux | `curl -fsSL https://deno.land/install.sh \| sh` |

Other runtimes (Node, QuickJS, Bun) also work but must be enabled explicitly.
Non-YouTube sites work fine without a JS runtime.

### 4. tkinter (Linux only)

tkinter ships with Python on Windows and macOS. On Debian/Ubuntu:

```bash
sudo apt install python3-tk
```

## Usage

```bash
python video_downloader.py
```

1. Paste the video URL (or click **Paste** to use the clipboard).
2. Choose a quality preset (default: best available).
3. Click **Browse…** to pick the destination folder.
4. Click **Download**. Progress, speed, and ETA appear in the status bar;
   details go to the log panel.

## Troubleshooting

- **"ffmpeg was not found"** — ffmpeg isn't installed or isn't on PATH. The
  app needs it to merge video+audio and to extract MP3 audio.
- **YouTube fails / "No supported JavaScript runtime"** — install Deno (see
  above) and make sure it's on PATH.
- **403 / sign-in errors** — the site may require login or has changed its
  player. First run `pip install --upgrade yt-dlp`. For private or age-gated
  videos, uncomment the `cookiesfrombrowser` line in `video_downloader.py` to
  reuse your browser's login session.
- **A site isn't supported** — check the
  [supported sites list](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).
- **Want to see every available format?** Run `yt-dlp -F "URL"` in a terminal.

## Packaging as a standalone app (optional)

```bash
pip install pyinstaller
pyinstaller --noconsole --onefile --name StreamGrab video_downloader.py
```

The binary lands in `dist/`. Note that ffmpeg and Deno still need to be
installed on the target machine (or bundled alongside the exe).

## Legal note

Download only content you have the rights to save (your own uploads,
Creative Commons / public-domain material, or where the site explicitly
permits it). Downloading copyrighted content may violate the site's terms of
service and local law. This tool is provided for legitimate personal use.
