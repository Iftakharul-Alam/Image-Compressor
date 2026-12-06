# Image Compressor

A Python/Tkinter batch image compressor for JPEG, PNG, WebP, BMP, and TIFF inputs.

## Installation

Requires Python 3.10 or newer with Tkinter available.

```bash
python -m pip install -r requirements.txt
python image_compressor.py
```

## Usage

1. Add images or recursively import a folder.
2. Choose output format (JPEG, PNG, or WebP), quality, and optional maximum dimensions. Set dimensions to 0 to leave that axis unconstrained.
3. Choose a separate output folder and click **Compress Images**.
4. Inspect file sizes in the results table and export a CSV report if desired.

Original files are never overwritten. JPEG and WebP use lossy compression at the selected quality; PNG compression is lossless and its file size may increase when converting from JPEG. Transparency is retained for PNG/WebP and flattened to the selected color for JPEG. File metadata is not intentionally copied.

The interface displays original image previews; comparison statistics are shown in the table. Compression runs on a worker thread to keep the interface responsive. Close the app only after processing finishes.

## Safety and limitations

- The program can produce larger files when changing formats or using high quality.
- Source images stay untouched; output filenames are suffixed to avoid overwrites.
- Extremely large images may require significant RAM.
- Preview the results before deleting any originals.

## GitHub

Repository: `image-compressor-python`

Suggested topics: python, pillow, tkinter, image-compression, batch-processing, automation, desktop-app.
