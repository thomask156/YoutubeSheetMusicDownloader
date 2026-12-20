# PianoPress

Turn piano sheet music shown in a video into a printable PDF. Paste a YouTube link, import a public playlist, or open a local video. PianoPress looks for paired piano staves, chooses clear frames and lays out the original crops in reading order.

**Best for** videos that show stationary, high-contrast systems and change pages as the music plays. PianoPress needs visible notation. It cannot transcribe a piano performance from audio or falling-note animations.

## Quick start

1. Install [Python 3.12 or 3.13](https://www.python.org/downloads/). For YouTube also install [Node.js 22 or newer](https://nodejs.org/) and make sure `node` is on your PATH.
2. Choose **Code → Download ZIP** on GitHub and extract the folder somewhere writable. You can also clone the repository.
3. On Windows, double-click **PianoPress.cmd**. On macOS or Linux, open a terminal in the extracted folder and run `python3 start.py`.

The launcher creates a local `.venv` and installs dependencies from PyPI on first use. Allow a few minutes and keep the terminal open. The library opens in your browser. If it doesn't, open the local URL printed in the terminal. Press Ctrl+C in the terminal to stop the service.

To update dependencies, run `python3 start.py --update` (Windows: `py -3 start.py --update`). This can help when YouTube changes how videos are served. Some videos require sign-in or are unavailable.

## Make your first score

1. Choose **New score** and paste the URL of a video you have permission to copy, or choose a local file.
2. Start with one frame per second for static pages. Increase the rate for brief passages. If a keyboard or another overlay interferes, limit the search area to the part showing notation.
3. Clear scans save automatically. If a crop looks clipped, blurry or repeated, review the flagged passages. Use **Review and crop even if checks pass** when you want to check every system or edit the title before saving.
4. Open the PDF from your library. Use the video link to check the original, especially page turns, repeated passages, lyrics and small markings.

PianoPress preserves the resolution of the captures and compresses grayscale pixels losslessly. Color is discarded. It does not redraw notes. Scrolling notation, unusual layouts, cuts and watermarks can affect detection. A successful scan does not guarantee every measure was captured.

## Library tools

- **Playlists** process videos in sequence. The queue skips known sources and identical captures, flags possible duplicates and keeps working while you review other scores. Finish pending reviews before closing.
- **Select multiple scores** to download a ZIP or move files to the system trash. Optimized ZIP leaves the originals in place.
- **Sharpen** previews an optional edge adjustment and saves a separate copy. It cannot recover missing notation.
- **Email** creates an email draft or sends PDFs to your own address using Gmail SMTP. Direct sending requires a Google app password. Never use your normal account password.
- **Convert to MusicXML** produces an editable draft using [Audiveris](https://github.com/Audiveris/audiveris). Install it separately and put its executable on PATH, or set `PIANOPRESS_AUDIVERIS` to the full executable path. Install [MuseScore](https://musescore.org/) to edit the result. Set `PIANOPRESS_MUSESCORE` to its executable or associate .musicxml files with it. Check rhythms, notes, lyrics and repeat signs before use.

## Data and privacy

PianoPress serves the interface on 127.0.0.1. Keep the session URL private. The default data directory is `PianoPress` under your home folder. Set `PIANOPRESS_HOME` before starting to choose another directory. Back up the entire data directory to keep scores, source links, exports and playlist history together.

Processing happens locally. YouTube imports contact external services and temporarily download video. Email leaves the machine only when you send it. Use trusted input files and follow the source's terms and applicable permissions.

## Development

Install `requirements.txt` in a virtual environment and run `python app.py`. Run `python -m unittest -v` for the offline smoke test. It generates a synthetic video, scans it, writes a PDF and checks duplicate detection.

Run `python train_edges.py` to regenerate the sharpening model from synthetic strokes. No training images are needed.

The source release was tested on Windows with Python 3.12. macOS and Linux support is experimental. Desktop installers and third-party applications are not included.

## License

[MIT](LICENSE) covers the PianoPress code. Third-party dependencies retain their own licenses. No sheet music or video library is distributed here.
