from pathlib import Path

from backend.file_reader import _mask_secrets, build_bundle
from backend.scanner import ScannedFile


class TestSecretMasking:
    def test_env_file_aggressive_masking(self):
        env = "DATABASE_URL=postgres://user:pass@host/db\nSECRET=actual\n# comment\nAPI_KEY=sk-real-12345"
        masked = _mask_secrets(env, aggressive_env=True)
        assert "actual" not in masked
        assert "postgres" not in masked
        assert "sk-real" not in masked
        assert "***MASKED***" in masked
        assert "# comment" in masked  # comments preserved
        assert "DATABASE_URL" in masked  # keys preserved

    def test_env_example_non_secret_lines_preserved(self):
        # Lines that don't trigger secret patterns should be preserved verbatim
        env_ex = "DEBUG=true\nPORT=8000\nAPP_NAME=my-app"
        masked = _mask_secrets(env_ex, aggressive_env=False)
        assert "DEBUG=true" in masked
        assert "PORT=8000" in masked
        assert "APP_NAME=my-app" in masked

    def test_env_example_prefixed_key_preserved_due_to_word_boundary(self):
        # The \b in the regex means API_KEY inside ANTHROPIC_API_KEY won't match
        env_ex = "ANTHROPIC_API_KEY=sk-ant-your-key-here"
        masked = _mask_secrets(env_ex, aggressive_env=False)
        # The placeholder is preserved because no pattern triggers
        assert "sk-ant-your-key-here" in masked

    def test_env_example_bare_api_key_line_is_masked(self):
        # API_KEY= at start of line DOES match (word boundary), gets masked even
        # in non-aggressive mode. This is the safe default — better to over-mask
        # an example than to leak a real key by accident.
        env_ex = "API_KEY=looks-like-a-real-key-value-here"
        masked = _mask_secrets(env_ex, aggressive_env=False)
        assert "looks-like-a-real-key-value-here" not in masked
        assert "MASKED" in masked

    def test_long_api_key_pattern_masked(self):
        code = 'API_KEY = "sk-abc123def456ghi789jkl012mno345"'
        masked = _mask_secrets(code, aggressive_env=False)
        assert "abc123def456" not in masked
        assert "MASKED" in masked

    def test_anthropic_key_pattern_masked(self):
        code = 'KEY = "sk-ant-abc123def456ghi789jkl012mno345"'
        masked = _mask_secrets(code, aggressive_env=False)
        assert "abc123def456" not in masked

    def test_aws_key_pattern_masked(self):
        code = 'AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"'
        masked = _mask_secrets(code, aggressive_env=False)
        assert "AKIAIOSFODNN7EXAMPLE" not in masked

    def test_anthropic_key_short_placeholder_preserved(self):
        # Pattern 2 (sk-[a-zA-Z0-9_-]{20,}) requires 20+ chars after sk-.
        # sk-ant-your-key-here has only 17 chars after sk-, so pattern 2 doesn't match.
        # And the word-boundary rule keeps API_KEY-inside-ANTHROPIC_API_KEY untouched.
        env_ex = "ANTHROPIC_API_KEY=sk-ant-your-key-here"
        masked = _mask_secrets(env_ex, aggressive_env=False)
        assert "sk-ant-your-key-here" in masked

    def test_password_assignment_masked(self):
        code = 'password = "SuperSecret123!"'
        masked = _mask_secrets(code, aggressive_env=False)
        assert "SuperSecret123" not in masked


class TestBuildBundle:
    def _make_scanned(self, tmp_path: Path, rels_and_content: dict[str, str]) -> list[ScannedFile]:
        files = []
        for rel, content in rels_and_content.items():
            full = tmp_path / rel
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(content, encoding="utf-8")
            files.append(ScannedFile(
                path=full,
                relative_path=rel,
                score=50,
                size_bytes=len(content),
            ))
        return files

    def test_header_includes_project_metadata(self, tmp_path):
        files = self._make_scanned(tmp_path, {"a.py": "x"})
        bundle, _ = build_bundle(
            files=files,
            project_name="My Project",
            user_context={"tech_stack": "FastAPI"},
            stack_info={"languages": ["Python"], "frameworks": [], "has_docker": False, "has_migrations": False},
        )
        assert "My Project" in bundle
        assert "Python" in bundle
        assert "FastAPI" in bundle  # from user_context

    def test_file_blocks_delimited(self, tmp_path):
        files = self._make_scanned(tmp_path, {"a.py": "content_a", "b.py": "content_b"})
        bundle, included = build_bundle(
            files=files, project_name="p", user_context={},
            stack_info={"languages": [], "frameworks": [], "has_docker": False, "has_migrations": False},
        )
        assert "=== File: a.py ===" in bundle
        assert "=== File: b.py ===" in bundle
        assert "content_a" in bundle
        assert "content_b" in bundle
        assert set(included) == {"a.py", "b.py"}

    def test_budget_respected(self, tmp_path):
        # Create one huge file that would blow past budget
        big_content = "x" * 300_000
        small_content = "small"
        files = self._make_scanned(tmp_path, {
            "big.py": big_content,
            "small.py": small_content,
        })
        bundle, included = build_bundle(
            files=files, project_name="p", user_context={},
            stack_info={"languages": [], "frameworks": [], "has_docker": False, "has_migrations": False},
        )
        # Bundle should not blow well past 200K; one file is allowed to exceed it slightly
        # since we check budget *before* writing each block.
        assert len(bundle) < 220_000

    def test_env_example_in_bundle_preserves_innocuous_lines(self, tmp_path):
        files = self._make_scanned(tmp_path, {
            ".env.example": "ANTHROPIC_API_KEY=sk-ant-your-key-here\nDEBUG=true\nPORT=8000",
        })
        bundle, _ = build_bundle(
            files=files, project_name="p", user_context={},
            stack_info={"languages": [], "frameworks": [], "has_docker": False, "has_migrations": False},
        )
        # Innocuous lines passed through; placeholder key preserved
        assert "DEBUG=true" in bundle
        assert "PORT=8000" in bundle
        assert "sk-ant-your-key-here" in bundle

    def test_env_in_bundle_aggressively_masked(self, tmp_path):
        files = self._make_scanned(tmp_path, {".env": "SECRET=real-value"})
        bundle, _ = build_bundle(
            files=files, project_name="p", user_context={},
            stack_info={"languages": [], "frameworks": [], "has_docker": False, "has_migrations": False},
        )
        assert "real-value" not in bundle
        assert "MASKED" in bundle
