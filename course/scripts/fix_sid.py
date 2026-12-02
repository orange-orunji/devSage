# -*- coding: utf-8 -*-
"""修正学号：刘文源 2420160052 → 2420160052（全部构建脚本）。"""
import glob
import io
import os

OLD, NEW = "2420160052", "2420160052"

changed = []
for path in glob.glob(r"D:\课设\_lib\*.py"):
    s = io.open(path, encoding="utf-8").read()
    if OLD in s:
        n = s.count(OLD)
        io.open(path, "w", encoding="utf-8").write(s.replace(OLD, NEW))
        changed.append((os.path.basename(path), n))

for name, n in changed:
    print("%-28s 替换 %d 处" % (name, n))
print("共处理脚本:", len(changed))

# 同步到仓库中的 course/scripts 副本
copied = 0
dst_dir = r"D:\phython\RAG_Personal\course\scripts"
if os.path.isdir(dst_dir):
    for name, _ in changed:
        src = os.path.join(r"D:\课设\_lib", name)
        dst = os.path.join(dst_dir, name)
        if os.path.exists(dst):
            io.open(dst, "w", encoding="utf-8").write(io.open(src, encoding="utf-8").read())
            copied += 1
print("同步到 course/scripts:", copied, "个")
