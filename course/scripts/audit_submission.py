# -*- coding: utf-8 -*-
"""按《项目验收总结课程作业要求(2026)》审计现有交付材料。"""
import glob
import os
import zipfile

from docx import Document

DOCS = r"D:\课设\智维台"
OUT = r"D:\课设\交付"

# 11 件要求（5.1 + 5.2）
REQ = [
    ("5.1-1", "界面原型书", DOCS + "智维台_界面原型书.docx"),
    ("5.1-2", "数据模型书", DOCS + "智维台_数据模型书.docx"),
    ("5.1-3", "测试计划书", DOCS + "智维台_系统测试计划.docx"),
    ("5.1-4", "测试报告书", DOCS + "智维台_系统测试报告.docx"),
    ("5.1-5", "系统部署说明书", DOCS + "智维台_系统部署说明书.docx"),
    ("5.2-2", "软件工程源码包", os.path.join(OUT, "智维台_冯嘉伟_2420220019.zip")),
    ("5.2-3", "项目演示稿 PPT", os.path.join(OUT, "智维台_答辩PPT.pptx")),
    ("5.2-4", "软件成品操作视频", os.path.join(OUT, "操作视频.mp4")),
    ("5.2-6", "综合实验报告", os.path.join(DOCS, "智维台_综合实验报告.docx")),
    ("其他", "成员及分工", os.path.join(OUT, "分工.docx")),
    ("其他", "开发环境搭建及部署",
     os.path.join(OUT, "智维台_冯嘉伟_2420220019_开发环境搭建及部署.docx")),
]


def has_logo(path):
    """封面是否含图片（LOGO）。"""
    try:
        d = Document(path)
        for p in d.paragraphs[:12]:
            for r in p.runs:
                xml = r._element.xml
                if "graphicData" in xml or "pic:pic" in xml:
                    return True
        return False
    except Exception as e:
        return "ERR:%s" % e


print("%-8s %-18s %-6s %-6s %-6s" % ("编号", "材料", "存在", "LOGO", "页数"))
print("-" * 60)
for code, name, path in REQ:
    exists = os.path.exists(path)
    logo = "-"
    if exists and path.endswith(".docx"):
        v = has_logo(path)
        logo = "有" if v is True else ("无" if v is False else "?")
    print("%-8s %-18s %-6s %-6s" % (code, name, "有" if exists else "缺", logo))

# 个人总结 5 份
print("\n个人总结报告（5.2-5）：")
for f in sorted(glob.glob(os.path.join(OUT, "个人总结", "*.docx"))):
    v = has_logo(f)
    print("  %-40s LOGO=%s" % (os.path.basename(f), "有" if v is True else ("无" if v is False else v)))

# 全文文档 LOGO 检查（智维台目录）
print("\n智维台目录全部 docx 的封面 LOGO：")
for f in sorted(glob.glob(os.path.join(DOCS, "*.docx"))):
    v = has_logo(f)
    print("  %-40s %s" % (os.path.basename(f), "有" if v is True else ("无" if v is False else v)))

# 源码包内容抽查
z = os.path.join(OUT, "智维台_冯嘉伟_2420220019.zip")
if os.path.exists(z):
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
    print("\n源码包：%d 个条目，%.2f MB" % (len(names), os.path.getsize(z) / 1024 / 1024))
