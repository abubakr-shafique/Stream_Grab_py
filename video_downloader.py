"""
StreamGrab — a simple GUI video downloader powered by yt-dlp.

Paste a streaming URL, pick a quality, choose a destination folder, and
download. The download runs on a background thread so the UI stays
responsive, and progress is reported back through a thread-safe queue.

Requires: yt-dlp (pip), ffmpeg (system), and — for YouTube — a JavaScript
runtime such as Deno on PATH. See README.md for setup instructions.
"""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import yt_dlp

# Quality presets mapped to yt-dlp format selector expressions.
# "bestvideo*+bestaudio/best" grabs the best video-only + best audio-only
# streams and merges them with ffmpeg — this matches (or exceeds) the top
# quality a browser player would request via adaptive streaming (HLS/DASH).
QUALITY_PRESETS = {
    "Best available (what the browser streams)": "bestvideo*+bestaudio/best",
    "1080p (Full HD)": "bestvideo*[height<=1080]+bestaudio/best[height<=1080]/best",
    "720p (HD)": "bestvideo*[height<=720]+bestaudio/best[height<=720]/best",
    "480p (SD)": "bestvideo*[height<=480]+bestaudio/best[height<=480]/best",
    "Audio only (MP3)": "bestaudio/best",
}
AUDIO_ONLY_LABEL = "Audio only (MP3)"


class CancelledError(Exception):
    """Raised inside the progress hook to abort a download cleanly."""


def fmt_speed(bps):
    if not bps:
        return "—"
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if bps < 1024:
            return f"{bps:.1f} {unit}"
        bps /= 1024
    return f"{bps:.1f} TB/s"


def fmt_eta(seconds):
    if seconds is None:
        return "—"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class VideoDownloaderApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("StreamGrab — Video Downloader")
        self.geometry("680x540")
        self.minsize(580, 480)

        self.q = queue.Queue()                 # worker -> UI messages
        self.worker = None                     # download thread
        self.cancel_requested = threading.Event()

        self._build_widgets()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._poll_queue)

    # ------------------------------------------------------------------ UI
    def _build_widgets(self):
        pad = {"padx": 12, "pady": 6}
        main = ttk.Frame(self)
        main.pack(fill="both", expand=True)

        ttk.Label(main, text="Video URL:").grid(row=0, column=0, sticky="w", **pad)
        self.url_var = tk.StringVar()
        ttk.Entry(main, textvariable=self.url_var).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(main, text="Paste", width=8, command=self._paste_url).grid(row=0, column=2, **pad)

        ttk.Label(main, text="Quality:").grid(row=1, column=0, sticky="w", **pad)
        self.quality_var = tk.StringVar(value=next(iter(QUALITY_PRESETS)))
        ttk.Combobox(
            main,
            textvariable=self.quality_var,
            values=list(QUALITY_PRESETS),
            state="readonly",
        ).grid(row=1, column=1, sticky="ew", **pad)

        ttk.Label(main, text="Save to:").grid(row=2, column=0, sticky="w", **pad)
        self.dest_var = tk.StringVar(value=os.path.expanduser("~/Downloads"))
        ttk.Entry(main, textvariable=self.dest_var).grid(row=2, column=1, sticky="ew", **pad)
        ttk.Button(main, text="Browse…", width=8, command=self._choose_dest).grid(row=2, column=2, **pad)

        self.playlist_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            main,
            text="Download whole playlist (if the URL is a playlist)",
            variable=self.playlist_var,
        ).grid(row=3, column=1, sticky="w", **pad)

        btn_frame = ttk.Frame(main)
        btn_frame.grid(row=4, column=0, columnspan=3, **pad)
        self.download_btn = ttk.Button(btn_frame, text="Download", command=self.start_download)
        self.download_btn.pack(side="left", padx=4)
        self.cancel_btn = ttk.Button(
            btn_frame, text="Cancel", command=self.cancel_download, state="disabled"
        )
        self.cancel_btn.pack(side="left", padx=4)

        self.progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.progress.grid(row=5, column=0, columnspan=3, sticky="ew", **pad)

        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(main, textvariable=self.status_var).grid(
            row=6, column=0, columnspan=3, sticky="w", **pad
        )

        ttk.Label(main, text="Log:").grid(row=7, column=0, sticky="nw", **pad)
        self.log = tk.Text(main, height=10, state="disabled", wrap="word")
        self.log.grid(row=7, column=1, columnspan=2, sticky="nsew", **pad)

        main.columnconfigure(1, weight=1)
        main.rowconfigure(7, weight=1)

    # ------------------------------------------------------------- actions
    def _paste_url(self):
        try:
            self.url_var.set(self.clipboard_get().strip())
        except tk.TclError:
            pass  # clipboard empty or non-text

    def _choose_dest(self):
        folder = filedialog.askdirectory(initialdir=self.dest_var.get() or os.path.expanduser("~"))
        if folder:
            self.dest_var.set(folder)

    def start_download(self):
        url = self.url_var.get().strip()
        dest = self.dest_var.get().strip()

        if not url:
            messagebox.showwarning("Missing URL", "Please paste a video URL first.")
            return
        if not os.path.isdir(dest):
            messagebox.showwarning("Invalid folder", "Please choose a valid destination folder.")
            return

        self.cancel_requested.clear()
        self.progress["value"] = 0
        self.download_btn.config(state="disabled")
        self.cancel_btn.config(state="normal")
        self.status_var.set("Starting…")
        self._log(f"URL: {url}\nDestination: {dest}\nQuality: {self.quality_var.get()}")

        self.worker = threading.Thread(
            target=self._download_worker,
            args=(url, QUALITY_PRESETS[self.quality_var.get()], dest),
            daemon=True,
        )
        self.worker.start()

    def cancel_download(self):
        self.cancel_requested.set()
        self.status_var.set("Cancelling…")

    # ------------------------------------------------------------- worker
    def _download_worker(self, url, fmt, dest):
        ydl_opts = {
            "format": fmt,
            "outtmpl": os.path.join(dest, "%(title)s.%(ext)s"),
            "noplaylist": not self.playlist_var.get(),
            "progress_hooks": [self._progress_hook],
            "continuedl": True,               # resume partial downloads
            "retries": 5,
            "fragment_retries": 5,
            "concurrent_fragment_downloads": 4,  # faster HLS/DASH
            "quiet": True,
            "no_warnings": True,
            # Uncomment if the site needs your browser login (private/age-gated videos):
            # "cookiesfrombrowser": ("chrome",),  # or "firefox", "edge", "safari"
        }

        if self.quality_var.get() == AUDIO_ONLY_LABEL:
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
        else:
            ydl_opts["merge_output_format"] = "mp4"  # merged container for video+audio

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                title = info.get("title", "video") if info else "video"
            self.q.put(("done", f"'{title}' saved to {dest}"))
        except CancelledError:
            self.q.put(("error", "Download cancelled by user."))
        except Exception as exc:  # yt_dlp.utils.DownloadError and anything else
            self.q.put(("error", str(exc)))

    def _progress_hook(self, d):
        if self.cancel_requested.is_set():
            raise CancelledError()
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            pct = (downloaded / total * 100) if total else 0
            self.q.put(("progress", pct, d.get("speed"), d.get("eta")))
        elif d["status"] == "finished":
            self.q.put(("status", "Download finished — merging / post-processing…"))

    # ---------------------------------------------------------- UI updates
    def _poll_queue(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    _, pct, speed, eta = msg
                    self.progress["value"] = pct
                    self.status_var.set(
                        f"Downloading… {pct:5.1f}%  |  {fmt_speed(speed)}  |  ETA {fmt_eta(eta)}"
                    )
                elif kind == "status":
                    self.status_var.set(msg[1])
                    self._log(msg[1])
                elif kind == "done":
                    self._reset_ui()
                    self.progress["value"] = 100
                    self.status_var.set("Done ✔")
                    self._log(msg[1])
                    messagebox.showinfo("Download complete", msg[1])
                elif kind == "error":
                    self._reset_ui()
                    self.status_var.set("Stopped")
                    self._log(f"ERROR: {msg[1]}")
                    hint = ""
                    if "ffmpeg" in msg[1].lower():
                        hint = "\n\nHint: ffmpeg was not found. See README.md for install steps."
                    elif "javascript runtime" in msg[1].lower() or "deno" in msg[1].lower():
                        hint = "\n\nHint: YouTube downloads need a JS runtime (e.g. Deno). See README.md."
                    messagebox.showerror("Download failed", msg[1] + hint)
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _reset_ui(self):
        self.download_btn.config(state="normal")
        self.cancel_btn.config(state="disabled")

    def _log(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("Quit", "A download is in progress. Cancel and quit?"):
                return
            self.cancel_requested.set()
        self.destroy()


if __name__ == "__main__":
    app = VideoDownloaderApp()
    app.mainloop()
