# img2dxf

圖像檔（PNG / JPG / BMP / WEBP / TIFF）→ DXF 向量檔轉換工具。

**純演算法實作，無 AI。** 底層用的是 Adobe Illustrator「Image Trace」功能同款的 potrace 演算法（Peter Selinger, 1999）。

## 功能

- 支援所有常見點陣圖格式
- 中文路徑相容（Windows CJK 檔名 OK）
- 自動判斷深底/淺底（可手動覆寫）
- Otsu 自動二值化（可指定閾值）
- 自動過濾文字雜訊與尺寸線
- 四段細節等級：low / medium / high / max
- 四種輸出尺寸：像素 / mm·px⁻¹ / 指定高 mm / 指定寬 mm

## 安裝

```bash
pip install -r requirements.txt
```

需要 Python 3.9+。

## 使用

### GUI（最簡單）

Windows 使用者：雙擊 `啟動img2dxf.bat`

其他平台：
```bash
python img2dxf_gui.py
```

### CLI

```bash
# 最簡：同名 .dxf 輸出
python img2dxf.py input.png

# 指定目標高度 380mm
python img2dxf.py logo.png --height-mm 380

# 高細節模式
python img2dxf.py scan.jpg --detail high

# 深底白字強制反轉
python img2dxf.py dark_bg.png --invert

# 過濾更多雜訊
python img2dxf.py noisy.png --min-area 200

# 手動二值化閾值
python img2dxf.py art.png --threshold 128
```

完整參數：`python img2dxf.py -h`

### 當成 Python 模組

```python
import img2dxf

out, scale, n = img2dxf.convert(
    "logo.png",
    "logo.dxf",
    detail="high",
    target_height_mm=380,
)
print(f"輸出 {out}，{n} 條曲線，{scale:.4f} mm/px")
```

## 管線

1. **OpenCV** — 灰階 + Otsu 二值化 + Connected Component 清理
2. **potrace** — Bitmap → Bezier 曲線追跡
3. **ezdxf** — Bezier 取樣 → DXF SPLINE 實體

## 授權

MIT
