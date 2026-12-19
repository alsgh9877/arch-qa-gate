from __future__ import annotations

import json

from tools import verify_localization as loc


def write(path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def test_json_locale_missing_and_placeholder() -> None:
    base = loc.LocaleData(entries={"greet": "Hello {name}", "bye": "Bye"})
    target = loc.LocaleData(entries={"greet": "안녕하세요"})
    findings = loc.compare_locales(base, target)
    codes = {f.code for f in findings}
    assert "MISSING_KEY" in codes
    assert "PLACEHOLDER_MISMATCH" in codes


def test_json_locale_passes() -> None:
    base = loc.LocaleData(entries={"greet": "Hello {name}"})
    target = loc.LocaleData(entries={"greet": "안녕하세요 {name}"})
    assert loc.compare_locales(base, target) == []


def test_identical_value_warns() -> None:
    base = loc.LocaleData(entries={"brand": "ActivityWatch"})
    target = loc.LocaleData(entries={"brand": "ActivityWatch"})
    findings = loc.compare_locales(base, target)
    assert findings[0].code == "UNTRANSLATED"


def test_load_json_flattens(tmp_path) -> None:
    path = tmp_path / "ko.json"
    write(path, json.dumps({"a": {"b": "값"}, "c": "값2"}, ensure_ascii=False))
    data = loc.load_json_locale(path)
    assert data.entries == {"a.b": "값", "c": "값2"}


def test_load_po(tmp_path) -> None:
    path = tmp_path / "ko.po"
    write(
        path,
        'msgid ""\nmsgstr ""\n\nmsgid "Hello"\nmsgstr "안녕하세요"\n\nmsgid "Bye"\nmsgstr ""\n',
    )
    data = loc.load_po(path)
    assert data.entries["Hello"] == "안녕하세요"
    assert data.entries["Bye"] == ""


def test_load_go_i18n_and_struct(tmp_path) -> None:
    struct = tmp_path / "english.go"
    write(struct, 'type TranslationSet struct {\n\tQuit string\n\tMenu string\n}\n')
    target = tmp_path / "korean.go"
    write(target, 'func koreanSet() TranslationSet {\n\treturn TranslationSet{\n\t\tQuit: "종료",\n\t}\n}\n')
    data = loc.load_go_i18n(target)
    assert data.entries["Quit"] == "종료"
    fields = loc.go_struct_fields(struct)
    assert fields == ["Quit", "Menu"]


def test_load_js_locale(tmp_path) -> None:
    path = tmp_path / "ko-locales.js"
    write(path, 'export const ko = {\n  "Hello": "안녕",\n  "Bye": "잘 가",\n};\n')
    data = loc.load_js_locale(path)
    assert data.entries["Hello"] == "안녕"
    assert len(data.entries) == 2


def test_self_check_placeholder(tmp_path) -> None:
    path = tmp_path / "ko-locales.js"
    write(path, 'export const ko = {\n  "Hi {name}": "안녕하세요",\n};\n')
    data = loc.load_js_locale(path)
    findings = loc.self_check(data)
    assert findings[0].code == "SELF_PLACEHOLDER_MISMATCH"


def test_cli_passes_on_good_json(tmp_path) -> None:
    base = tmp_path / "en.json"
    target = tmp_path / "ko.json"
    write(base, json.dumps({"greet": "Hello {name}"}))
    write(target, json.dumps({"greet": "안녕 {name}"}, ensure_ascii=False))
    code = loc.main(["--format", "json", "--base", str(base), "--target", str(target)])
    assert code == 0


def test_cli_fails_on_missing_key(tmp_path) -> None:
    base = tmp_path / "en.json"
    target = tmp_path / "ko.json"
    write(base, json.dumps({"a": "A", "b": "B"}))
    write(target, json.dumps({"a": "가"}, ensure_ascii=False))
    code = loc.main(["--format", "json", "--base", str(base), "--target", str(target)])
    assert code == 1
