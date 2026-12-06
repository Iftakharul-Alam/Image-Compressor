"""Image Compressor - batch image optimization desktop application."""
from __future__ import annotations
import csv
import io
import os
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageOps, ImageTk, UnidentifiedImageError

SUPPORTED = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}

def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    i = 1
    while True:
        candidate = path.with_name(f'{path.stem}_{i}{path.suffix}')
        if not candidate.exists():
            return candidate
        i += 1

def optimize(source: Path, destination: Path, fmt: str, quality: int, max_width: int, max_height: int, background: str = '#FFFFFF') -> dict:
    """Write optimized image to a new path and return size metrics."""
    with Image.open(source) as original:
        original.load()
        image = ImageOps.exif_transpose(original)
        image = image.copy()
        if max_width > 0 or max_height > 0:
            bound = (max_width or image.width, max_height or image.height)
            image.thumbnail(bound, Image.Resampling.LANCZOS)
        if fmt == 'JPEG':
            if image.mode in ('RGBA', 'LA') or 'transparency' in image.info:
                rgba = image.convert('RGBA')
                bg = Image.new('RGBA', rgba.size, background)
                bg.alpha_composite(rgba)
                image = bg.convert('RGB')
            elif image.mode != 'RGB':
                image = image.convert('RGB')
            image.save(destination, format='JPEG', quality=quality, optimize=True, progressive=True)
        elif fmt == 'WEBP':
            if image.mode not in ('RGB', 'RGBA'):
                image = image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB')
            image.save(destination, format='WEBP', quality=quality, method=6)
        else:
            if image.mode not in ('RGB', 'RGBA', 'L', 'LA', 'P'):
                image = image.convert('RGBA')
            image.save(destination, format='PNG', optimize=True, compress_level=9)
    before, after = source.stat().st_size, destination.stat().st_size
    return {'source': str(source), 'output': str(destination), 'original_bytes': before,
            'output_bytes': after, 'saved_bytes': before-after,
            'reduction_pct': round(100*(before-after)/before, 2) if before else 0,
            'status': 'OK'}

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Image Compressor | Python Automation')
        self.geometry('1120x760')
        self.minsize(850, 600)
        self.configure(bg='#edf3fa')
        self.paths: list[Path] = []
        self.results: list[dict] = []
        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.output_dir = tk.StringVar(value=str(Path.home() / 'Compressed_Images'))
        self.format_var = tk.StringVar(value='JPEG')
        self.quality_var = tk.IntVar(value=78)
        self.width_var = tk.StringVar(value='1920')
        self.height_var = tk.StringVar(value='1080')
        self.background_var = tk.StringVar(value='#FFFFFF')
        self.status_var = tk.StringVar(value='Add images or select a folder to begin.')
        self.stats_var = tk.StringVar(value='0 images selected')
        self.preview_image = None
        self._build()
        self.after(100, self._poll)

    def _build(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Treeview', rowheight=28, font=('Arial', 10))
        style.configure('Treeview.Heading', font=('Arial', 10, 'bold'))
        header = tk.Frame(self, bg='#102e54', height=80)
        header.pack(fill='x')
        tk.Label(header, text='IMAGE COMPRESSOR', bg='#102e54', fg='white', font=('Arial', 22, 'bold')).pack(anchor='w', padx=22, pady=(12, 0))
        tk.Label(header, text='Batch compress, resize, convert and export your images', bg='#102e54', fg='#c9dcf5', font=('Arial', 10)).pack(anchor='w', padx=24)
        actions = tk.Frame(self, bg='#edf3fa')
        actions.pack(fill='x', padx=15, pady=12)
        for label, cmd in [('Add Images', self.add_images), ('Add Folder', self.add_folder), ('Remove Selected', self.remove_selected), ('Clear', self.clear)]:
            ttk.Button(actions, text=label, command=cmd).pack(side='left', padx=(0, 8))
        tk.Label(actions, textvariable=self.stats_var, bg='#edf3fa', fg='#17416c').pack(side='right')
        main = tk.PanedWindow(self, orient='horizontal', bg='#edf3fa', sashwidth=6)
        main.pack(fill='both', expand=True, padx=15)
        left = tk.LabelFrame(main, text='Compression Settings', bg='white', padx=14, pady=12, font=('Arial', 11, 'bold'))
        main.add(left, minsize=240, width=275)
        self._field(left, 'Output format')
        ttk.Combobox(left, textvariable=self.format_var, values=['JPEG', 'PNG', 'WEBP'], state='readonly').pack(fill='x', pady=(0, 14))
        self._field(left, 'Quality (JPEG / WebP)')
        ttk.Scale(left, from_=1, to=100, variable=self.quality_var, orient='horizontal').pack(fill='x')
        tk.Label(left, textvariable=self.quality_var, bg='white').pack(anchor='e', pady=(0, 12))
        self._field(left, 'Max width (0 = unchanged)')
        ttk.Entry(left, textvariable=self.width_var).pack(fill='x', pady=(0, 12))
        self._field(left, 'Max height (0 = unchanged)')
        ttk.Entry(left, textvariable=self.height_var).pack(fill='x', pady=(0, 12))
        self._field(left, 'JPEG background color')
        ttk.Entry(left, textvariable=self.background_var).pack(fill='x', pady=(0, 12))
        self._field(left, 'Output folder')
        ttk.Entry(left, textvariable=self.output_dir).pack(fill='x')
        ttk.Button(left, text='Browse Output Folder', command=self.choose_output).pack(fill='x', pady=(6, 18))
        tk.Label(left, text='PNG compression is lossless; quality slider\ndoes not affect PNG output.', bg='white', fg='#64748b', justify='left', wraplength=225).pack(anchor='w')
        right = tk.Frame(main, bg='#edf3fa')
        main.add(right, minsize=470)
        table_frame = tk.LabelFrame(right, text='Images', bg='white', padx=8, pady=8, font=('Arial', 11, 'bold'))
        table_frame.pack(fill='both', expand=True)
        cols = ('filename', 'size', 'result', 'saving')
        self.tree = ttk.Treeview(table_frame, columns=cols, show='headings', selectmode='extended')
        for col, title, width in [('filename', 'Filename', 260), ('size', 'Original', 95), ('result', 'Compressed', 100), ('saving', 'Reduction', 95)]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=70, stretch=(col=='filename'))
        scroll = ttk.Scrollbar(table_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.tree.bind('<<TreeviewSelect>>', self._show_preview)
        preview = tk.LabelFrame(right, text='Selected Image Preview', bg='white', padx=8, pady=8, font=('Arial', 11, 'bold'))
        preview.pack(fill='x', pady=(10, 0))
        self.preview_label = tk.Label(preview, text='Select an image to preview', bg='white', fg='#64748b', height=10)
        self.preview_label.pack(fill='both')
        footer = tk.Frame(self, bg='#edf3fa')
        footer.pack(fill='x', padx=15, pady=12)
        self.start_button = ttk.Button(footer, text='Compress Images', command=self.start)
        self.start_button.pack(side='left')
        ttk.Button(footer, text='Export CSV Report', command=self.export_csv).pack(side='left', padx=8)
        self.progress = ttk.Progressbar(footer, mode='determinate', length=190)
        self.progress.pack(side='right')
        tk.Label(self, textvariable=self.status_var, bg='#dce9f7', fg='#173c61', anchor='w', padx=15, pady=7).pack(fill='x')

    def _field(self, parent, title):
        tk.Label(parent, text=title, bg='white', fg='#193b62', font=('Arial', 10, 'bold')).pack(anchor='w', pady=(0, 4))

    @staticmethod
    def _size(n):
        for unit in ('B', 'KB', 'MB', 'GB'):
            if abs(n) < 1024:
                return f'{n:.1f} {unit}'
            n /= 1024
        return f'{n:.1f} TB'

    def add_images(self):
        if self.busy: return
        files = filedialog.askopenfilenames(filetypes=[('Images', '*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff'), ('All files', '*.*')])
        self._add_paths(Path(f) for f in files)

    def add_folder(self):
        if self.busy: return
        folder = filedialog.askdirectory()
        if folder:
            self._add_paths(p for p in Path(folder).rglob('*') if p.is_file() and p.suffix.lower() in SUPPORTED)

    def _add_paths(self, candidates):
        known = set(self.paths)
        for path in candidates:
            if path.suffix.lower() in SUPPORTED and path.is_file() and path not in known:
                self.paths.append(path)
                known.add(path)
                self.tree.insert('', 'end', iid=str(path), values=(path.name, self._size(path.stat().st_size), '—', '—'))
        self.stats_var.set(f'{len(self.paths)} images selected')

    def remove_selected(self):
        if self.busy: return
        selected = set(self.tree.selection())
        self.paths = [p for p in self.paths if str(p) not in selected]
        for item in selected: self.tree.delete(item)
        self.stats_var.set(f'{len(self.paths)} images selected')

    def clear(self):
        if self.busy: return
        self.paths.clear(); self.results.clear()
        for item in self.tree.get_children(): self.tree.delete(item)
        self.stats_var.set('0 images selected')
        self.preview_label.configure(image='', text='Select an image to preview')
        self.preview_image = None

    def choose_output(self):
        folder = filedialog.askdirectory()
        if folder: self.output_dir.set(folder)

    def _show_preview(self, _event=None):
        selected = self.tree.selection()
        if not selected: return
        try:
            with Image.open(selected[0]) as original:
                image = ImageOps.exif_transpose(original)
                image.thumbnail((500, 170), Image.Resampling.LANCZOS)
                self.preview_image = ImageTk.PhotoImage(image.copy())
            self.preview_label.configure(image=self.preview_image, text='')
        except Exception as exc:
            self.preview_label.configure(image='', text=f'Preview unavailable: {exc}')

    def start(self):
        if self.busy or not self.paths:
            if not self.paths: messagebox.showinfo('No images', 'Add images before compressing.')
            return
        try:
            width, height = int(self.width_var.get()), int(self.height_var.get())
            if width < 0 or height < 0: raise ValueError('Dimensions cannot be negative')
            quality = int(self.quality_var.get())
            if not 1 <= quality <= 100: raise ValueError('Quality must be between 1 and 100')
            from PIL import ImageColor
            ImageColor.getrgb(self.background_var.get())
            output = Path(self.output_dir.get()).expanduser().resolve()
            if not str(self.output_dir.get()).strip(): raise ValueError('Choose an output folder')
            # Never allow an output path to be identical to a source path.
            output.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            messagebox.showerror('Invalid settings', str(exc)); return
        self.busy = True
        self.start_button.configure(state='disabled')
        self.results.clear()
        self.progress.configure(maximum=len(self.paths), value=0)
        settings = (output, self.format_var.get(), quality, width, height, self.background_var.get())
        threading.Thread(target=self._worker, args=(list(self.paths), settings), daemon=True).start()

    def _worker(self, paths, settings):
        output, fmt, quality, width, height, background = settings
        extension = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}[fmt]
        reserved = set()
        for index, source in enumerate(paths, 1):
            try:
                destination = output / (source.stem + '_compressed' + extension)
                while destination.exists() or destination in reserved or destination.resolve() == source.resolve():
                    destination = unique_path(destination)
                    if destination in reserved:
                        destination = destination.with_name(destination.stem + '_new' + destination.suffix)
                reserved.add(destination)
                result = optimize(source, destination, fmt, quality, width, height, background)
            except Exception as exc:
                result = {'source': str(source), 'output': '', 'original_bytes': source.stat().st_size if source.exists() else 0,
                          'output_bytes': 0, 'saved_bytes': 0, 'reduction_pct': 0, 'status': f'ERROR: {exc}'}
            self.events.put(('result', index, result))
        self.events.put(('done', len(paths)))

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == 'result':
                    _, index, result = event
                    self.results.append(result)
                    src = result['source']
                    if self.tree.exists(src):
                        self.tree.set(src, 'result', self._size(result['output_bytes']) if result['status']=='OK' else 'Error')
                        self.tree.set(src, 'saving', f"{result['reduction_pct']:.1f}%" if result['status']=='OK' else '—')
                    self.progress.configure(value=index)
                    self.status_var.set(f'Processed {index}/{len(self.paths)} images')
                elif event[0] == 'done':
                    self.busy = False
                    self.start_button.configure(state='normal')
                    good = [r for r in self.results if r['status']=='OK']
                    saved = sum(r['saved_bytes'] for r in good)
                    self.status_var.set(f'Completed: {len(good)}/{len(self.results)} images. Net space saved: {self._size(saved)}')
                    messagebox.showinfo('Compression complete', self.status_var.get())
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def export_csv(self):
        if not self.results:
            messagebox.showinfo('No results', 'Compress images first to generate a report.'); return
        path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[('CSV files', '*.csv')])
        if not path: return
        with open(path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['source','output','original_bytes','output_bytes','saved_bytes','reduction_pct','status'])
            writer.writeheader(); writer.writerows(self.results)
        self.status_var.set(f'CSV report exported to {path}')

if __name__ == '__main__':
    App().mainloop()
