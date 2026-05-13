import zipfile

import pytest

from backend.fix_writer import _sanitize_filename, write_fix_pack


class TestSanitizeFilename:
    @pytest.mark.parametrize("attack", [
        "../etc/passwd",
        "../../secret",
        "/etc/passwd",
        "/absolute",
        "~/.ssh/id_rsa",
        "foo/../../etc/passwd",
        "foo/../bar",
        "foo/./bar.sql",
        "a\\..\\b",
        "foo/bar baz.sql",  # space
        "foo/bar;rm.sql",  # semicolon
        "foo/bar|pipe.sql",
        "foo/$dollar.sql",
        "",
        "/",
        ".",
        "..",
    ])
    def test_rejects_attacks(self, attack):
        assert _sanitize_filename(attack) is None, f"Should reject: {attack!r}"

    @pytest.mark.parametrize("safe", [
        "foo",
        "foo.sql",
        "indexes/composite.sql",
        "middleware/cors.py",
        "security/csp.conf",
        "dockerfile/Dockerfile",
        "foo/bar/baz.py",
        "a.b.c.sql",
        "with_underscore.py",
        "with-hyphen.py",
        "UPPER.SQL",
        "foo/.hidden.sh",  # dotfile in dir — allowed since segment is .hidden.sh
    ])
    def test_accepts_safe_paths(self, safe):
        assert _sanitize_filename(safe) is not None, f"Should accept: {safe!r}"


class TestWriteFixPack:
    def _fix(self, filename: str, content: str = "-- test"):
        return {
            "filename": filename,
            "language": "sql",
            "category": "database",
            "addresses": "Test issue",
            "description": "Test fix",
            "content": content,
        }

    def test_writes_safe_files(self, tmp_path):
        pack = {
            "summary": "2 test fixes",
            "fixes": [
                self._fix("indexes/a.sql", "CREATE INDEX a;"),
                self._fix("middleware/b.py", "def f(): pass"),
            ],
        }
        fix_dir, zip_path, written = write_fix_pack(pack, "TestProject", "strict", tmp_path)

        assert (fix_dir / "indexes/a.sql").read_text() == "CREATE INDEX a;"
        assert (fix_dir / "middleware/b.py").read_text() == "def f(): pass"
        assert (fix_dir / "README.md").exists()
        assert "indexes/a.sql" in written
        assert "middleware/b.py" in written
        assert "README.md" in written

    def test_drops_malicious_filenames(self, tmp_path):
        pack = {
            "summary": "test",
            "fixes": [
                self._fix("../etc/passwd", "NOPE"),
                self._fix("/absolute/file", "NOPE"),
                self._fix("indexes/safe.sql", "ok"),
            ],
        }
        fix_dir, _, written = write_fix_pack(pack, "P", "strict", tmp_path)

        # Only the safe file (plus README) should be written
        assert "indexes/safe.sql" in written
        assert "README.md" in written
        for w in written:
            assert ".." not in w
            assert not w.startswith("/")

        # And no file should have escaped fix_dir
        for f in fix_dir.rglob("*"):
            if f.is_file():
                # Resolve and verify path is still inside fix_dir
                assert fix_dir.resolve() in f.resolve().parents or f.parent.resolve() == fix_dir.resolve()

    def test_readme_lists_fixes_by_category(self, tmp_path):
        pack = {
            "summary": "Test summary text",
            "fixes": [
                self._fix("indexes/a.sql"),
                self._fix("middleware/b.py"),
            ],
        }
        pack["fixes"][1]["category"] = "tenant"
        fix_dir, _, _ = write_fix_pack(pack, "P", "strict", tmp_path)

        readme = (fix_dir / "README.md").read_text()
        assert "Test summary text" in readme
        assert "indexes/a.sql" in readme
        assert "middleware/b.py" in readme
        assert "### database" in readme
        assert "### tenant" in readme

    def test_zip_contains_all_files(self, tmp_path):
        pack = {
            "summary": "test",
            "fixes": [self._fix("indexes/a.sql")],
        }
        _, zip_path, written = write_fix_pack(pack, "P", "strict", tmp_path)

        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
        # Each entry inside the zip is prefixed with the fix_dir name
        assert any("indexes/a.sql" in n for n in names)
        assert any("README.md" in n for n in names)
