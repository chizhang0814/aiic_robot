"""加载 skills/ 下的文件化 skill（prompt/规则/schema），运行时读取，改文件即改行为。"""
from __future__ import annotations

import os

# 仓库根 = 本文件上两级（src/knowledge/ -> repo）
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS_DIR = os.path.join(_ROOT, "skills")


def load_skill_file(skill: str, filename: str) -> str:
    path = os.path.join(SKILLS_DIR, skill, filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
