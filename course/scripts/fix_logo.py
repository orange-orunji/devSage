# -*- coding: utf-8 -*-
"""为缺 LOGO 的文档补封面校徽（考核要求 5.3）。"""
import os
import shutil

from docx import Document
from docx.shared import Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

LOGO = r"D:\课设\_lib\logo.png"
TARGETS = [
    r"D:\课设\智维台\项目可行性分析报告_智维台.docx",
    r"D:\课设\智维台\软件需求规格说明书_智维台.docx",
]


def has_logo(doc):
    for p in doc.paragraphs[:12]:
        for r in p.runs:
            if "graphicData" in r._element.xml:
                return True
    return False


for path in TARGETS:
    if not os.path.exists(path):
        print("跳过（不存在）:", path)
        continue
    doc = Document(path)
    if has_logo(doc):
        print("已有 LOGO，跳过:", os.path.basename(path))
        continue

    shutil.copy2(path, path + ".bak")
    first = doc.paragraphs[0]
    para = first.insert_paragraph_before()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.add_run().add_picture(LOGO, width=Cm(2.6))
    doc.save(path)

    check = Document(path)
    print("%-34s 补 LOGO 结果: %s" % (os.path.basename(path), "成功" if has_logo(check) else "失败"))
