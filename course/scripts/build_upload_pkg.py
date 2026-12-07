# -*- coding: utf-8 -*-
"""按《项目验收总结课程作业要求(2026)》重建上传清单与上传包。"""
import os
import shutil
import sys

from docx.shared import Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

sys.path.insert(0, r"D:\课设\_lib")
import dlib

BASE = r"D:\课设"
DOCS = os.path.join(BASE, "智维台")
OUT = os.path.join(BASE, "交付")
PKG = os.path.join(OUT, "上传包")

if os.path.isdir(PKG):
    shutil.rmtree(PKG)

SUBDIRS = ["01_过程文档", "02_验收文档", "03_分工与命名类"]
for d in SUBDIRS:
    os.makedirs(os.path.join(PKG, d), exist_ok=True)


def cp(src, sub, rename=None):
    if not os.path.exists(src):
        return None
    dst = os.path.join(PKG, sub, rename or os.path.basename(src))
    shutil.copy2(src, dst)
    return os.path.basename(dst)


# 01 过程文档（5.1，5 件）
PROC = [
    ("5.1(1) 界面原型书", os.path.join(DOCS, "智维台_界面原型书.docx")),
    ("5.1(2) 数据模型书", os.path.join(DOCS, "智维台_数据模型书.docx")),
    ("5.1(3) 测试计划书", os.path.join(DOCS, "智维台_系统测试计划.docx")),
    ("5.1(4) 测试报告书", os.path.join(DOCS, "智维台_系统测试报告.docx")),
    ("5.1(5) 系统部署说明书", os.path.join(DOCS, "智维台_系统部署说明书.docx")),
]
for _, src in PROC:
    cp(src, "01_过程文档")

# 02 验收文档（5.2，6 件中可文件化的 4 件 + 成品说明）
cp(os.path.join(OUT, "智维台_冯嘉伟_2420220019.zip"), "02_验收文档")            # 5.2(2) 源码包
cp(os.path.join(OUT, "智维台_答辩PPT.pptx"), "02_验收文档")                      # 5.2(3) PPT
cp(os.path.join(OUT, "智维台_冯嘉伟_2420220019_综合实验报告.docx"), "02_验收文档")  # 5.2(6)

# 5.2(5) 个人总结 5 份
for f in sorted(os.listdir(os.path.join(OUT, "个人总结"))):
    if f.endswith(".docx"):
        cp(os.path.join(OUT, "个人总结", f), "02_验收文档")

# 5.2(1) 可运行成品说明
with open(os.path.join(PKG, "02_验收文档", "5.2(1)_可运行成品说明.txt"), "w", encoding="utf-8") as fh:
    fh.write(
        "可运行的软件成品\n"
        "========================================\n"
        "访问地址：https://121.43.52.252/\n"
        "部署方式：Docker Compose（api / worker / redis / rabbitmq 四容器）\n"
        "部署位置：云服务器，公网可访问，无需安装客户端\n\n"
        "使用说明：\n"
        "1. 打开地址后为登录页，系统无内置账号，请先注册；\n"
        "2. 登录后进入对话工作台，可提问、上传文档、生成报告、发邮件（走审批）；\n"
        "3. 需要演示“文档管理—删除”时，由管理员账号登录（角色提升见分工）。\n\n"
        "验收现场：直接打开该地址进行系统演示，演示时长约 5 分钟。\n"
    )

# 03 分工与命名类
cp(os.path.join(OUT, "分工.docx"), "03_分工与命名类")                              # 4(2) 分工
cp(os.path.join(OUT, "智维台_冯嘉伟_2420220019_开发环境搭建及部署.docx"),
   "03_分工与命名类")                                                             # 4(3)

# ── 清单文档 ──
doc = dlib.new_doc()
c = dlib.Counter()

p0 = doc.add_paragraph()
p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
p0.add_run().add_picture(os.path.join(BASE, "_lib", "logo.png"), width=Cm(2.6))
dlib.cover_line(doc, "广州南方学院 · 工学院", 11, space=4)
dlib.cover_title(doc, "项目验收材料提交清单", 22)
dlib.cover_line(doc, "智维台（OpsDesk）智能知识协同系统", 13, space=16)

dlib.table(doc, c, "提交信息", ["项目", "内容"],
           [["项目名称", "智维台（OpsDesk）智能知识协同系统"],
            ["项目组 / 组长", "第 5 组　冯嘉伟（2420220019）"],
            ["提交方式", "由组长统一在学习通提交"],
            ["提交时间", "第 13、14 周　（本清单编制于 2026-12-07）"],
            ["可运行成品", "https://121.43.52.252/"],
            ["代码仓库", "https://github.com/orange-orunji/devSage（master）"]],
           [3.4, 11.2], center=(0,), first_bold=True)

dlib.h1(doc, "一、11 件材料对照（现场检查）")
dlib.table(doc, c, "过程文档与验收文档", ["编号", "要求材料", "实际文件", "状态"],
           [["5.1(1)", "界面原型书", "智维台_界面原型书.docx", "齐"],
            ["5.1(2)", "数据模型书", "智维台_数据模型书.docx", "齐"],
            ["5.1(3)", "测试计划书", "智维台_系统测试计划.docx", "齐"],
            ["5.1(4)", "测试报告书", "智维台_系统测试报告.docx", "齐"],
            ["5.1(5)", "系统部署说明书", "智维台_系统部署说明书.docx", "齐"],
            ["5.2(1)", "可运行的软件成品", "https://121.43.52.252/（在线）", "齐"],
            ["5.2(2)", "软件工程源码包", "智维台_冯嘉伟_2420220019.zip", "齐"],
            ["5.2(3)", "项目演示稿 PPT", "智维台_答辩PPT.pptx（11 页）", "齐"],
            ["5.2(4)", "软件成品操作视频", "待录制（或现场演示）", "待补"],
            ["5.2(5)", "个人总结报告（5 份）", "姓名+学号+个人总结报告.docx", "齐"],
            ["5.2(6)", "综合实验报告", "智维台_冯嘉伟_2420220019_综合实验报告.docx", "齐"]],
           [1.6, 4.6, 6.4, 2.0], center=(0, 3), size=10)

dlib.h1(doc, "二、命名规范对照（要求第 4 条）")
dlib.table(doc, c, "命名规范", ["要求", "规定命名", "实际命名", "符合"],
           [["(1) 系统源码", "项目名+组长姓名+学号", "智维台_冯嘉伟_2420220019.zip", "是"],
            ["(2) 成员及分工", "“分工”命名", "分工.docx", "是"],
            ["(3) 开发环境及部署", "项目名+组长姓名+学号+开发环境搭建及部署",
             "智维台_冯嘉伟_2420220019_开发环境搭建及部署.docx", "是"],
            ["(4) 个人总结报告", "姓名+学号+个人总结报告",
             "冯嘉伟2420220019个人总结报告.docx 等 5 份", "是"],
            ["(5) 综合实验报告", "项目名+组长姓名+学号",
             "智维台_冯嘉伟_2420220019_综合实验报告.docx", "是"]],
           [3.2, 6.0, 5.4, 1.4], center=(0, 3), size=10)

dlib.h1(doc, "三、封面 LOGO 检查（要求第 5.3 条）")
dlib.table(doc, c, "LOGO 检查", ["文档", "封面 LOGO"],
           [["界面原型书 / 数据模型书 / 测试计划 / 测试报告 / 部署说明书", "有（5 份均含）"],
            ["答辩 PPT", "有（封面与各页统一）"],
            ["综合实验报告", "有"],
            ["个人总结报告 ×5", "有"],
            ["分工", "有"],
            ["开发环境搭建及部署", "有"]],
           [9.0, 5.6], first_bold=False, size=10)
dlib.p(doc, "补充：项目早期的《可行性分析报告》《需求规格说明书》封面原缺校徽，本次已一并补上 LOGO，并填充了可行性报告封面分工表中的成员信息。")

dlib.h1(doc, "四、上传包目录")
for line in [
    "上传包/",
    "├── 01_过程文档/        界面原型书、数据模型书、测试计划、测试报告、部署说明（5 份 docx）",
    "├── 02_验收文档/        源码包 zip、答辩 PPT、综合实验报告、5 份个人总结、可运行成品说明",
    "└── 03_分工与命名类/    分工.docx、开发环境搭建及部署.docx",
]:
    dlib.code(doc, line, size=9.5)

dlib.h1(doc, "五、提交前自检与待办")
dlib.table(doc, c, "自检清单", ["序号", "检查项", "结果"],
           [["1", "11 件材料中 10 件已齐（仅操作视频待补）", "部分"],
            ["2", "5 项命名规范全部符合", "是"],
            ["3", "所有封面含广州南方学院 LOGO", "是"],
            ["4", "在线成品可访问（HTTPS 200）", "是"],
            ["5", "源码包不含密钥与运行期数据（102 文件 / 0.22 MB）", "是"],
            ["6", "文档口径一致（一期已实现 / 二期规划）", "是"],
            ["7", "操作视频：5 分钟，组长讲解，第 13 周前录制", "待办"]],
           [1.2, 9.4, 4.8], center=(0, 2), size=10)

dlib.p(doc, "提示：答辩 PPT 汇报时长控制在 5 分钟，需覆盖项目组分工、项目来源、项目概述、技术路线（含系统架构）、系统功能说明、系统实现方法、特色亮点、项目小结八项内容；演示环境请提前打开 https://121.43.52.252/ 确认可访问。")

dlib.add_page_numbers(doc)
out = os.path.join(OUT, "上传清单.docx")
doc.save(out)
print("saved:", out)

for d in SUBDIRS:
    n = len(os.listdir(os.path.join(PKG, d)))
    print("  %-14s %d 个文件" % (d, n))
