# -*- coding: utf-8 -*-
"""探测模式：渲染 probe 文档，检测红色标题所在页，写入 toc_*.json。

用法：python detect_toc.py <probe.docx> <heads.json> <toc.json>
"""
import glob
import json
import os
import subprocess
import sys

from PIL import Image

NODE = r"D:\deepSeek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
CLI = (r"D:\deepSeek\resources\app.asar.unpacked\dsh\node_modules"
       r"\@deepseek-ai\libreoffice-kit\lib\cli.js")


def run(probe_docx, heads_json, toc_json, render_dir):
    probe_pdf = probe_docx.replace(".docx", ".pdf")
    if os.path.exists(probe_pdf):
        os.remove(probe_pdf)
    subprocess.run([NODE, CLI, "convert", "--input", probe_docx, "--output", probe_pdf],
                   check=False, capture_output=True, text=True)
    if os.path.isdir(render_dir):
        import shutil
        shutil.rmtree(render_dir)
    subprocess.run([NODE, CLI, "render", "--input", probe_pdf, "--output-dir", render_dir,
                    "--dpi", "100"], check=False, capture_output=True, text=True)

    heads = json.load(open(heads_json, encoding="utf-8"))
    files = sorted(glob.glob(os.path.join(render_dir, "page-*.png")))
    bands = []
    for idx, f in enumerate(files, start=1):
        if idx == 1:
            continue
        im = Image.open(f).convert("RGB")
        w, h = im.size
        px = im.load()
        rows = []
        for y in range(h):
            c = 0
            for x in range(0, min(700, w), 2):
                r, g, b = px[x, y]
                if r > 150 and g < 30 and b < 30:
                    c += 1
            if c >= 3:
                rows.append(y)
        if not rows:
            continue
        cur = [rows[0]]
        for y in rows[1:]:
            if y - cur[-1] <= 6:
                cur.append(y)
            else:
                bands.append((idx, cur[0]))
                cur = [y]
        bands.append((idx, cur[0]))

    if len(heads) != len(bands):
        print("  [警告] 标题 %d 条，红带 %d 条，未写入" % (len(heads), len(bands)))
        return False
    entries = [{"text": h["text"], "level": h["level"], "page": b[0]}
               for h, b in zip(heads, bands)]
    json.dump(entries, open(toc_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("  [OK] %d 条标题 -> %s（末项 p%d）" % (len(entries), os.path.basename(toc_json), entries[-1]["page"]))
    return True


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
