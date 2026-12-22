"""Tests for docs/build_pdf.py (markdown design document -> PDF)."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from PIL import Image

MODULE_PATH = Path(__file__).resolve().parents[1] / "docs" / "build_pdf.py"


def _load_module() -> ModuleType:
    """Import docs/build_pdf.py by path, since docs/ is not a package."""
    spec = importlib.util.spec_from_file_location("build_pdf", MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_pdf"] = module
    spec.loader.exec_module(module)
    return module


bp = _load_module()


def _write_png(path: Path, size: tuple[int, int] = (40, 20)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 30, 30)).save(path)
    return path


def _write_fake_pdf(path: Path) -> None:
    path.write_bytes(b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n")


# --- title -----------------------------------------------------------------------------------------------------

def test_extract_title_returns_first_level_one_heading() -> None:
    # Arrange
    text = "intro\n## not this\n# 설계 설명서 #\n# second\n"

    # Act
    title = bp.extract_title(text)

    # Assert
    assert title == "설계 설명서"


def test_extract_title_uses_fallback_when_no_level_one_heading() -> None:
    assert bp.extract_title("## only a subheading\n", fallback="design.md") == "design.md"


def test_strip_title_removes_only_the_first_heading() -> None:
    # Arrange
    text = "# Title\n\nbody\n\n# Later\n"

    # Act
    stripped = bp.strip_title(text)

    # Assert
    assert "# Title" not in stripped
    assert "# Later" in stripped
    assert text.startswith("# Title")  # input untouched


# --- HTML conversion -------------------------------------------------------------------------------------------

def test_markdown_to_html_renders_table_with_header_and_short_cell_class() -> None:
    # Arrange
    text = "| 항목 | 설명 |\n|---|---|\n| 질량 | 이 값은 열두 글자를 훨씬 넘는 긴 설명 문장이다 |\n"

    # Act
    body = bp.markdown_to_html(text)

    # Assert
    assert "<table>" in body and "<thead>" in body
    assert '<th class="short">항목</th>' in body
    assert '<td class="short">질량</td>' in body
    assert "<td>이 값은 열두 글자를" in body


def test_markdown_to_html_renders_checkbox_list_items_as_boxes() -> None:
    # Arrange
    text = "- [ ] 할 일\n- [x] 끝난 일\n- 보통 항목\n"

    # Act
    body = bp.markdown_to_html(text)

    # Assert
    assert '<li class="task"><span class="checkbox"></span>할 일' in body
    assert '<span class="checkbox checked"></span>끝난 일' in body
    assert "<li>보통 항목</li>" in body
    assert "[ ]" not in body


def test_markdown_to_html_keeps_relative_links_as_plain_text() -> None:
    # Arrange
    text = "See [전장 설계](../electrical/electrical_design.md) and [site](https://example.org).\n"

    # Act
    body = bp.markdown_to_html(text)

    # Assert
    assert '<span class="xref">전장 설계</span>' in body
    assert "electrical_design.md" not in body
    assert '<a href="https://example.org">site</a>' in body


def test_markdown_to_html_wraps_fenced_code_in_pre() -> None:
    body = bp.markdown_to_html("```bash\npython -m cad.base   # 주석\n```\n")

    assert "<pre><code" in body and "# 주석" in body


def test_normalize_list_indent_moves_short_nested_items_to_four_spaces() -> None:
    # Arrange
    text = "1. parent\n   - child a\n  - child b\n\n```\n  - not a list\n```\n  - orphan after fence\n"

    # Act
    result = bp.normalize_list_indent(text)

    # Assert
    lines = result.split("\n")
    assert lines[1] == "    - child a"
    assert lines[2] == "    - child b"
    assert lines[5] == "  - not a list"
    assert lines[7] == "  - orphan after fence"


def test_markdown_to_html_nests_three_space_sublist_under_ordered_item() -> None:
    body = bp.markdown_to_html("1. **parent**\n   - child\n2. next\n")

    assert "<ol>" in body and "<ul>" in body
    assert body.index("<ul>") < body.index("next")


# --- images ----------------------------------------------------------------------------------------------------

def test_embed_images_resolves_relative_paths_against_markdown_folder(tmp_path: Path) -> None:
    # Arrange
    picture = _write_png(tmp_path / "out" / "renders" / "a b.png")
    base_dir = tmp_path / "docs"
    base_dir.mkdir()
    body = '<p><img alt="x" src="../out/renders/a%20b.png" /></p>'

    # Act
    result = bp.embed_images(body, base_dir)

    # Assert
    assert picture.resolve().as_uri() in result


def test_embed_images_leaves_external_sources_alone(tmp_path: Path) -> None:
    body = '<img alt="" src="https://example.org/x.png" /><img src="data:image/png;base64,AAAA" />'

    assert bp.embed_images(body, tmp_path) == body


def test_embed_images_lists_every_missing_picture(tmp_path: Path) -> None:
    # Arrange
    body = '<img alt="a" src="missing_one.png" /><img alt="b" src="sub/missing_two.png" />'

    # Act
    with pytest.raises(bp.MissingImageError) as caught:
        bp.embed_images(body, tmp_path)

    # Assert
    message = str(caught.value)
    assert "2 referenced image(s) not found" in message
    assert "missing_one.png" in message and "missing_two.png" in message
    assert len(caught.value.missing) == 2


def test_wrap_figures_turns_lone_image_paragraph_into_captioned_figure() -> None:
    result = bp.wrap_figures('<p><img alt="배선도" src="file:///x.png" /></p>')

    assert result == '<figure><img alt="배선도" src="file:///x.png" /><figcaption>배선도</figcaption></figure>'


def test_build_html_has_title_block_stylesheet_and_embedded_figure(tmp_path: Path) -> None:
    # Arrange
    _write_png(tmp_path / "pic.png")
    text = "# 문서 <제목>\n\n본문\n\n![그림](pic.png)\n"

    # Act
    document = bp.build_html(text, tmp_path, "design.md")

    # Assert
    assert "<title>문서 &lt;제목&gt;</title>" in document
    assert '<header class="title-block"><h1>문서 &lt;제목&gt;</h1><p class="meta">design.md</p></header>' in document
    assert "@page" in document and "Malgun Gothic" in document
    assert "<figure>" in document and (tmp_path / "pic.png").resolve().as_uri() in document
    assert document.count("<h1>") == 1


# --- browser handling ------------------------------------------------------------------------------------------

def test_find_browser_raises_clear_error_when_nothing_is_installed(tmp_path: Path) -> None:
    # Arrange
    candidates = (tmp_path / "msedge.exe", tmp_path / "chrome.exe")

    # Act / Assert
    with pytest.raises(bp.BrowserNotFoundError, match="No Edge or Chrome executable found"):
        bp.find_browser(candidates)


def test_find_browser_returns_first_existing_candidate(tmp_path: Path) -> None:
    # Arrange
    chrome = tmp_path / "chrome.exe"
    chrome.write_bytes(b"")

    # Act
    found = bp.find_browser((tmp_path / "msedge.exe", chrome))

    # Assert
    assert found == chrome


def test_browser_command_prints_headless_with_throwaway_profile(tmp_path: Path) -> None:
    command = bp.browser_command(Path("edge.exe"), tmp_path / "d.html", tmp_path / "d.pdf", tmp_path / "prof")

    assert "--headless" in command and "--no-pdf-header-footer" in command
    assert f"--user-data-dir={tmp_path / 'prof'}" in command
    assert command[-1].startswith("file:///")


def test_is_complete_pdf_rejects_empty_and_truncated_files(tmp_path: Path) -> None:
    # Arrange
    empty, truncated, good = tmp_path / "e.pdf", tmp_path / "t.pdf", tmp_path / "g.pdf"
    empty.write_bytes(b"")
    truncated.write_bytes(b"%PDF-1.4\npartial")
    _write_fake_pdf(good)

    # Act / Assert
    assert not bp.is_complete_pdf(tmp_path / "absent.pdf")
    assert not bp.is_complete_pdf(empty)
    assert not bp.is_complete_pdf(truncated)
    assert bp.is_complete_pdf(good)


def test_wait_for_pdf_gives_up_after_timeout(tmp_path: Path) -> None:
    assert bp.wait_for_pdf(tmp_path / "never.pdf", timeout_s=0.05, poll_s=0.01) is False


def test_print_to_pdf_copies_browser_output_to_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        target = next(arg for arg in command if arg.startswith("--print-to-pdf="))
        _write_fake_pdf(Path(target.split("=", 1)[1]))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(bp.subprocess, "run", fake_run)
    work = tmp_path / "work"
    work.mkdir()

    # Act
    result = bp.print_to_pdf("<html></html>", tmp_path / "out" / "doc.pdf", Path("edge.exe"), work)

    # Assert
    assert result.read_bytes().startswith(b"%PDF")
    assert (work / "document.html").read_text(encoding="utf-8") == "<html></html>"


def test_print_to_pdf_raises_when_browser_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 21, "", "crash detail")

    monkeypatch.setattr(bp.subprocess, "run", fake_run)
    monkeypatch.setattr(bp, "BROWSER_TIMEOUT_S", 0)

    # Act / Assert
    with pytest.raises(bp.PdfBuildError, match="exited with 21.*\n.*crash detail"):
        bp.print_to_pdf("<html></html>", tmp_path / "doc.pdf", Path("edge.exe"), tmp_path)
    assert not (tmp_path / "doc.pdf").exists()


# --- command line ----------------------------------------------------------------------------------------------

def test_parse_args_defaults_to_design_md_and_design_pdf() -> None:
    args = bp.parse_args([])

    assert args.source == bp.DOCS_DIR / "design.md"
    assert args.output == bp.DOCS_DIR / "design.pdf"
    assert args.html is None


def test_main_returns_error_code_when_an_image_is_missing(tmp_path: Path) -> None:
    # Arrange
    source = tmp_path / "doc.md"
    source.write_text("# T\n\n![x](nope.png)\n", encoding="utf-8")

    # Act
    code = bp.main([str(source), str(tmp_path / "doc.pdf")])

    # Assert
    assert code == 1
    assert not (tmp_path / "doc.pdf").exists()


def test_main_saves_html_copy_and_reports_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    source = tmp_path / "doc.md"
    source.write_text("# 제목\n\n본문\n", encoding="utf-8")
    html_copy = tmp_path / "doc.html"

    def fake_print(html_text: str, output: Path, browser: Path, work_dir: Path) -> Path:
        _write_fake_pdf(output)
        return output

    monkeypatch.setattr(bp, "print_to_pdf", fake_print)
    monkeypatch.setattr(bp, "find_browser", lambda: Path("edge.exe"))

    # Act
    code = bp.main([str(source), str(tmp_path / "doc.pdf"), "--html", str(html_copy)])

    # Assert
    assert code == 0
    assert "<h1>제목</h1>" in html_copy.read_text(encoding="utf-8")


# --- end to end ------------------------------------------------------------------------------------------------

def _browser_or_none() -> Path | None:
    try:
        return bp.find_browser()
    except bp.BrowserNotFoundError:
        return None


@pytest.mark.skipif(_browser_or_none() is None, reason="no Edge or Chrome installed to print the PDF")
def test_build_pdf_end_to_end_writes_a_real_pdf(tmp_path: Path) -> None:
    # Arrange
    _write_png(tmp_path / "img" / "pic.png", size=(120, 80))
    source = tmp_path / "docs" / "small.md"
    source.parent.mkdir()
    source.write_text(
        "# 작은 문서\n\n본문 한 줄.\n\n| 가 | 나 |\n|---|---|\n| 1 | 2 |\n\n- [ ] 할 일\n\n![그림](../img/pic.png)\n",
        encoding="utf-8",
    )
    output = tmp_path / "small.pdf"

    # Act
    result = bp.build_pdf(source, output)

    # Assert
    assert result == output.resolve()
    assert output.read_bytes()[:4] == b"%PDF"
    assert output.stat().st_size > 1000
