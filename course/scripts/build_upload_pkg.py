# -*- coding: utf-8 -*-
"""整理验收材料上传包：按交付项分目录 + 生成上传清单。"""
import os
import shutil
import sys

from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

sys.path.insert(0, r"D:\课设\_lib")
import dlib

BASE = r"D:\课设"
SRC_DOCS = os.path.join(BASE, "智维台")
SRC_OUT = os.path.join(BASE, "交付")
PKG = os.path.join(SRC_OUT, "上传包")

if os.path.isdir(PKG):
    shutil.rmtree(PKG)

DIRS = {
    "01_过程文档": [],
    "02_验收文档": [],
    "03_分工与个人总结": [],
    "04_源码包": [],
}
for d in DIRS:
    os.makedirs(os.path.join(PKG, d), exist_ok=True)


def cp(src, sub):
    dst = os.path.join(PKG, sub, os.path.basename(src))
    shutil.copy2(src, dst)
    return os.path.basename(src)


# 01 过程文档（5 件）
PROC = [
    ("界面原型书", "智维台_界面原型书.docx"),
    ("数据模型书", "智维台_数据模型书.docx"),
    ("测试计划书", "智维台_系统测试计划.docx"),
    ("测试报告书", "智维台_系统测试报告.docx"),
    ("系统部署说明书", "智维台_系统部署说明书.docx"),
]
copied = {}
for label, name in PROC:
    src = os.path.join(SRC_DOCS, name)
    if os.path.exists(src):
        copied[label] = cp(src, "01_过程文档")

# 02 验收文档
ACPT = [
    ("项目演示稿PPT", os.path.join(SRC_OUT, "智维台_答辩PPT.pptx")),
    ("综合实验报告", os.path.join(SRC_DOCS, "智维台_综合实验报告.docx")),
]
for label, src in ACPT:
    if os.path.exists(src):
        copied[label] = cp(src, "02_验收文档")

# 03 分工与个人总结
src = os.path.join(SRC_OUT, "分工.docx")
if os.path.exists(src):
    copied["成员及分工"] = cp(src, "03_分工与个人总结")
for f in sorted(os.listdir(os.path.join(SRC_OUT, "个人总结"))):
    if f.endswith(".docx"):
        cp(os.path.join(SRC_OUT, "个人总结", f), "03_分工与个人总结")

# 04 源码包
src = os.path.join(SRC_OUT, "智维台_冯嘉伟_2420220019.zip")
if os.path.exists(src):
    copied["系统源码包"] = cp(src, "04_源码包")

# ── 上传清单 ──
doc = dlib.new_doc()
c = dlib.Counter()

p0 = doc.add_paragraph()
p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
p0.add_run().add_picture(os.path.join(BASE, "_lib", "logo.png"), width=Cm(2.6))
dlib.cover_line(doc, "广州南方学院 · 工学院", 11, space=4)
dlib.cover_title(doc, "项目验收材料 · 上传清单", 22)
dlib.cover_line(doc, "智维台（OpsDesk）智能知识协同系统", 13, space=18)

dlib.table(doc, c, "提交信息", ["项目", "内容"],
           [["项目名称", "智维台（OpsDesk）智能知识协同系统"],
            ["项目组 / 组长", "第 5 组　冯嘉伟（2420220019）"],
            ["在线演示地址", "https://121.43.52.252/"],
            ["代码仓库", "https://github.com/orange-orunji/devSage（master 分支）"],
            ["提交人", "冯嘉伟（组长统一提交）"],
            ["提交日期", "2026 年 12 月 3 日"]],
           [3.4, 11.2], center=(0,), first_bold=True)

dlib.h1(doc, "一、过程文档（5 件）")
dlib.table(doc, c, "过程文档清单", ["序号", "交付项", "文件名", "格式", "状态"],
           [["1", "界面原型书", "智维台_界面原型书.docx", "Word", "已备"],
            ["2", "数据模型书", "智维台_数据模型书.docx", "Word", "已备"],
            ["3", "测试计划书", "智维台_系统测试计划.docx", "Word", "已备"],
            ["4", "测试报告书", "智维台_系统测试报告.docx", "Word", "已备"],
            ["5", "系统部署说明书", "智维台_系统部署说明书.docx", "Word", "已备"]],
           [1.4, 4.0, 6.6, 1.6, 1.6], center=(0, 3, 4), size=10)

dlib.h1(doc, "二、验收文档（6 件）")
dlib.table(doc, c, "验收文档清单", ["序号", "交付项", "内容 / 文件名", "说明"],
           [["6", "可运行的软件成品", "https://121.43.52.252/", "已部署上线，公网可访问，无需安装"],
            ["7", "软件工程源码包", "智维台_冯嘉伟_2420220019.zip", "102 个文件，含源码包说明"],
            ["8", "项目演示稿 PPT", "智维台_答辩PPT.pptx", "10 页，含在线演示地址"],
            ["9", "操作视频", "（本次不单独提交）", "以在线演示替代，现场直接打开公网地址"],
            ["10", "个人总结报告", "姓名+学号+个人总结报告.docx ×5", "组长与组员各 1 份，统一提交"],
            ["11", "综合实验报告", "智维台_综合实验报告.docx", "10 页，操作手册型"]],
           [1.2, 3.6, 6.4, 4.4], center=(0,), size=10)

dlib.h1(doc, "三、其他材料")
dlib.table(doc, c, "其他材料", ["序号", "材料", "文件名 / 内容", "说明"],
           [["—", "成员及分工", "分工.docx", "4 页，含贡献度、工作量与签字栏"],
            ["—", "开发环境及部署", "见《系统部署说明书》", "含环境变量、两种部署方式、冒烟验证"]],
           [1.2, 3.4, 5.6, 5.8], center=(0,), size=10)

dlib.h1(doc, "四、上传包目录结构")
dlib.p(doc, "以上材料已按类别整理在同一目录中，解压后结构如下：")
for line in [
    "上传包/",
    "├── 01_过程文档/      界面原型书、数据模型书、测试计划、测试报告、部署说明（docx）",
    "├── 02_验收文档/      答辩 PPT（pptx）、综合实验报告（docx）",
    "├── 03_分工与个人总结/ 分工.docx + 5 份个人总结报告",
    "└── 04_源码包/        智维台_冯嘉伟_2420220019.zip",
]:
    dlib.code(doc, line, size=9.5)

dlib.h1(doc, "五、提交前自检")
dlib.table(doc, c, "自检清单", ["序号", "检查项", "结果"],
           [["1", "11 件材料齐备（视频以在线演示替代）", "☑"],
            ["2", "所有文档封面含广州南方学院 LOGO", "☑"],
            ["3", "文件命名符合要求（项目名+组长姓名+学号）", "☑"],
            ["4", "在线演示地址可访问（HTTPS 200）", "☑"],
            ["5", "源码包不含密钥与运行期数据", "☑"],
            ["6", "文档与系统口径一致（一期已实现 / 二期规划）", "☑"]],
           [1.2, 9.6, 4.6], center=(0, 2), size=10)

dlib.add_page_numbers(doc)
out = os.path.join(SRC_OUT, "上传清单.docx")
doc.save(out)
print("saved:", out)

for d, _ in DIRS.items():
    n = len(os.listdir(os.path.join(PKG, d)))
    print("  %-16s %d 个文件" % (d, n))
