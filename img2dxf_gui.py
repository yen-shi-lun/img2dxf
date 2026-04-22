"""
img2dxf 圖形介面（雙擊執行）
支援拖曳、細節調整、即時預覽。
"""
import os
import sys
import threading
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import numpy as np

import img2dxf


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("圖像 → DXF 轉換器 (img2dxf)")
        self.geometry("880x640")
        self.minsize(720, 520)

        self.image_path = tk.StringVar()
        self.detail = tk.StringVar(value="medium")
        self.scale_mode = tk.StringVar(value="pixel")
        self.scale_value = tk.StringVar(value="1.0")
        self.target_mm = tk.StringVar(value="100")
        self.threshold = tk.StringVar(value="")
        self.invert_mode = tk.StringVar(value="auto")
        self.min_area = tk.StringVar(value="40")
        self.status = tk.StringVar(value="選擇一張圖檔開始")

        self._build_ui()
        self.preview_img_tk = None
        self.result_img_tk = None

    def _build_ui(self):
        # Top: file picker
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="輸入圖檔：").pack(side="left")
        ttk.Entry(top, textvariable=self.image_path).pack(
            side="left", fill="x", expand=True, padx=5)
        ttk.Button(top, text="瀏覽…", command=self._pick_file).pack(side="left")

        # Middle: options (left) + preview (right)
        mid = ttk.Frame(self, padding=(10, 0, 10, 10))
        mid.pack(fill="both", expand=True)

        opts = ttk.LabelFrame(mid, text="參數", padding=10)
        opts.pack(side="left", fill="y")

        ttk.Label(opts, text="細節層級：").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Combobox(opts, textvariable=self.detail, state="readonly",
                     values=list(img2dxf.DETAIL_PRESETS), width=10
                     ).grid(row=0, column=1, sticky="w", pady=3)

        ttk.Label(opts, text="二值化閾值：").grid(row=1, column=0, sticky="w", pady=3)
        tf = ttk.Frame(opts); tf.grid(row=1, column=1, sticky="w", pady=3)
        ttk.Entry(tf, textvariable=self.threshold, width=6).pack(side="left")
        ttk.Label(tf, text="(空白=自動)").pack(side="left")

        ttk.Label(opts, text="前景反轉：").grid(row=2, column=0, sticky="w", pady=3)
        inv = ttk.Frame(opts); inv.grid(row=2, column=1, sticky="w", pady=3)
        for v, t in [("auto", "自動"), ("yes", "反轉"), ("no", "不反轉")]:
            ttk.Radiobutton(inv, text=t, value=v,
                            variable=self.invert_mode).pack(side="left")

        ttk.Label(opts, text="最小雜訊面積：").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(opts, textvariable=self.min_area, width=8).grid(
            row=3, column=1, sticky="w", pady=3)

        ttk.Separator(opts, orient="horizontal").grid(
            row=4, columnspan=2, sticky="ew", pady=8)

        ttk.Label(opts, text="尺寸模式：").grid(row=5, column=0, sticky="w", pady=3)
        sm = ttk.Frame(opts); sm.grid(row=5, column=1, sticky="w", pady=3)
        for v, t in [("pixel", "像素 1:1"),
                     ("scale", "mm/px"),
                     ("height", "指定高度 mm"),
                     ("width", "指定寬度 mm")]:
            ttk.Radiobutton(sm, text=t, value=v,
                            variable=self.scale_mode).pack(anchor="w")

        ttk.Label(opts, text="  mm/px：").grid(row=6, column=0, sticky="w", pady=3)
        ttk.Entry(opts, textvariable=self.scale_value, width=8).grid(
            row=6, column=1, sticky="w")
        ttk.Label(opts, text="  目標 mm：").grid(row=7, column=0, sticky="w", pady=3)
        ttk.Entry(opts, textvariable=self.target_mm, width=8).grid(
            row=7, column=1, sticky="w")

        ttk.Button(opts, text="預覽向量結果",
                   command=self._preview).grid(
            row=8, column=0, columnspan=2, pady=(12, 4), sticky="ew")
        ttk.Button(opts, text="轉換並輸出 DXF",
                   command=self._convert).grid(
            row=9, column=0, columnspan=2, pady=4, sticky="ew")

        # Preview area
        prev = ttk.LabelFrame(mid, text="預覽", padding=6)
        prev.pack(side="right", fill="both", expand=True, padx=(10, 0))
        self.canvas = tk.Canvas(prev, bg="#0b2550", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        # Status bar
        ttk.Label(self, textvariable=self.status, anchor="w",
                  relief="sunken", padding=4).pack(fill="x", side="bottom")

    # -------- actions --------

    def _pick_file(self):
        f = filedialog.askopenfilename(
            title="選擇圖檔",
            filetypes=[("影像檔", "*.png *.jpg *.jpeg *.bmp *.webp *.tiff *.tif"),
                       ("所有檔案", "*.*")])
        if f:
            self.image_path.set(f)
            self._show_source(f)
            self.status.set(f"已載入：{os.path.basename(f)}")

    def _show_source(self, path):
        try:
            pil = Image.open(path)
            self._draw_image_fit(pil)
        except Exception as e:
            self.status.set(f"預覽失敗：{e}")

    def _draw_image_fit(self, pil_img):
        self.update_idletasks()
        cw = max(self.canvas.winfo_width(), 400)
        ch = max(self.canvas.winfo_height(), 400)
        w, h = pil_img.size
        r = min(cw / w, ch / h)
        nw, nh = int(w * r), int(h * r)
        pil_img = pil_img.resize((nw, nh), Image.LANCZOS)
        self.preview_img_tk = ImageTk.PhotoImage(pil_img)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2,
                                 image=self.preview_img_tk, anchor="center")

    def _get_convert_kwargs(self):
        invert = {"auto": None, "yes": True, "no": False}[self.invert_mode.get()]
        th = self.threshold.get().strip()
        threshold = int(th) if th else None
        mode = self.scale_mode.get()
        kwargs = dict(
            detail=self.detail.get(),
            threshold=threshold,
            invert=invert,
            min_area=int(self.min_area.get() or 40),
        )
        if mode == "scale":
            kwargs["scale"] = float(self.scale_value.get())
        elif mode == "height":
            kwargs["target_height_mm"] = float(self.target_mm.get())
        elif mode == "width":
            kwargs["target_width_mm"] = float(self.target_mm.get())
        # mode="pixel" leaves scale=None → write_dxf defaults to 1.0
        return kwargs

    def _preview(self):
        path = self.image_path.get().strip()
        if not path or not os.path.exists(path):
            messagebox.showwarning("缺少輸入", "請先選擇圖檔")
            return
        self.status.set("向量化中…")
        threading.Thread(target=self._do_preview, args=(path,),
                         daemon=True).start()

    def _do_preview(self, path):
        try:
            kwargs = self._get_convert_kwargs()
            curves, shape = img2dxf.image_to_curves(
                path,
                detail=kwargs["detail"],
                threshold=kwargs["threshold"],
                invert=kwargs["invert"],
                min_area=kwargs["min_area"],
            )
            self._render_curves_preview(curves, shape)
            self.status.set(f"向量化完成：{len(curves)} 條曲線")
        except Exception as e:
            traceback.print_exc()
            self.status.set("失敗")
            messagebox.showerror("向量化失敗", str(e))

    def _render_curves_preview(self, curves, shape):
        H, W = shape
        pil = Image.new("RGB", (W, H), (11, 37, 80))
        from PIL import ImageDraw
        draw = ImageDraw.Draw(pil)
        for c in curves:
            pts = [(float(x), float(y)) for x, y in c]
            if len(pts) >= 2:
                if pts[0] != pts[-1]:
                    pts.append(pts[0])
                draw.line(pts, fill=(255, 255, 255), width=2)
        self.after(0, lambda: self._draw_image_fit(pil))

    def _convert(self):
        path = self.image_path.get().strip()
        if not path or not os.path.exists(path):
            messagebox.showwarning("缺少輸入", "請先選擇圖檔")
            return
        out_default = os.path.splitext(path)[0] + ".dxf"
        out = filedialog.asksaveasfilename(
            title="儲存 DXF",
            initialfile=os.path.basename(out_default),
            initialdir=os.path.dirname(out_default),
            defaultextension=".dxf",
            filetypes=[("DXF", "*.dxf")])
        if not out:
            return
        self.status.set("轉換中…")
        threading.Thread(target=self._do_convert, args=(path, out),
                         daemon=True).start()

    def _do_convert(self, path, out):
        try:
            kwargs = self._get_convert_kwargs()
            out, scale, n = img2dxf.convert(path, out, **kwargs)
            self.status.set(
                f"完成：{n} 條曲線 / {scale:.4f} mm/px → {out}")
            messagebox.showinfo("完成",
                f"已輸出：\n{out}\n\n曲線數：{n}\n縮放：{scale:.4f} mm/px")
        except Exception as e:
            traceback.print_exc()
            self.status.set("失敗")
            messagebox.showerror("轉換失敗", str(e))


if __name__ == "__main__":
    App().mainloop()
