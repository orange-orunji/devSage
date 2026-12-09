"""项目代码与归档指南。命令行和聊天工具共享只读查询。"""

import argparse
import ast
from functools import lru_cache
from importlib.util import resolve_name
from pathlib import Path, PurePosixPath
import re


ROOT = Path(__file__).resolve().parents[2]
# 只索引产品源码和开发脚本，不接受用户提供的任意磁盘路径。
_SOURCE_PATTERNS = (
    "main.py", "app/*.py", "app/agent/*.py", "app/api/*.py", "app/config/*.py",
    "app/services/*.py", "app/services/tools/*.py", "app/schemas/*.py", "app/utils/*.py",
    "scripts/*.py", "tests/*.py", "frontend/src/**/*.vue", "frontend/src/**/*.js",
)
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_JS_EXPORT = re.compile(r"^\s*export\s+(?:async\s+)?(?:function|class|const|let)\s+(\w+)", re.M)
_JS_IMPORT = re.compile(r"^\s*import\s+(?:[^'\x22;]+?\s+from\s+)?['\x22]([.][^'\x22\n]+)['\x22]", re.M)


def project_guide_intent(question: str) -> str:
    """识别代码用途与项目材料放置问题，供图路由和缓存共用。"""
    if re.search(r"(?:按|查|搜索|根据|按照)(?:一下)?(?:知识库|文档)(?:中|里|内容|的规定)", question):
        return ""
    if re.search(r"(?:归档|存放|保存|放|存)(?:到|在|进|入)?哪|(?:归档|存放|保存到|放到|放入|该放).{0,10}(?:目录|路径|位置|文件夹)|(?:怎么|如何|帮我|建议).{0,8}归档|归档建议", question):
        return "archive"
    if re.search(r"(?:代码|函数|模块|组件|脚本|类|接口).{0,24}(?:用途|作用|用处|做什么|干什么|有什么用|哪里用|谁在用|谁调用|怎么用)|(?:用途|作用|谁调用|谁在用|解释|分析|检查).{0,24}(?:代码|函数|模块|组件|脚本)", question):
        return "code"
    if re.search(r"[\w./\\-]+\.(?:py|vue|js)\b|[A-Za-z_]\w*::\w+", question, re.I) and re.search(
        r"用途|作用|负责|做什么|干什么|有什么用|用来|调用|谁用|解释|分析|检查|哪里用|怎么用", question
    ):
        return "code"
    if re.search(r"有什么用|做什么|谁调用|谁在用|作用|用途|用来做", question):
        names = set(re.findall(r"[A-Za-z_]\w*", question, re.ASCII))
        if names:
            for path in _source_files():
                try:
                    if path.stem in names or names.intersection(_read(path)[2]):
                        return "code"
                except (OSError, UnicodeError, SyntaxError):
                    continue
    return ""


def _source_files():
    return sorted({p for pattern in _SOURCE_PATTERNS for p in ROOT.glob(pattern)
                   if p.is_file() and p.resolve() == p and p.stat().st_size <= 1_000_000})


@lru_cache(maxsize=192)
def _parse(path, modified_ns, size):
    # 以文件版本为缓存键，代码变更后下一次提问重新解析。
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix != ".py":
        return text, None, {m[1]: text.count("\n", 0, m.start(1)) + 1 for m in _JS_EXPORT.finditer(text)}
    tree = ast.parse(text)
    definitions = {}
    for node in tree.body:
        if isinstance(node, _DEFS):
            definitions[node.name] = node
            if isinstance(node, ast.ClassDef):
                for method in node.body:
                    if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        definitions[f"{node.name}.{method.name}"] = method
    return text, tree, definitions


def _read(path):
    stat = path.stat()
    return _parse(path, stat.st_mtime_ns, stat.st_size)


def _relative(path):
    return path.relative_to(ROOT).as_posix()


def _module(path):
    return ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")


def _node_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _node_name(node.value)
        if prefix:
            return f"{prefix}.{node.attr}"
    return ""


def _python_uses(path, tree, target_module, symbol):
    module = _module(path)
    package = module if path.stem == "__init__" else module.rpartition(".")[0]
    full_target = f"{target_module}.{symbol}"

    def local_nodes(scope):
        pending = [scope.body] if isinstance(scope, ast.Lambda) else list(reversed(scope.body))
        while pending:
            node = pending.pop()
            yield node
            if not isinstance(node, (*_DEFS, ast.Lambda)):
                pending.extend(reversed(list(ast.iter_child_nodes(node))))

    def visit(scope, inherited, qualified):
        bindings = inherited.copy()
        nodes = list(local_nodes(scope))
        for node in nodes:
            if isinstance(node, _DEFS):
                bindings[node.name] = f"{qualified}.{node.name}"
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bindings.pop(node.id, None)
        for node in nodes:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    first = alias.name.split(".")[0]
                    bindings[alias.asname or first] = alias.name if alias.asname else first
                    if not symbol and alias.name == target_module:
                        yield node.lineno, "导入模块"
            if not isinstance(node, ast.ImportFrom):
                continue
            source = node.module or ""
            if node.level:
                try:
                    source = resolve_name("." * node.level + source, package)
                except ImportError:
                    continue
            for alias in node.names:
                full = f"{source}.{alias.name}"
                bindings[alias.asname or alias.name] = full
                if not symbol and target_module in (source, full):
                    yield node.lineno, "导入模块"

        def matches(expr):
            first, dot, rest = _node_name(expr).partition(".")
            return first in bindings and bindings[first] + dot + rest == full_target

        for node in nodes:
            if isinstance(node, (*_DEFS, ast.Lambda)):
                inner = bindings.copy()
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    for arg in ast.walk(node.args):
                        if isinstance(arg, ast.arg):
                            inner.pop(arg.arg, None)
                    if isinstance(scope, ast.ClassDef) and not isinstance(node, ast.Lambda) and node.args.args and not any(
                        _node_name(d) == "staticmethod" for d in node.decorator_list
                    ):
                        inner[node.args.args[0].arg] = qualified
                yield from visit(node, inner, f"{qualified}.{getattr(node, 'name', '<lambda>')}")
            elif symbol and isinstance(node, ast.Call) and matches(node.func):
                yield node.lineno, "调用"
            elif symbol and isinstance(node, ast.Call) and any(matches(arg) for arg in [*node.args, *(kw.value for kw in node.keywords)]):
                yield node.lineno, f"作为参数传给 {_node_name(node.func) or '调用方'}"

    yield from visit(tree, {}, module)


def _uses(files, target, symbol):
    for path in files:
        try:
            text, tree, _ = _read(path)
        except (OSError, UnicodeError, SyntaxError):
            continue
        if tree and target.suffix == ".py":
            for line, kind in _python_uses(path, tree, _module(target), symbol):
                yield f"{_relative(path)}:{line}（{kind}）"
        elif not tree and target.suffix in (".vue", ".js"):
            for match in _JS_IMPORT.finditer(text):
                imported = (path.parent / match[1]).resolve()
                if imported != target and (imported.suffix or imported.with_suffix(target.suffix) != target):
                    continue
                if symbol and not re.search(rf"\b{re.escape(symbol)}\b", match[0]):
                    continue
                yield f"{_relative(path)}:{text.count(chr(10), 0, match.start(1)) + 1}（前端导入）"


def _summary(node):
    parts = []
    doc = ast.get_docstring(node)
    if doc:
        parts.append(doc.splitlines()[0][:180])
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and _node_name(dec.func).startswith("router.") and dec.args:
                if isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                    parts.append(f"处理 {_node_name(dec.func).split('.')[-1].upper()} {dec.args[0].value} 路由")
        calls = [_node_name(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)]
        operations = list(dict.fromkeys(c for c in calls if c and c not in ("str", "len", "list", "dict", "set")))
        if operations:
            parts.append("函数体内调用 " + "、".join(operations[:6]))
        for branch in node.body:
            if isinstance(branch, ast.If) and len(branch.body) == 1 and isinstance(branch.body[0], ast.Return):
                value = branch.body[0].value
                if isinstance(value, ast.Call) and _node_name(value.func):
                    parts.append(f"条件 {ast.unparse(branch.test)[:100]} 成立时返回 {_node_name(value.func)} 的结果")
        keys = dict.fromkeys(k.value for ret in ast.walk(node) if isinstance(ret, ast.Return)
                             and isinstance(ret.value, ast.Dict) for k in ret.value.keys
                             if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.isidentifier())
        if keys:
            parts.append("返回字段包括 " + "、".join(list(keys)[:6]))
    return "。".join(parts)


def inspect_project_code(target: str) -> str:
    """查询本项目函数、类或模块的用途，给出当前源码的定义及使用位置。target 可为仓库相对路径、符号或 path.py::symbol。"""
    query = target.strip().strip("`").replace("\\", "/").removeprefix("./")
    location, sep, symbol = query.partition("::")
    if not location or len(query) > 240 or ":" in location or location.startswith("/") or ".." in location.split("/"):
        return "请给出项目内源码的相对路径或函数名，例如 app/services/hyde.py::adaptive_retrieve。"
    files = _source_files()
    matches = []
    for path in files:
        rel = _relative(path)
        file_match = location in (rel, path.name, _module(path))
        if (sep or "/" in location) and not file_match:
            continue
        try:
            _, tree, defs = _read(path)
        except (OSError, UnicodeError, SyntaxError):
            if file_match:
                return f"{rel} 当前无法解析，请检查文件编码和语法。"
            continue
        if file_match and not symbol:
            matches.append((path, ""))
        else:
            for name in defs:
                if (file_match and symbol == name) or (not sep and location in (
                    name, name.split(".")[-1], f"{_module(path)}.{name}",
                )):
                    matches.append((path, name))
    if not matches:
        return "当前项目源码中未找到这个目标。请核对相对路径或符号名。"
    if len(matches) > 1:
        choices = [f"{_relative(p)}::{name}" if name else _relative(p) for p, name in matches[:8]]
        return "名称有多个匹配，请指定具体路径：" + "、".join(choices)

    path, name = matches[0]
    text, tree, defs = _read(path)
    rel = _relative(path)
    if name and tree:
        node = defs[name]
        summary = _summary(node) or f"定义 {name}，具体行为可从下列位置核对。"
        line = node.lineno
    elif tree:
        line = 1
        summary = (ast.get_docstring(tree) or "").split("\n")[0][:180]
        public = [key for key in defs if "." not in key and not key.startswith("_")]
        if public:
            summary += " 模块提供 " + "、".join(public[:12]) + "。"
    else:
        line = defs[name] if name else 1
        imports = ", ".join(dict.fromkeys(m[1] for m in _JS_IMPORT.finditer(text)))
        summary = "Vue 界面组件。" if path.suffix == ".vue" else "前端 JavaScript 模块。"
        if defs:
            summary += " 导出 " + "、".join(defs) + "。"
        if imports:
            summary += f" 引入 {imports[:240]}。"
    uses = list(dict.fromkeys(_uses(files, path, name)))
    evidence = "\n".join(uses[:8]) or "在扫描范围内未找到可静态确认的使用位置；动态调用需从运行入口复验。"
    return f"{name or path.name} — {summary.strip() or '模块入口请见定义位置。'}\n定义位置：{rel}:{line}\n使用依据：\n{evidence}"


# 用途词对应仓库已有材料的分工。同一扩展名可以有多种用途。
_ARCHIVES = {
    "course/figures": ("课程设计图件", ("架构图", "部署图", "流程图", "er图", "er 图", "数据流图", "模块图", "课程图件")),
    "course/screenshots": ("课程界面截图", ("运行截图", "界面截图", "验收截图", "课程截图", "登录截图", "工作台截图")),
    "course/deliverables": ("课程过程文档", ("测试报告", "设计说明书", "需求规格", "测试计划", "可行性分析", "综合实验报告", "课程交付文档")),
    "course/test-evidence": ("验收原始结果", ("测试结果", "验收原始结果", "验收证据", "测试证据", "测试原始", "验收原始", "用例执行记录", "逐例结果")),
    "course/personal-summaries": ("个人总结", ("个人总结", "个人实训总结")),
    "course/submission": ("最终提交材料", ("最终提交", "提交包", "上交材料", "打包提交")),
    "docs/show": ("README 展示媒体", ("readme 演示", "readme演示", "演示动图", "演示录屏", "演示视频", "项目展示动图")),
    "docs/resume": ("简历材料", ("简历", "求职履历")),
    "docs": ("开发文档", ("技术决策", "故障复盘", "排障记录", "面试准备", "面试速备")),
    "scripts": ("开发验证或维护脚本", ("维护脚本", "验证脚本", "验收脚本")),
    "tests": ("自动回归测试", ("pytest", "回归测试用例", "单元测试")),
}


def _archive_precedents(name, dirs):
    """同名、同一材料的新版本、或多份同前缀样本才计作目录先例。"""
    incoming = PurePosixPath(name)
    stem = incoming.stem.casefold()
    base = re.sub(r"[-_ .]*(?:v\d+(?:\.\d+)*|第\d+版)$", "", stem)
    prefix = re.match(r"([a-z]{3,})[-_]", stem)
    strongest = 0
    matches = {}
    for rel in dirs:
        existing = [p for p in (ROOT / rel).iterdir() if p.is_file() and p.suffix.casefold() == incoming.suffix.casefold()]
        strength, evidence = 0, ""
        if any(p.name.casefold() == name.casefold() for p in existing):
            strength, evidence = 3, "该目录内已有同名文件"
        elif len(base) >= 3 and any(re.sub(r"[-_ .]*(?:v\d+(?:\.\d+)*|第\d+版)$", "", p.stem.casefold()) == base for p in existing):
            strength, evidence = 2, "该目录已有同名材料的其他版本"
        elif prefix:
            count = sum(p.stem.casefold().startswith(prefix[0]) for p in existing)
            if count >= 2:
                strength, evidence = 1, f"该目录有 {count} 份同后缀文件使用 {prefix[0]} 命名前缀"
        if strength > strongest:
            strongest = strength
            matches.clear()
        if strength and strength == strongest:
            matches[rel] = evidence
    return matches


def _archive_keywords(text):
    return {rel: word for rel, (_, words) in _ARCHIVES.items()
            if (word := next((w for w in words if w in text.casefold()), ""))}


def _purpose_destinations(text, suffix):
    """从交付对象和展示位置判断去向；“运行截图”等词只说明材料类型。"""
    hits = {}
    hand_in = r"(?:上交|提交|递交|交给|交到|交作业)"
    teacher = r"(?:老师|教师|导师|助教)"
    delivery = re.search(
        rf"{hand_in}[^，。；！？]{{0,10}}{teacher}|(?:给|向)?{teacher}[^，。；！？]{{0,8}}{hand_in}"
        r"|(?:最终|正式|结课)(?:版)?(?:提交|上交)|(?:上交|提交|打包)(?:的)?(?:最终附件|交付包|作业)"
        r"|打包提交|提交包|上交材料", text,
    )
    if delivery:
        hits["course/submission"] = delivery[0]
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp4", ".webm", ".mov"}:
        page = r"(?:readme(?:\.md)?|仓库(?:的)?(?:说明页|介绍页|主页))"
        display = re.search(
            rf"(?:放|贴|配|插|嵌|附|加|用于|展示在)[^，。；！？]{{0,12}}{page}"
            rf"|{page}\s*(?:里|中|上|的)?\s*(?:演示|展示|配图|插图|给读者看)"
            rf"|^{page}$", text, re.I,
        )
        if display:
            hits["docs/show"] = display[0]
    return hits


def _archive_choice(candidates):
    labels = {"docs/show": "README 展示", "course/screenshots": "课程验收"}
    options = [f"「{labels.get(rel, _ARCHIVES[rel][0])}」（{rel}/）" for rel in candidates]
    return "这份文件这次主要用于" + "、".join(options[:-1]) + "，还是" + options[-1] + "？"


def recommend_archive(filename: str, purpose: str = "") -> str:
    """根据文件名和用户说明的用途推荐本项目已有的归档目录，给出依据；信息不足时询问用途。仅提供建议。"""
    name = PurePosixPath(filename.strip().replace("\\", "/")).name
    if not name or len(name) > 255 or name in (".", "..") or ":" in name:
        return "请提供文件名和它的用途，例如课程验收、开发记录或 README 展示。"
    dirs = {rel: label_words for rel, label_words in _ARCHIVES.items()
            if (ROOT / rel).is_dir() and (ROOT / rel).resolve() == ROOT / rel}
    # 聊天入口有时传入包含文件名的完整问句，文件名不能充当用户的用途说明。
    purpose = purpose.replace(name, "").strip(" \t\r\n，,。？?`「」")
    if re.fullmatch(r"(?:这[张份个](?:图|文件|材料)?)?(?:应该|应当|适合|该)?(?:归档|保存|存放|放|存)(?:到|在)?哪(?:个目录|个文件夹|里|儿)?", purpose):
        purpose = ""
    text = re.sub(r"(?:不是|并非|不用来|不用于|不要|不打算|不(?:上交|提交|交给))[^，,。；;！？]*?(?=而是|只是|[，,。；;！？]|$)", "", purpose)
    destinations = _purpose_destinations(text, Path(name).suffix.casefold())
    hits = destinations or _archive_keywords(text)
    origin = "用途说明"
    homepage = re.search(r"(?:首页|主页).{0,12}(?:展示|演示|介绍|给.{0,5}看)|(?:放到|放在|贴到|展示在).{0,5}(?:首页|主页)", text)
    if not hits or (homepage and not destinations):
        file_hits = _archive_keywords(Path(name).stem)
        file_origin = "文件名"
        if not file_hits:
            file_hits = _archive_precedents(name, dirs)
            file_origin = "现有归档先例"
        if homepage:
            options = dict.fromkeys(["docs/show", *hits, *file_hits])
            if len(options) > 1:
                return _archive_choice(options)
            if not (hits or file_hits):
                return "你说的首页是仓库 README 的展示区，还是应用本身的首页？"
        elif purpose and not ("课程验收" in text and set(file_hits) == {"course/screenshots"}):
            if len(file_hits) > 1:
                return _archive_choice(file_hits)
            return "已收到用途说明，但还不能据此确定目录。这份文件要交给谁，或会展示在哪里？"
        if not hits:
            hits, origin = file_hits, file_origin
    if not hits:
        return "现有信息不足以确定归档目录。请说明文件的主要用途和面向的读者。"
    if len(hits) > 1:
        return _archive_choice(hits)
    rel, clue = next(iter(hits.items()))
    if rel not in dirs:
        return f"项目约定的候选目录为 {rel}，当前运行副本未找到该目录。请在完整项目目录中核对。"
    return f"建议目录：{rel}/\n依据：{origin}「{clue}」对应{dirs[rel][0]}，当前项目中存在该目录。"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("code", help="查询代码用途及引用").add_argument("target")
    archive = commands.add_parser("archive", help="建议归档目录")
    archive.add_argument("filename")
    archive.add_argument("--purpose", default="")
    args = parser.parse_args()
    print(inspect_project_code(args.target) if args.command == "code" else recommend_archive(args.filename, args.purpose))


if __name__ == "__main__":
    main()
