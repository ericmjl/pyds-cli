"""Tests for `pyds project` commands."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from cookiecutter.exceptions import FailedHookException
from typer.testing import CliRunner

from pyds.cli import project as project_module


def test_project_init_uses_default_cookiecutter_template() -> None:
    """`project init` calls cookiecutter with the cookiecutter-python-project URL."""
    with patch.object(project_module, "cookiecutter") as mock_cookiecutter:
        runner = CliRunner(mix_stderr=True)
        # Single-command Typer app: invoke with options only, not `init`.
        result = runner.invoke(project_module.app, [])
        assert result.exit_code == 0, result.output
        mock_cookiecutter.assert_called_once()
        url = mock_cookiecutter.call_args[0][0]
        assert "cookiecutter-python-project" in url
        assert mock_cookiecutter.call_args[1].get("accept_hooks") is True


def test_project_init_respects_template_flag() -> None:
    """`--template` overrides the default template."""
    with patch.object(project_module, "cookiecutter") as mock_cookiecutter:
        runner = CliRunner(mix_stderr=True)
        result = runner.invoke(
            project_module.app,
            ["--template", "https://example.com/tpl.git"],
        )
        assert result.exit_code == 0
        mock_cookiecutter.assert_called_once_with(
            "https://example.com/tpl.git",
            accept_hooks=True,
            keep_project_on_failure=True,
        )


def test_project_init_skip_hooks() -> None:
    """`--skip-hooks` passes accept_hooks=False to cookiecutter."""
    with patch.object(project_module, "cookiecutter") as mock_cookiecutter:
        runner = CliRunner(mix_stderr=True)
        result = runner.invoke(project_module.app, ["--skip-hooks"])
        assert result.exit_code == 0
        mock_cookiecutter.assert_called_once()
        assert mock_cookiecutter.call_args[1]["accept_hooks"] is False
        assert mock_cookiecutter.call_args[1]["keep_project_on_failure"] is True


def test_project_init_with_hooks_skips_pyds_github_prompt() -> None:
    """With hooks enabled, pyds should not run its fallback GitHub flow."""
    with (
        patch.object(project_module, "cookiecutter") as mock_cookiecutter,
        patch.object(project_module, "is_gh_installed") as mock_is_gh_installed,
        patch.object(project_module.typer, "confirm") as mock_confirm,
        patch.object(project_module, "create_github_repo") as mock_create_github_repo,
    ):
        runner = CliRunner()
        result = runner.invoke(project_module.app, [])

        assert result.exit_code == 0
        mock_cookiecutter.assert_called_once()
        mock_is_gh_installed.assert_not_called()
        mock_confirm.assert_not_called()
        mock_create_github_repo.assert_not_called()


def test_project_init_keeps_project_when_hook_fails(
    tmp_path: Path, monkeypatch
) -> None:
    """A failed post-generation hook keeps the project and says where it is.

    Cookiecutter deletes the generated project on a hook failure unless told
    otherwise. By then the project may hold a finished `pixi install`, so the
    default is destructive. pyds must keep it, point at it, and exit non-zero.
    """
    monkeypatch.chdir(tmp_path)

    def failing_cookiecutter(*args, **kwargs):
        """Stand in for cookiecutter: create the project dir, then fail like a hook."""
        assert kwargs["keep_project_on_failure"] is True
        # The hook generates the project before it fails, so the directory exists.
        (tmp_path / "new-project").mkdir()
        raise FailedHookException("Hook script failed (exit status: 1)")

    with patch.object(project_module, "cookiecutter", side_effect=failing_cookiecutter):
        runner = CliRunner(mix_stderr=True)
        result = runner.invoke(project_module.app, [])

    assert result.exit_code == 1
    assert "generated project was kept" in result.output
    # Rich wraps long paths to the terminal width, so compare without whitespace.
    squashed = "".join(result.output.split())
    assert f"Projectkeptat:{tmp_path / 'new-project'}" in squashed
