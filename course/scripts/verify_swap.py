# -*- coding: utf-8 -*-
"""复验：全部产物里是否还有旧的分工表述。"""
import glob
import os

from docx import Document
from pptx import Presentation

BAD = [
    "检索链路、意图路由与评测",
    "检索与生成，路由、召回、重排",
    "总体架构 / 接口 / 文档",
    "需求与架构设计、接口定义、文档统稿",
    "组长 · 总体架构/接口/文档统稿",
]


def text_of(p):
    if p.endswith(".pptx"):
        prs = Presentation(p)
        return "\n".join(sh.text_frame.text for s in prs.slides
                         for sh in s.shapes if sh.has_text_frame)
    d = Document(p)
    out = [x.text for x in d.paragraphs]
    for t in d.tables:
        for r in t.rows:
            for c in r.cells:
                out.append(c.text)
    return "\n".join(out)


files = (glob.glob(r"D:\课设\智维台\*.docx")
         + glob.glob(r"D:\课设\交付\*.docx")
         + glob.glob(r"D:\课设\交付\*.pptx")
         + glob.glob(r"D:\课设\交付\个人总结\*.docx"))

hits = []
for f in files:
    if os.path.basename(f).startswith("_srs"):
        continue
    t = text_of(f)
    for b in BAD:
        if b in t:
            hits.append((os.path.basename(f), b))

print("检查文件数:", len(files))
print("残留旧表述:", hits if hits else "none")

# 新表述抽查
checks = {
    "分工.docx": ["总体架构 / 路由 / 混合召回 / 重排", "文档统稿 / 接口 / 测评"],
    "智维台_答辩PPT.pptx": ["总体架构/路由/混合召回/重排", "文档统稿：接口契约"],
    "冯嘉伟2420220019个人总结报告.docx": ["检索路由、混合召回与重排"],
    "杨文彬2420160092个人总结报告.docx": ["文档统稿、接口定义与测评"],
}
for name, keys in checks.items():
    for f in files:
        if os.path.basename(f) == name:
            t = text_of(f)
            print("%-34s %s" % (name, " | ".join("%s=%s" % (k[:12], k in t) for k in keys)))
