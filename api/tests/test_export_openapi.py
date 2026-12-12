from pathlib import Path

import pytest

from api.export_openapi import main, render_spec


def test_writes_spec_with_jobs_routes(tmp_path: Path) -> None:
    out = tmp_path / "nested" / "openapi.json"
    main(["--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert text == render_spec()
    assert '"/api/v1/jobs/{job_id}"' in text


def test_check_passes_when_up_to_date(tmp_path: Path) -> None:
    out = tmp_path / "openapi.json"
    main(["--out", str(out)])
    main(["--check", "--out", str(out)])  # no SystemExit


def test_check_ignores_crlf(tmp_path: Path) -> None:
    out = tmp_path / "openapi.json"
    out.write_bytes(render_spec().replace("\n", "\r\n").encode())
    main(["--check", "--out", str(out)])


@pytest.mark.parametrize("content", [None, "{}\n"])
def test_check_fails_when_missing_or_stale(tmp_path: Path, content: str | None) -> None:
    out = tmp_path / "openapi.json"
    if content is not None:
        out.write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["--check", "--out", str(out)])
    assert exc.value.code == 1
    if content is not None:
        assert out.read_text(encoding="utf-8") == content  # --check never writes
