# -*- coding: utf-8 -*-
"""填充《可行性分析报告》封面分工表（原为待填占位，且分工口径已过时）。"""
import shutil

from docx import Document

PATH = r"D:\课设\智维台\项目可行性分析报告_智维台.docx"

TEAM = [
    ("2420220019", "冯嘉伟", "组长 / 项目负责人", "项目管理、总体架构、检索链路（路由/召回/重排）与集成评审"),
    ("2420160092", "杨文彬", "文档与测评", "接口契约、文档统稿与口径统一、评测体系与测试执行"),
    ("2420160052", "刘文源", "数据与文档入库", "文档上传解析、切片去重、向量入库、数据模型"),
    ("2420160099", "张琎", "前端开发", "对话工作台、会话管理、审批卡片、文档管理页"),
    ("2410310023", "林景煌", "部署与质量", "容器编排、异步任务、测试执行、部署与操作文档"),
]

shutil.copy2(PATH, PATH + ".bak")
doc = Document(PATH)

target = None
for t in doc.tables:
    head = " ".join(c.text.strip() for c in t.rows[0].cells)
    if "学号" in head and "分工" in head:
        target = t
        break

if target is None:
    print("未找到分工表")
else:
    print("表头:", " | ".join(c.text.strip() for c in target.rows[0].cells))
    for i, (sid, name, role, work) in enumerate(TEAM, start=1):
        if i >= len(target.rows):
            break
        cells = target.rows[i].cells
        values = [sid, name, role, work]
        for j, v in enumerate(values):
            if j < len(cells):
                cells[j].text = v
                # 保持原字号
                for p in cells[j].paragraphs:
                    for r in p.runs:
                        r.font.size = None
    doc.save(PATH)

    check = Document(PATH)
    left = sum(1 for t in check.tables for r in t.rows for c in r.cells if "待填" in c.text)
    print("填充后剩余占位:", left)
    for r in target.rows[1:6]:
        print("  ", " | ".join(c.text.strip()[:16] for c in r.cells))
