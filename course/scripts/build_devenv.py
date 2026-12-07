# -*- coding: utf-8 -*-
"""《开发环境搭建及部署》——对应考核要求 4(3)：项目名+组长姓名+学号+开发环境搭建及部署。"""
import os
import sys

from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

sys.path.insert(0, r"D:\课设\_lib")
import dlib

BASE = r"D:\课设"
OUT = os.path.join(BASE, "交付", "智维台_冯嘉伟_2420220019_开发环境搭建及部署.docx")

doc = dlib.new_doc()
c = dlib.Counter()

p0 = doc.add_paragraph()
p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
p0.add_run().add_picture(os.path.join(BASE, "_lib", "logo.png"), width=Cm(2.8))
dlib.cover_line(doc, "广州南方学院 · 工学院", 12, space=4)
dlib.cover_title(doc, "开发环境搭建及部署", 22)
dlib.cover_line(doc, "智维台（OpsDesk）智能知识协同系统", 14, space=12)
dlib.cover_line(doc, "版本 1.0.0", 12, space=16)
dlib.table(doc, c, "文档信息", ["项目", "内容"],
           [["文档名称", "开发环境搭建及部署"],
            ["项目名称", "智维台（OpsDesk）智能知识协同系统"],
            ["项目组", "第 5 组　组长：冯嘉伟（2420220019）"],
            ["编写", "林景煌（2410310023）　复核：冯嘉伟"],
            ["适用对象", "开发、测试、部署与验收人员"],
            ["日期", "2026 年 12 月 7 日"]],
           [3.2, 11.4], center=(0,), first_bold=True)

dlib.h1(doc, "1  概述")
dlib.p(doc, "本文说明智维台的开发环境、依赖安装、环境变量配置与两种部署方式（本机进程、Docker Compose），并给出部署后的验证清单与常见故障处置。阅读后应能在一台干净机器上把系统跑起来，并通过首页与健康检查。")
dlib.p(doc, "系统为前后端一体的 B/S 应用：后端 FastAPI 提供接口并托管前端构建产物，文档解析由独立 worker 进程消费消息队列完成，向量库与关系库均为本地文件型存储。")

dlib.h1(doc, "2  硬件与操作系统")
dlib.table(doc, c, "硬件与环境要求", ["项目", "最低", "推荐", "说明"],
           [["CPU", "2 核", "4 核", "向量化与重排为 CPU 密集型"],
            ["内存", "4 GB", "8 GB 以上", "重排模型加载约需 1.2 GB"],
            ["磁盘", "10 GB", "20 GB 以上", "预留模型与向量库空间"],
            ["操作系统", "Windows 10 / Ubuntu 20.04", "Windows 11 / Ubuntu 22.04", "两者均已验证"],
            ["网络", "可访问模型 API", "—", "对话与向量化均调用外部 API"]],
           [2.6, 4.0, 4.2, 4.6], center=(0,), first_bold=True)

dlib.h1(doc, "3  软件版本")
dlib.table(doc, c, "软件版本清单", ["软件", "版本", "用途", "是否必需"],
           [["Python", "3.11（镜像基线）", "后端运行环境", "必需"],
            ["Node.js", "22（镜像基线）", "前端构建", "仅构建前端时必需"],
            ["Docker / Compose", "24 以上 / v2", "容器化部署", "二选一"],
            ["Redis", "7", "缓存与临时文件", "推荐"],
            ["RabbitMQ", "3（含 management）", "文档解析异步队列", "推荐"],
            ["Git", "2.30+", "拉取代码", "必需"],
            ["Chrome / Edge", "100+", "浏览器访问", "必需"]],
           [3.6, 4.4, 4.0, 3.4], center=(0,), first_bold=True)
dlib.p(doc, "说明：Python 与 Node 的版本以 Dockerfile 三阶段构建所用的基线为准（python:3.11-slim、node:22-alpine）。本机开发使用更高版本亦可运行，但复现问题建议与镜像保持一致。")

dlib.h1(doc, "4  依赖安装")
dlib.h2(doc, "4.1  后端依赖")
dlib.code(doc, "cd RAG_Personal\npython -m venv .venv\n.venv\\Scripts\\activate          # Windows\npip install -r requirements.txt")
dlib.p(doc, "requirements.txt 采用 ~= 锁定次版本（如 fastapi~=0.139.0），避免 LangChain 生态跨次版本破坏性变更；需要完全可复现时可执行 pip freeze > requirements.lock。")
dlib.h2(doc, "4.2  前端依赖与构建")
dlib.code(doc, "cd frontend\nnpm install\nnpm run build        # 产物在 dist/，由 FastAPI 托管")
dlib.h2(doc, "4.3  重排模型")
dlib.p(doc, "重排使用本地 BGE 模型（bge-reranker-base）。容器部署时以只读卷方式挂载 ./models/bge-reranker-base；本机开发时放在项目 models/ 目录下即可。缺失时重排会退化为按 RRF 融合分数排序，效果下降但不报错。")

dlib.h1(doc, "5  环境变量")
dlib.p(doc, "复制 .env.example 为 .env 后填写。变量分三组：模型服务、基础设施、可选功能。")
dlib.table(doc, c, "环境变量说明", ["变量", "必填", "示例", "说明"],
           [["SILICON_API_KEY", "是", "sk-xxxx", "对话模型密钥"],
            ["SILICON_BASE_URL", "是", "https://api.deepseek.com", "对话模型服务地址"],
            ["SILICON_MODEL", "是", "deepseek-chat", "对话模型名称"],
            ["EMBEDDING_API_KEY", "是", "xxxx", "向量模型密钥"],
            ["EMBEDDING_BASE_URL", "是", "https://open.bigmodel.cn/api/paas/v4", "向量模型地址"],
            ["EMBEDDING_MODEL", "是", "embedding-3", "向量模型名称"],
            ["JWT_SECRET", "否", "随机长字符串", "未配置时用演示密钥，生产必须配置"],
            ["REDIS_HOST / PORT", "否", "127.0.0.1 / 6379", "缓存与临时文件"],
            ["RABBITMQ_HOST / PORT", "否", "127.0.0.1 / 5672", "文档解析队列"],
            ["SMTP_*", "否", "smtp.qq.com / 587", "邮件发送功能"],
            ["BOCHA_API_KEY", "否", "—", "联网搜索（无则跳过联网兜底）"]],
           [4.8, 1.2, 4.4, 4.2], center=(0, 1), first_bold=True)
dlib.p(doc, "注意：更换 EMBEDDING 供应商或模型等于更换向量空间，必须全量重建知识库（python -m app.rebuild_kb），否则检索结果会完全错乱。")

dlib.h1(doc, "6  本机启动（开发模式）")
dlib.p(doc, "需要两个进程：api 负责接口与页面，worker 负责文档解析入库。")
dlib.code(doc, "# 进程一：接口与页面（默认 8000 端口，本项目演示用 9000）\n.venv\\Scripts\\python.exe -m uvicorn main:app --host 127.0.0.1 --port 9000\n\n# 进程二：文档解析 worker\n.venv\\Scripts\\python.exe -m app.worker")
dlib.p(doc, "访问 http://127.0.0.1:9000 。系统无内置账号，首次使用需注册；需要删除知识库文档时执行 python -m app.make_admin <用户名> 提升角色。")

dlib.h1(doc, "7  服务器部署（Docker Compose）")
dlib.h2(doc, "7.1  构建与启动")
dlib.code(doc, "docker compose build\ndocker compose up -d\ndocker compose ps          # 四个容器均应为 running/healthy")
dlib.h2(doc, "7.2  容器与端口")
dlib.table(doc, c, "容器编排", ["服务", "镜像", "端口映射", "职责"],
           [["api", "本地构建（三阶段）", "127.0.0.1:8001 → 8000", "接口 + 前端页面"],
            ["worker", "本地构建", "无", "消费队列，解析入库"],
            ["redis", "redis:7-alpine", "6379", "缓存与临时文件"],
            ["rabbitmq", "rabbitmq:3-management-alpine", "5672 / 15672", "异步任务队列"]],
           [2.6, 5.0, 4.4, 3.4], center=(0,), first_bold=True)
dlib.h2(doc, "7.3  编排要点")
dlib.p(doc, "· 启动顺序：worker 与 api 通过 depends_on 依赖 redis、rabbitmq，并用 healthcheck 等待其就绪，避免“容器起了但服务没通”；")
dlib.p(doc, "· 服务发现：容器内用服务名互访（REDIS_HOST=redis），无需写 IP；")
dlib.p(doc, "· 数据持久化：redis_data、rabbit_data、app_data 三个卷，重启不丢数据；")
dlib.p(doc, "· 故障自愈：restart: unless-stopped，异常退出自动拉起；")
dlib.p(doc, "· 初始化：挂载 ./models/bge-reranker-base 为只读卷，镜像内不含模型。")

dlib.h1(doc, "8  部署后验证")
dlib.table(doc, c, "验证清单", ["序号", "验证项", "操作", "预期结果"],
           [["1", "服务健康", "GET /health", "返回 ok"],
            ["2", "首页可访问", "浏览器打开根路径", "显示登录页，标题“智维台 · OpsDesk”"],
            ["3", "注册登录", "注册新账号并登录", "进入工作台"],
            ["4", "上传入库", "上传一个 txt/md", "返回 202 与 task_id，统计数 +1"],
            ["5", "检索问答", "提问知识库内的问题", "流式回答，末尾有引用来源"],
            ["6", "报告生成", "“生成一份本周周报”", "产出 Markdown 并可下载"],
            ["7", "邮件审批", "“发一封邮件给…”，确认", "弹出审批卡片，确认后发送"],
            ["8", "文档管理", "管理员打开文档管理页", "指标卡有数据，可删除"]],
           [1.2, 3.0, 5.6, 5.0], center=(0,), first_bold=True)

dlib.h1(doc, "9  常见故障处置")
dlib.table(doc, c, "故障与处置", ["现象", "原因", "处置"],
           [["上传返回 500，日志提示 RabbitMQ 未连接", "队列未启动或端口/密码不符", "启动 rabbitmq 容器；核对 .env 中 host/port/user/password/vhost 五项"],
            ["上传成功但统计不变", "worker 未运行", "docker compose logs worker 查看报错；确认 worker 容器在跑"],
            ["检索结果与预期无关", "更换过 embedding 模型未重建库", "执行 python -m app.rebuild_kb"],
            ["登录 400 或 401 混乱", "旧版本状态码不统一（已知缺陷 D-04）", "确认使用最新镜像；按 401 未认证处理"],
            ["页面空白", "前端未构建", "npm run build 后重启 api"],
            ["首字很慢（>10 s）", "HyDE 与重排串行、缓存未命中", "确认 HYDE_MODE=auto，Redis 正常"],
            ["端口被占用", "本机已有服务", "改用 --port 9001 或停止占用进程"]],
           [5.2, 4.6, 5.0], first_bold=True)

dlib.h1(doc, "10  目录与端口速查")
dlib.code(doc, "app/                 后端源码（api / services / agent / utils）\nfrontend/            前端源码（Vue3 + Vite）\napp/data/uploads/    上传原件\napp/data/storage/chroma_db/   向量库\napp/data/chat_history/        会话消息（按用户分目录）\napp/data/checkpoints.db       会话状态与审批中断点\napp/app.db                    关系库（users 表）\n\n本机：api 9000 / redis 6379 / rabbitmq 5672、15672\n容器：api 8001 → 8000 / redis 6379 / rabbitmq 5673、15673（按 compose 实际映射）")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
doc.save(OUT)
print("saved:", OUT, "tables", len(doc.tables))
