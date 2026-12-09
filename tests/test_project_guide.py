import pytest

from app.services import project_guide as guide


def test_code_definition_and_actual_call(tmp_path, monkeypatch):
    (tmp_path / 'app').mkdir()
    (tmp_path / 'app' / 'one.py').write_text('def unique():\n    return 1\n', encoding='utf-8')
    (tmp_path / 'app' / 'two.py').write_text('from app.one import unique\nunique()\n', encoding='utf-8')
    monkeypatch.setattr(guide, 'ROOT', tmp_path)
    result = guide.inspect_project_code('app/one.py::unique')
    assert 'app/one.py:1' in result
    assert 'app/two.py:2' in result


def test_code_boundaries_unknown_and_ambiguity(tmp_path, monkeypatch):
    (tmp_path / 'app').mkdir()
    for name in ('one.py', 'two.py'):
        (tmp_path / 'app' / name).write_text('def duplicate():\n    pass\n', encoding='utf-8')
    monkeypatch.setattr(guide, 'ROOT', tmp_path)
    assert 'one.py' in guide.inspect_project_code('duplicate')
    assert 'one.py:1' not in guide.inspect_project_code('missing_symbol')
    assert 'one.py:1' not in guide.inspect_project_code('../outside.py')


def test_archive_purpose_and_ambiguity(tmp_path, monkeypatch):
    for path in ('course/screenshots', 'course/figures', 'course/test-evidence', 'docs/show'):
        (tmp_path / path).mkdir(parents=True)
    monkeypatch.setattr(guide, 'ROOT', tmp_path)
    for purpose, expected in [('课程运行截图', 'course/screenshots'), ('README 演示动图', 'docs/show'), ('课程架构图', 'course/figures'), ('验收原始结果', 'course/test-evidence')]:
        assert expected in guide.recommend_archive('same.png', purpose)
    result = guide.recommend_archive('unknown.png')
    assert '用途' in result and '建议目录' not in result
    assert not list(tmp_path.rglob('*.png'))


def test_archive_precedents_follow_directory_changes(tmp_path, monkeypatch):
    target = tmp_path / 'course' / 'screenshots'
    target.mkdir(parents=True)
    monkeypatch.setattr(guide, 'ROOT', tmp_path)
    (target / 'sample-one.png').write_text('one', encoding='utf-8')
    assert '建议目录' not in guide.recommend_archive('sample-three.png')
    (target / 'sample-two.png').write_text('two', encoding='utf-8')
    assert 'course/screenshots' in guide.recommend_archive('sample-three.png')
    (target / 'sample-two.png').unlink()
    assert '建议目录' not in guide.recommend_archive('sample-three.png')


def test_code_ignores_shadowed_name_and_follows_lambda(tmp_path, monkeypatch):
    app = tmp_path / "app"
    app.mkdir()
    (app / "one.py").write_text("def lookup(): pass\n", encoding="utf-8")
    (app / "two.py").write_text(
        "from app.one import lookup as find\n"
        "callback = lambda: find()\n"
        "def unrelated(find):\n    find()\n", encoding="utf-8"
    )
    monkeypatch.setattr(guide, "ROOT", tmp_path)
    result = guide.inspect_project_code("lookup")
    assert "app/two.py:2" in result and "app/two.py:4" not in result


def test_frontend_module_checks_current_checkout(tmp_path, monkeypatch):
    src = tmp_path / "frontend" / "src"
    src.mkdir(parents=True)
    (src / "App.vue").write_text("<template><main/></template>", encoding="utf-8")
    main = src / "main.js"
    main.write_text("import App from './App.vue'\n", encoding="utf-8")
    monkeypatch.setattr(guide, "ROOT", tmp_path)
    assert "frontend/src/main.js:1" in guide.inspect_project_code("App.vue")
    main.write_text("// import removed\n", encoding="utf-8")
    assert "frontend/src/main.js:" not in guide.inspect_project_code("App.vue")


def test_guide_intent_keeps_general_questions_on_normal_route():
    assert guide.project_guide_intent("useAuth 有什么用？") == "code"
    assert guide.project_guide_intent("图1.png 放哪里？") == "archive"
    assert guide.project_guide_intent("Redis 有什么用？") == ""


def test_missing_archive_directory_is_reported(tmp_path, monkeypatch):
    target = tmp_path / "course" / "screenshots"
    target.mkdir(parents=True)
    (target / "shot_home.png").touch()
    monkeypatch.setattr(guide, "ROOT", tmp_path)
    result = guide.recommend_archive("shot_home.png", "README 演示动图")
    assert "docs/show" in result and "未找到" in result and "建议目录" not in result


@pytest.fixture
def screenshot_project(tmp_path, monkeypatch):
    for directory in ("course/screenshots", "course/submission", "docs/show"):
        (tmp_path / directory).mkdir(parents=True)
    for name in ("shot_login.png", "shot_home.png"):
        (tmp_path / "course/screenshots" / name).touch()
    monkeypatch.setattr(guide, "ROOT", tmp_path)


@pytest.mark.parametrize(("purpose", "expected"), [
    ("给老师上交的最终附件", "course/submission"),
    ("这是运行截图，随结课材料一并交给任课老师", "course/submission"),
    ("把这张截图打包提交", "course/submission"),
    ("README 演示动图", "docs/show"),
    ("把运行截图插进仓库的说明页，给读者看操作步骤", "docs/show"),
    ("配在 README 里给用户看", "docs/show"),
    ("不是交给老师，而是放进 README 里展示", "docs/show"),
    ("不用于 README 演示，只是交给任课老师的结课作业", "course/submission"),
    ("课程验收", "course/screenshots"),
    ("shot_preview.png 应该放在哪个目录？", "course/screenshots"),
    ("", "course/screenshots"),
])
def test_same_filename_different_purposes(screenshot_project, purpose, expected):
    result = guide.recommend_archive("shot_preview.png", purpose)
    assert result.startswith(f"建议目录：{expected}/\n")


@pytest.mark.parametrize("purpose", [
    "放在项目首页展示操作步骤", "准备在项目主页给大家看操作流程", "用于首页展示的运行截图",
])
def test_homepage_and_screenshot_precedent_require_one_choice(screenshot_project, purpose):
    result = guide.recommend_archive("shot_preview.png", purpose)
    assert "建议目录" not in result
    assert "README" in result and "课程" in result and result.count("？") == 1


def test_unknown_purpose_does_not_silently_fall_back(screenshot_project):
    result = guide.recommend_archive("shot_preview.png", "给外部合作人审核")
    assert "建议目录" not in result and "？" in result


def test_two_explicit_destinations_require_clarification(screenshot_project):
    result = guide.recommend_archive("shot_preview.png", "既要配在 README 里，又要作为最终附件交给老师")
    assert "建议目录" not in result
    assert "docs/show" in result and "course/submission" in result
