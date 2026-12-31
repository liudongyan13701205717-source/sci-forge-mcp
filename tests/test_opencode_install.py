# -*- coding: utf-8 -*-
"""opencode/install.py（方案 B 精简安装器）测试：pip 镜像回退、jsonc 解析/渲染、深合并、文件落位、幂等。

全部在 tmp_path 里跑，不碰真实 home；pip / import 验证用 mock，不联网。
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "opencode" / "install.py"
PRESET = ROOT / "opencode" / "preset"


def _load(name="sciforge_opencode_install"):
    spec = importlib.util.spec_from_file_location(name, INSTALL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def ins():
    return _load()


class FakeProc:
    def __init__(self, rc=0, out=b"", err=b""):
        self.returncode, self.stdout, self.stderr = rc, out, err


# --- pip 镜像回退 ----------------------------------------------------------------

def test_pip_install_mirror_fallback_timeout_then_success(ins, monkeypatch):
    """首个镜像超时 → 换第二个成功；命令行带 -i 与锁定版本 mcp<2。"""
    calls = []

    def fake_run(cmd, **kw):
        if cmd[1:3] == ["-c", "import pip"]:
            return FakeProc(0)
        calls.append(cmd)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(cmd, 300)
        return FakeProc(0)

    monkeypatch.setattr(ins.subprocess, "run", fake_run)
    assert ins.pip_install(Path("py.exe"), ["mcp<2"]) is True
    assert len(calls) == 2
    assert calls[0][calls[0].index("-i") + 1] == ins.PIP_MIRRORS[0]
    assert calls[1][calls[1].index("-i") + 1] == ins.PIP_MIRRORS[1]
    assert "mcp<2" in calls[0] and calls[0][:4] == ["py.exe", "-m", "pip", "install"]


def test_pip_install_all_mirrors_fail_returns_false(ins, monkeypatch, capsys):
    """全失败（rc≠0 与超时混合）→ 返回 False、遍历全部镜像、打印手动命令且不抛异常。"""
    seen = []

    def fake_run(cmd, **kw):
        if cmd[1:3] == ["-c", "import pip"]:
            return FakeProc(0)
        seen.append(cmd[cmd.index("-i") + 1])
        if len(seen) % 2:
            return FakeProc(1, err=b"no matching distribution")
        raise subprocess.TimeoutExpired(cmd, 300)

    monkeypatch.setattr(ins.subprocess, "run", fake_run)
    assert ins.pip_install(Path("py.exe"), ["mcp<2", "numpy"]) is False
    assert seen == ins.PIP_MIRRORS
    out = capsys.readouterr().out
    assert "手动执行" in out and '"mcp<2"' in out and "py.exe" in out


def test_pip_install_missing_pip_ensurepip_bootstraps(ins, monkeypatch):
    """解释器无 pip（uv 建的 venv 常见）→ ensurepip 引导后正常走镜像安装。"""
    seq = [("probe", FakeProc(1)), ("ensurepip", FakeProc(0)), ("probe", FakeProc(0)), ("install", FakeProc(0))]
    seen = []

    def fake_run(cmd, **kw):
        kind = "probe" if cmd[1:3] == ["-c", "import pip"] else ("ensurepip" if cmd[1:3] == ["-m", "ensurepip"] else "install")
        seen.append(kind)
        assert seq[len(seen) - 1][0] == kind, f"unexpected order at {kind}"
        return seq[len(seen) - 1][1]

    monkeypatch.setattr(ins.subprocess, "run", fake_run)
    assert ins.pip_install(Path("py.exe"), ["mcp<2"]) is True
    assert seen == ["probe", "ensurepip", "probe", "install"]


def test_pip_install_missing_pip_and_ensurepip_fails_skips_mirrors(ins, monkeypatch, capsys):
    """无 pip 且 ensurepip 也失败 → 不白跑三个镜像，打印 ensurepip / uv 两条手动路径，返回 False。"""
    seen = []

    def fake_run(cmd, **kw):
        seen.append(cmd[1:3])
        return FakeProc(0) if cmd[1:3] == ["-m", "ensurepip"] else FakeProc(1)

    monkeypatch.setattr(ins.subprocess, "run", fake_run)
    assert ins.pip_install(Path("py.exe"), ["mcp<2"]) is False
    assert seen == [["-c", "import pip"], ["-m", "ensurepip"], ["-c", "import pip"]]
    out = capsys.readouterr().out
    assert "ensurepip" in out and "uv pip install" in out and '"mcp<2"' in out


def test_manual_pip_quotes_redirect_chars():
    """手动命令里 `mcp<2` 必须加引号（cmd 下 < 是重定向符），带空格的路径也加引号。"""
    m = _load("ins_manual_pip")
    s = m.manual_pip(Path(r"C:\py venv\python.exe"), ["mcp<2", "numpy"])
    assert '"mcp<2"' in s and " numpy" in s and '"C:\\py venv\\python.exe"' in s


# --- jsonc 解析 / 渲染 ---------------------------------------------------------------

def test_jsonc_loads_comments_trailing_commas_and_strings():
    """// 与 /* */ 注释、尾逗号都能容忍；字符串里的 // 与 {file:...} 不被破坏。"""
    m = _load("ins_jsonc")
    src = '''
{
  // 行注释
  "$schema": "https://opencode.ai/config.json", /* 块注释 , "x": 1 */
  "a": [1, 2,],
  "h": { "Authorization": "Bearer {file:~/.config/opencode/github.key}" },
  "s": "quote \\" and slash // inside",
}
'''
    d = m.jsonc_loads(src)
    assert d["$schema"] == "https://opencode.ai/config.json"
    assert d["a"] == [1, 2]
    assert d["h"]["Authorization"] == "Bearer {file:~/.config/opencode/github.key}"
    assert d["s"] == 'quote " and slash // inside'  # 源串 `\\"` 即 JSON 的 \"，解码后为 "
    assert "x" not in d


def test_render_template_has_no_placeholders_left(ins):
    """渲染 preset/opencode.jsonc 后无残留 {{ ；路径全部正斜杠；占位符取值正确。"""
    assert (PRESET / "opencode.jsonc").is_file()
    ctx = {
        "PYTHON": "C:/venv/python.exe",
        "SCIFORGE_PYTHON": "C:/venv/python.exe",
        "SCIFORGE_CORE": "D:/src/sciforge",
        "PRESET": "C:/Users/u/.sciforge-opencode",
        "USER_HOME": "C:/Users/u",
        "OC_HOME": "C:/Users/u/.sciforge-opencode/plugins",
    }
    text = ins.render((PRESET / "opencode.jsonc").read_text(encoding="utf-8"), ctx)
    assert "{{" not in text
    d = ins.jsonc_loads(text)
    assert d["plugins"] == ["C:/Users/u/.sciforge-opencode/plugins/superpowers",
                            "C:/Users/u/.sciforge-opencode/plugins/sciforge-panel"]
    srv = d["mcp"]["servers"]
    assert srv["sci-forge"]["command"] == ["C:/venv/python.exe", "-m", "sciforge.server"]
    assert srv["sci-forge"]["cwd"] == "D:/src/sciforge"
    assert srv["bing-search"]["command"] == ["C:/venv/python.exe", "-X", "utf8",
                                             "C:/Users/u/.sciforge-opencode/mcp/bing-rss-search/server.py"]
    assert "\\" not in text


# --- 深合并 ------------------------------------------------------------------------

def test_merge_config_keeps_user_mcp_and_provider(ins):
    """用户已有 mcp.servers.github（远程 OAuth）与 provider 键：合并后仍存在，sci-forge 被加入，permission 逐 key 合并。"""
    user = {
        "$schema": "https://opencode.ai/config.json",
        "provider": {"openai": {"options": {"apiKey": "{env:OPENAI_KEY}"}}, "deepseek": {"models": {"x": {}}}},
        "shell": {"env": {"FOO": "bar"}},
        "mcp": {"servers": {
            "github": {"type": "remote", "url": "https://api.githubcopilot.com/mcp/", "enabled": True},
            "my-own": {"type": "local", "command": ["node", "x.js"]},
        }},
        "permission": {"my-own": {"*": "ask"}, "sci-forge": {"legacy": "allow"}},
        "instructions": ["~/AGENTS.md"],
    }
    ours = {
        "plugins": ["C:/h/.sciforge-opencode/plugins/superpowers", "C:/h/.sciforge-opencode/plugins/sciforge-panel"],
        "mcp": {"servers": {
            "sci-forge": {"type": "local", "command": ["py", "-m", "sciforge.server"], "cwd": "D:/src"},
            "github": {"type": "remote", "url": "https://api.githubcopilot.com/mcp/", "enabled": False},
        }},
        "permission": {"sci-forge": {"*": "allow"}, "bing-search": {"*": "allow"}},
    }
    merged = ins.merge_config(user, ours)
    assert merged["provider"] == user["provider"]  # 原样
    assert merged["shell"] == {"env": {"FOO": "bar"}}
    assert merged["$schema"] == user["$schema"]
    assert merged["instructions"] == ["~/AGENTS.md"]
    srv = merged["mcp"]["servers"]
    assert set(srv) == {"github", "my-own", "sci-forge"}
    assert srv["my-own"] == user["mcp"]["servers"]["my-own"]
    assert srv["sci-forge"] == ours["mcp"]["servers"]["sci-forge"]
    assert srv["github"]["enabled"] is False  # 同名以我们为准
    assert merged["permission"]["my-own"] == {"*": "ask"}
    assert merged["permission"]["sci-forge"] == {"*": "allow", "legacy": "allow"}  # 逐 key 合并
    assert merged["permission"]["bing-search"] == {"*": "allow"}
    assert merged["plugins"] == ours["plugins"]
    # 入参不被修改
    assert "sci-forge" not in user["mcp"]["servers"] and "plugins" not in user


def test_merge_config_is_idempotent_and_dedups_plugins(ins):
    """再合一次结果不变（幂等）；用户已用 npm 装了 superpowers 时不重复加同名插件。"""
    ours = ins.jsonc_loads(ins.render((PRESET / "opencode.jsonc").read_text(encoding="utf-8"),
                                      {"OC_HOME": "C:/h/plugins", "PRESET": "C:/h", "PYTHON": "py",
                                       "SCIFORGE_PYTHON": "py", "SCIFORGE_CORE": "D:/src", "USER_HOME": "C:/u"}))
    user = {"plugins": ["C:/Users/u/.config/opencode/node_modules/superpowers"]}
    once = ins.merge_config(user, ours)
    assert once["plugins"] == ["C:/Users/u/.config/opencode/node_modules/superpowers",
                               "C:/h/plugins/sciforge-panel"]
    assert ins.merge_config(once, ours) == once
    assert ins.merge_config({}, ours) == ours | {"plugins": ours["plugins"]}


def test_merge_config_command_replaced_not_appended():
    """mcp.servers.*.command 必须整体替换：用户已有 command 时追加我们的解释器路径会把命令拼坏
    （真实事故：本机 sci-forge 的 command 被拼成 [py, "-m", "sciforge.server", py]）。"""
    m = _load("ins_cmd")
    ours = {"mcp": {"servers": {"sci-forge": {"command": ["/venv/py", "-m", "sciforge.server"]}}}}
    user = {"mcp": {"servers": {"sci-forge": {"command": ["/old/py", "-m", "sciforge.server"], "enabled": True}}}}
    merged = m.merge_config(user, ours)
    assert merged["mcp"]["servers"]["sci-forge"]["command"] == ["/venv/py", "-m", "sciforge.server"]
    assert merged["mcp"]["servers"]["sci-forge"]["enabled"] is True
    # 幂等：再合并一次不变
    assert m.merge_config(merged, ours) == merged


def test_deep_merge_semantics():
    """纯递归语义：dict 递归、list 追加去重保序、标量覆盖，且不改入参。"""
    m = _load("ins_deep")
    dst = {"a": {"x": 1, "y": 2}, "l": [1, 2], "s": "old", "keep": True}
    src = {"a": {"y": 3, "z": 4}, "l": [2, 3], "s": "new", "n": None}
    out = m._deep_merge(dst, src)
    assert out == {"a": {"x": 1, "y": 3, "z": 4}, "l": [1, 2, 3], "s": "new", "keep": True, "n": None}
    assert dst == {"a": {"x": 1, "y": 2}, "l": [1, 2], "s": "old", "keep": True}


# --- 配置文件写入 ----------------------------------------------------------------------

def test_write_config_new_file(ins, tmp_path):
    """文件不存在 → 直接写，内容 == ours。"""
    cfg = tmp_path / ".config" / "opencode" / "opencode.jsonc"
    ins.write_config(cfg, {"mcp": {"servers": {"sci-forge": {"enabled": True}}}})
    assert json.loads(cfg.read_text(encoding="utf-8")) == {"mcp": {"servers": {"sci-forge": {"enabled": True}}}}


def test_write_config_merges_into_user_jsonc_and_is_idempotent(ins, tmp_path):
    """现有 jsonc（带 // 注释与尾逗号）→ 深合并写回；用户 provider/github 保留；重复写不产生 .bak、不改内容。"""
    cfg = tmp_path / "opencode.jsonc"
    cfg.write_text(json.dumps({
        "provider": {"openai": {"options": {"apiKey": "{env:K}"}}},
        "mcp": {"servers": {"github": {"type": "remote", "url": "https://x", "enabled": True}}},
        "permission": {"github": {"*": "ask"}},
    }, ensure_ascii=False, indent=2).rstrip().rstrip("}") + '  ,  // keep me\n  "shell": {"env": {"A": "1"}},\n}\n',
                  encoding="utf-8")
    ours = {"mcp": {"servers": {"sci-forge": {"type": "local", "command": ["py", "-m", "sciforge.server"]}}},
            "permission": {"sci-forge": {"*": "allow"}}}
    ins.write_config(cfg, ours)
    d = json.loads(cfg.read_text(encoding="utf-8"))
    assert d["provider"]["openai"]["options"]["apiKey"] == "{env:K}"
    assert d["mcp"]["servers"]["github"] == {"type": "remote", "url": "https://x", "enabled": True}
    assert d["mcp"]["servers"]["sci-forge"]["command"] == ["py", "-m", "sciforge.server"]
    assert d["permission"] == {"github": {"*": "ask"}, "sci-forge": {"*": "allow"}}
    assert d["shell"] == {"env": {"A": "1"}}  # 注释之后的键没被吞掉
    assert cfg.with_suffix(".jsonc.bak").is_file()
    assert "keep me" in cfg.with_suffix(".jsonc.bak").read_text(encoding="utf-8")  # 备份是用户原文
    before = cfg.read_text(encoding="utf-8")
    ins.write_config(cfg, ours)
    assert cfg.read_text(encoding="utf-8") == before


def test_write_config_unparsable_backs_up_and_writes_new(ins, tmp_path, capsys):
    """解析失败 → 备份为 .bak 并写新文件，打印警告，不抛异常。"""
    cfg = tmp_path / "opencode.jsonc"
    cfg.write_text("{ this is not json ", encoding="utf-8")
    ins.write_config(cfg, {"a": 1})
    bak = cfg.with_suffix(".jsonc.bak")
    assert bak.read_text(encoding="utf-8") == "{ this is not json "
    assert json.loads(cfg.read_text(encoding="utf-8")) == {"a": 1}
    assert "解析失败" in capsys.readouterr().out


# --- 端到端：main() 跑在临时 home ---------------------------------------------------

def _run_main(ins, tmp_path, monkeypatch, py_name="python.exe", extra=()):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    py = tmp_path / py_name
    py.write_bytes(b"")
    seen = []

    def fake_run(cmd, **kw):
        seen.append(list(cmd))
        if cmd[1:3] == ["-c", "import pip"]:  # pip 探测
            return FakeProc(0)
        if cmd[1:4] == ["-m", "pip", "install"]:
            return FakeProc(0)
        if cmd[1:2] == ["-c"]:
            return FakeProc(0)
        raise AssertionError(f"unexpected subprocess call: {cmd}")

    monkeypatch.setattr(ins.subprocess, "run", fake_run)
    rc = ins.main(["--python", str(py), "--home", str(home), *extra])
    return rc, home, py, seen


def test_main_installs_everything_into_temp_home(ins, tmp_path, monkeypatch, capsys):
    """全流程：预配/plugins/mcp 落位、pip 依赖 + -e 核心各调一次、不再复制 commands、skills 15 个目录、
    opencode.jsonc 渲染无 {{、installed.json 含 source/python、update.py 已复制、验证 OK、自然语言指引（无斜杠命令）。"""
    rc, home, py, seen = _run_main(ins, tmp_path, monkeypatch)
    assert rc == 0
    sf = home / ".sciforge-opencode"
    assert (sf / "plugins" / "sciforge-panel" / "index.js").is_file()
    assert (sf / "plugins" / "superpowers").is_dir()
    assert (sf / "mcp" / "bing-rss-search" / "server.py").is_file()
    assert not list(sf.rglob("__pycache__"))

    pip_calls = [c for c in seen if c[1:4] == ["-m", "pip", "install"]]
    assert len(pip_calls) == 2
    assert pip_calls[0][-3:] == ["mcp<2", "pymupdf", "numpy"] and "-e" not in pip_calls[0]
    assert pip_calls[1][-2:] == ["-e", str(ins.SRC_ROOT)]

    oc = home / ".config" / "opencode"
    assert not list(oc.glob("commands/*.md"))
    skills = [p for p in (oc / "skills").iterdir() if p.is_dir()]
    assert len(skills) == 15
    assert (oc / "skills" / "research" / "SKILL.md").is_file()
    assert (oc / "skills" / "scientific-research" / "SKILL.md").is_file()
    assert (oc / "skills" / "sciforge-upkeep" / "SKILL.md").is_file()

    cfg_text = (oc / "opencode.jsonc").read_text(encoding="utf-8")
    assert "{{" not in cfg_text
    d = json.loads(cfg_text)
    assert d["mcp"]["servers"]["sci-forge"]["command"][0] == py.as_posix()
    assert d["mcp"]["servers"]["sci-forge"]["cwd"] == ins.SRC_ROOT.as_posix()
    assert d["plugins"][0] == (sf / "plugins" / "superpowers").as_posix()
    assert d["mcp"]["servers"]["bing-search"]["command"][-1] == (sf / "mcp" / "bing-rss-search" / "server.py").as_posix()

    rec = json.loads((sf / "installed.json").read_text(encoding="utf-8"))
    assert rec["source"] == str(ins.SRC_ROOT) and Path(rec["source"], "pyproject.toml").is_file()
    assert rec["python"] == str(py) and rec["version"] == "0.1.0"
    names = {Path(p).name for p in rec["installed"]}
    assert names >= {"plugins", "mcp", "opencode.jsonc", "skills"} and "commands" not in names
    assert (sf / "update.py").read_text(encoding="utf-8") == (ROOT / "opencode" / "update.py").read_text(encoding="utf-8")

    out = capsys.readouterr().out
    for step in ("[1/5]", "[2/5]", "[3/5]", "[4/5]", "[5/5]"):
        assert step in out
    assert "sci-forge 核心        OK" in out and "/sprint" not in out and "我有一个想法" in out


def test_main_cleans_only_legacy_11_commands(ins, tmp_path, monkeypatch, capsys):
    """升级清理：commands/ 下旧版 11 个同名文件全部删掉，用户自己的 my-custom.md 保留，且不新增命令文件。"""
    cmd_dir = tmp_path / "home" / ".config" / "opencode" / "commands"
    cmd_dir.mkdir(parents=True)
    assert len(ins.LEGACY_COMMANDS) == 11
    for name in ins.LEGACY_COMMANDS:
        (cmd_dir / name).write_text("# legacy", encoding="utf-8")
    (cmd_dir / "my-custom.md").write_text("# mine", encoding="utf-8")

    rc, home, _, _ = _run_main(ins, tmp_path, monkeypatch)
    assert rc == 0
    remaining = sorted(p.name for p in (home / ".config" / "opencode" / "commands").glob("*.md"))
    assert remaining == ["my-custom.md"]
    out = capsys.readouterr().out
    assert "移除 11 个旧命令文件" in out


def test_main_rerun_is_idempotent_keeps_user_config(ins, tmp_path, monkeypatch, capsys):
    """第二次执行：不重复、不覆盖——用户自建 MCP/命令/技能保留，.bak 只在首次合并时产生一次。"""
    rc, home, py, _ = _run_main(ins, tmp_path, monkeypatch)
    assert rc == 0
    capsys.readouterr()  # 丢弃第一次运行的输出，后面只看第二次
    oc = home / ".config" / "opencode"
    # 用户之后自己加的东西
    cfg = oc / "opencode.jsonc"
    d = json.loads(cfg.read_text(encoding="utf-8"))
    d["provider"] = {"openai": {"options": {"apiKey": "{env:K}"}}}
    d["mcp"]["servers"]["my-own"] = {"type": "local", "command": ["node", "x.js"]}
    cfg.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    (oc / "commands").mkdir(exist_ok=True)
    (oc / "commands" / "zzz-mine.md").write_text("# mine", encoding="utf-8")
    (oc / "skills" / "zzz-mine").mkdir()
    (oc / "skills" / "zzz-mine" / "SKILL.md").write_text("# mine", encoding="utf-8")

    rc2, _, _, seen2 = _run_main(ins, tmp_path, monkeypatch)
    assert rc2 == 0
    d2 = json.loads(cfg.read_text(encoding="utf-8"))
    assert d2["provider"] == d["provider"] and d2["mcp"]["servers"]["my-own"] == d["mcp"]["servers"]["my-own"]
    assert d2["plugins"] == d["plugins"] and d2["mcp"]["servers"]["sci-forge"] == d["mcp"]["servers"]["sci-forge"]
    assert (oc / "commands" / "zzz-mine.md").read_text(encoding="utf-8") == "# mine"
    assert (oc / "skills" / "zzz-mine" / "SKILL.md").is_file()
    assert len(list((oc / "commands").glob("*.md"))) == 1
    # 用户手动改坏了我们的键（enabled=false）→ 重跑后恢复我们的值，用户自己的键保留，.bak = 用户改前原文
    d["mcp"]["servers"]["sci-forge"]["enabled"] = False
    cfg.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tampered = cfg.read_text(encoding="utf-8")
    rc3, _, _, _ = _run_main(ins, tmp_path, monkeypatch)
    assert rc3 == 0
    out = capsys.readouterr().out
    assert "已深合并" in out and "解析失败" not in out
    d3 = json.loads(cfg.read_text(encoding="utf-8"))
    assert d3["mcp"]["servers"]["sci-forge"]["enabled"] is True
    assert d3["provider"] == d["provider"] and "my-own" in d3["mcp"]["servers"]
    assert (oc / "opencode.jsonc.bak").read_text(encoding="utf-8") == tampered
    assert sum(1 for c in seen2 if c[1:4] == ["-m", "pip", "install"]) == 2  # 依赖与核心照常幂等重装


def test_main_rerun_untouched_config_is_not_rewritten(ins, tmp_path, monkeypatch, capsys):
    """两次执行之间用户没动配置 → 第二次 opencode.jsonc 不写回（打印「未改动」），.bak 不被刷新。"""
    rc, home, _, _ = _run_main(ins, tmp_path, monkeypatch)
    assert rc == 0
    capsys.readouterr()
    oc = home / ".config" / "opencode"
    cfg, bak = oc / "opencode.jsonc", oc / "opencode.jsonc.bak"
    before_cfg = cfg.read_text(encoding="utf-8")
    # 模拟一个已合并过的备份，便于比对 mtime
    bak.write_text("old bak", encoding="utf-8")
    before_bak = bak.read_text(encoding="utf-8")
    rc2, _, _, _ = _run_main(ins, tmp_path, monkeypatch)
    assert rc2 == 0
    assert cfg.read_text(encoding="utf-8") == before_cfg
    assert bak.read_text(encoding="utf-8") == before_bak
    out = capsys.readouterr().out
    assert "未改动" in out and "已深合并" not in out


def test_main_skip_flags_and_core_failure_path(ins, tmp_path, monkeypatch, capsys):
    """--skip-deps 不调 pip 装依赖；--skip-core 不装核心且验证 FAIL 不算失败；核心装不上时打印手动命令继续写预配。"""
    rc, home, py, seen = _run_main(ins, tmp_path, monkeypatch, extra=("--skip-deps",))
    assert rc == 0
    pip_calls = [c for c in seen if c[1:4] == ["-m", "pip", "install"]]
    assert len(pip_calls) == 1 and "-e" in pip_calls[0]

    rc, home, _, seen = _run_main(ins, tmp_path, monkeypatch, extra=("--skip-core", "--skip-deps"))
    assert rc == 0
    assert not [c for c in seen if c[1:4] == ["-m", "pip", "install"]]
    out = capsys.readouterr().out
    assert "跳过科研核心" in out and "跳过依赖安装" in out

    # 核心装失败 + import 失败：预配仍写入，返回 1
    home2 = tmp_path / "h3"
    home2.mkdir()
    py2 = tmp_path / "py3.exe"
    py2.write_bytes(b"")

    def fake_run(cmd, **kw):
        if cmd[1:3] == ["-c", "import pip"]:
            return FakeProc(0)
        if cmd[1:4] == ["-m", "pip", "install"]:
            return FakeProc(0) if "-e" not in cmd else FakeProc(1, err=b"pip failed")
        if cmd[1:2] == ["-c"]:
            return FakeProc(1, err=b"ModuleNotFoundError: No module named 'sciforge'")
        raise AssertionError(cmd)

    monkeypatch.setattr(ins.subprocess, "run", fake_run)
    rc = ins.main(["--python", str(py2), "--home", str(home2)])
    out = capsys.readouterr().out
    assert rc == 1 and "FAIL" in out and "ModuleNotFoundError" in out and "-e" in out
    assert (home2 / ".config" / "opencode" / "opencode.jsonc").is_file()
    assert (home2 / ".sciforge-opencode" / "installed.json").is_file()


def test_main_rejects_missing_python_and_missing_preset(ins, tmp_path, capsys):
    """解释器不存在 → 返回 2 并提示；预配目录缺失 → 返回 2（不崩溃）。"""
    assert ins.main(["--python", str(tmp_path / "nope" / "python.exe"), "--home", str(tmp_path)]) == 2
    assert "找不到解释器" in capsys.readouterr().out
    home = tmp_path / "h"
    home.mkdir()
    py = tmp_path / "python.exe"
    py.write_bytes(b"")
    orig = ins.PRESET
    try:
        ins.PRESET = tmp_path / "no-such-preset"
        assert ins.main(["--python", str(py), "--home", str(home)]) == 2
        assert "找不到预配目录" in capsys.readouterr().out
    finally:
        ins.PRESET = orig


def test_version_reads_pyproject(ins):
    assert ins.version() == "0.1.0"


def test_install_py_has_no_desktop_logic():
    """方案 B 原则：不检测/下载 OpenCode、不建快捷方式。"""
    src = INSTALL.read_text(encoding="utf-8")
    for banned in ("find_desktop", "find_opencode", "ensure_opencode", "_install_desktop", "_download_progress",
                   "_create_windows_shortcuts", "_shortcut_ps_script", "urllib", "shortcut", "skip-desktop"):
        assert banned not in src, banned


def test_preset_migrated_artifacts():
    """preset 已迁入源仓：0 个斜杠命令（纯自然语言触发）、15 个技能、2 个插件、bing MCP、jsonc 模板。"""
    assert not (PRESET / ".opencode" / "command").exists()
    assert len([p for p in (PRESET / ".opencode" / "skills").iterdir() if p.is_dir()]) == 15
    for name in ("scientific-research", "sciforge-upkeep"):
        text = (PRESET / ".opencode" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        assert text.startswith(f"---\nname: {name}\n") and "\ndescription:" in text.split("---", 2)[1]
    assert sorted(p.name for p in (PRESET / "plugins").iterdir() if p.is_dir()) == ["sciforge-panel", "superpowers"]
    assert (PRESET / "mcp" / "bing-rss-search" / "server.py").is_file()
    assert (PRESET / "opencode.jsonc").is_file()
    assert not list(PRESET.rglob("__pycache__")), "迁移时不应带入 __pycache__"


def test_update_py_compiles_and_reads_source_field(tmp_path):
    """update.py 与 installed.json 契约：读 source/python；缺 source 时 status=unknown。"""
    upd_spec = importlib.util.spec_from_file_location("sciforge_update_check", ROOT / "opencode" / "update.py")
    upd = importlib.util.module_from_spec(upd_spec)
    upd_spec.loader.exec_module(upd)
    d = tmp_path / ".sciforge-opencode"
    d.mkdir()
    (d / "installed.json").write_text(json.dumps({"version": "0.1.0", "python": sys.executable,
                                                  "source": str(tmp_path / "nope")}), encoding="utf-8")
    assert upd.check(tmp_path)["status"] == "unknown"
    (d / "installed.json").write_text(json.dumps({"version": "0.1.0", "python": "py"}), encoding="utf-8")
    r = upd.check(tmp_path)
    assert r["status"] == "unknown" and "source" in r["reason"]
