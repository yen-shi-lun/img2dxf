"""
img2dxf — 圖像檔 (PNG/JPG/BMP...) → DXF 向量檔
純演算法管線（無 AI）：cv2 + potrace + ezdxf

用法：
  命令列：
    python img2dxf.py input.png
    python img2dxf.py input.png -o out.dxf --height-mm 380
    python img2dxf.py logo.jpg --invert --detail high
    python img2dxf.py scan.png --threshold 128 --scale 0.5

  GUI（雙擊 img2dxf_gui.py）
"""
import argparse
import os
import sys
import numpy as np
import cv2
import potrace
import ezdxf
from ezdxf import units


# ---------------- I/O helpers (CJK path safe) ----------------

def imread_any(path):
    """讀圖，支援中文路徑。"""
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise IOError(f"無法讀取圖檔：{path}")
    return img


# ---------------- 預處理 ----------------

def to_binary_mask(img, threshold=None, invert=None):
    """彩/灰階圖 → 二值前景遮罩。
    - threshold=None: 自動 Otsu
    - invert=None:    自動判斷 (看邊緣多數色)，True/False 可手動覆蓋
    """
    if img.ndim == 3:
        if img.shape[2] == 4:  # RGBA
            bgr = img[:, :, :3]
            alpha = img[:, :, 3]
        else:
            bgr = img
            alpha = None
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        # 如果有 alpha channel，把透明區當成背景
        if alpha is not None:
            gray = np.where(alpha > 10, gray, 255).astype(np.uint8)
    else:
        gray = img

    if threshold is None:
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        _, binary = cv2.threshold(gray, int(threshold), 255, cv2.THRESH_BINARY)

    # 判斷前景/背景：檢查邊緣像素，如果邊緣多數是白 → 線稿是深色 → 要反轉
    if invert is None:
        h, w = binary.shape
        border = np.concatenate([
            binary[0, :], binary[-1, :], binary[:, 0], binary[:, -1]
        ])
        invert = border.mean() > 127  # 邊緣偏白 → 背景白 → 反轉讓線稿變白
    if invert:
        binary = 255 - binary

    return (binary > 0).astype(np.uint8)


def clean_components(mask, min_area=40, drop_thin_long=True):
    """移除小雜訊 (小文字、點) 與過細長條 (尺寸線)。"""
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    out = np.zeros_like(mask)
    for i in range(1, num):
        x, y, w, h, area = stats[i]
        if area < min_area:
            continue
        if drop_thin_long:
            longdim = max(w, h)
            shortdim = max(1, min(w, h))
            if longdim > 150 and shortdim <= 3:
                continue
        out[labels == i] = 1
    return out


# ---------------- Potrace 向量化 ----------------

DETAIL_PRESETS = {
    "low":    dict(turdsize=80, alphamax=1.5, opttolerance=0.6),
    "medium": dict(turdsize=40, alphamax=1.3, opttolerance=0.3),
    "high":   dict(turdsize=15, alphamax=1.15, opttolerance=0.15),
    "max":    dict(turdsize=3,  alphamax=1.0, opttolerance=0.05),
}


def trace_bitmap(mask, detail="medium"):
    """跑 potrace，回傳 potrace.Path 物件。"""
    preset = DETAIL_PRESETS.get(detail, DETAIL_PRESETS["medium"])
    bmp = potrace.Bitmap(mask.astype(bool))
    return bmp.trace(**preset)


def curve_to_points(curve, samples_per_seg=10):
    """Potrace Curve → 取樣點序列 (每段 Bezier 多點採樣)。"""
    pts = [(curve.start_point.x, curve.start_point.y)]
    current = curve.start_point
    for seg in curve:
        if seg.is_corner:
            pts.append((seg.c.x, seg.c.y))
            pts.append((seg.end_point.x, seg.end_point.y))
        else:
            p0 = np.array([current.x, current.y])
            p1 = np.array([seg.c1.x, seg.c1.y])
            p2 = np.array([seg.c2.x, seg.c2.y])
            p3 = np.array([seg.end_point.x, seg.end_point.y])
            for i in range(1, samples_per_seg + 1):
                t = i / samples_per_seg
                mt = 1 - t
                p = (mt**3)*p0 + 3*(mt**2)*t*p1 + 3*mt*(t**2)*p2 + (t**3)*p3
                pts.append((p[0], p[1]))
        current = seg.end_point
    return pts


# ---------------- 主流程 ----------------

def image_to_curves(image_path, detail="medium",
                    threshold=None, invert=None,
                    min_area=40, pad=8):
    """回傳 list of (N,2) arrays，像素座標系（原點左上，y 向下）。"""
    img = imread_any(image_path)
    mask = to_binary_mask(img, threshold=threshold, invert=invert)
    mask = clean_components(mask, min_area=min_area)
    padded = np.pad(mask, pad, constant_values=0)
    path = trace_bitmap(padded, detail=detail)
    H, W = padded.shape
    curves = []
    for curve in path:
        pts = curve_to_points(curve, samples_per_seg=10)
        arr = np.array(pts, dtype=np.float32)
        xmn, ymn = arr.min(axis=0)
        xmx, ymx = arr.max(axis=0)
        # 丟掉 potrace 自動產生的整張圖外框
        if xmn <= 1 and ymn <= 1 and xmx >= W - 1 and ymx >= H - 1:
            continue
        arr -= pad
        curves.append(arr)
    return curves, mask.shape  # shape = 原始 (H, W) in px


def write_dxf(curves, image_shape, output_path,
              scale=None, target_height_mm=None, target_width_mm=None,
              flip_y=True, layer_name="TRACE"):
    """把 curves 寫入 DXF。scale=mm/px；或指定目標高/寬 mm 自動算。"""
    H_px, W_px = image_shape
    if scale is None:
        if target_height_mm:
            scale = target_height_mm / H_px
        elif target_width_mm:
            scale = target_width_mm / W_px
        else:
            scale = 1.0  # 保持像素尺度

    doc = ezdxf.new("R2010", setup=True)
    doc.units = units.MM
    doc.layers.add(name=layer_name, color=7)
    msp = doc.modelspace()

    for c in curves:
        xs = c[:, 0] * scale
        ys = c[:, 1] * scale
        if flip_y:
            ys = H_px * scale - ys
        pts = list(zip(xs.tolist(), ys.tolist()))
        if len(pts) < 4:
            continue
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        try:
            msp.add_spline(fit_points=pts, dxfattribs={"layer": layer_name})
        except Exception:
            msp.add_lwpolyline(pts, format="xy", close=True,
                               dxfattribs={"layer": layer_name})
    doc.saveas(output_path)
    return output_path, scale


def convert(image_path, output_path=None, **kwargs):
    """單一呼叫入口。回傳 (輸出路徑, mm/px scale, 曲線數)。"""
    if output_path is None:
        root, _ = os.path.splitext(image_path)
        output_path = root + ".dxf"

    detail = kwargs.pop("detail", "medium")
    threshold = kwargs.pop("threshold", None)
    invert = kwargs.pop("invert", None)
    min_area = kwargs.pop("min_area", 40)

    curves, shape = image_to_curves(
        image_path, detail=detail, threshold=threshold,
        invert=invert, min_area=min_area,
    )
    out, scale = write_dxf(curves, shape, output_path, **kwargs)
    return out, scale, len(curves)


# ---------------- CLI ----------------

def main():
    p = argparse.ArgumentParser(
        description="圖像檔 → DXF 向量檔 (純演算法，無 AI)",
    )
    p.add_argument("input", help="輸入圖像 (png/jpg/bmp/webp/tiff...)")
    p.add_argument("-o", "--output", help="輸出 DXF 路徑 (預設同名 .dxf)")
    p.add_argument("--detail", choices=list(DETAIL_PRESETS),
                   default="medium", help="細節層級 (預設 medium)")
    p.add_argument("--threshold", type=int,
                   help="二值化閾值 0-255 (不指定則自動 Otsu)")
    p.add_argument("--invert", action="store_true",
                   help="強制反轉前景/背景")
    p.add_argument("--no-invert", action="store_true",
                   help="強制不反轉")
    p.add_argument("--min-area", type=int, default=40,
                   help="最小區塊像素面積 (去除雜訊文字) 預設 40")
    p.add_argument("--scale", type=float,
                   help="mm/px 縮放比 (例: 0.5)")
    p.add_argument("--height-mm", type=float,
                   help="目標總高度 mm (自動算 scale)")
    p.add_argument("--width-mm", type=float,
                   help="目標總寬度 mm (自動算 scale)")
    args = p.parse_args()

    invert = None
    if args.invert:
        invert = True
    elif args.no_invert:
        invert = False

    out, scale, n = convert(
        args.input,
        output_path=args.output,
        detail=args.detail,
        threshold=args.threshold,
        invert=invert,
        min_area=args.min_area,
        scale=args.scale,
        target_height_mm=args.height_mm,
        target_width_mm=args.width_mm,
    )
    print(f"[OK] 輸出：{out}")
    print(f"     曲線數：{n} 條")
    print(f"     縮放：{scale:.4f} mm/px")


if __name__ == "__main__":
    main()
