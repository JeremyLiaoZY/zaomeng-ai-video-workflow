from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.cost_authorization import (
    PAID_IMAGE_ENV,
    PAID_PROVIDER_ENV,
    paid_image_authorization_status,
    paid_provider_authorization_status,
)


class CostAuthorizationStrictIntTests(unittest.TestCase):
    """Numeric limits in a spend authorization must be real integers.

    JSON true used to pass as max_attempts 1 because bool is an int
    subclass, and 3.9 was silently truncated to 3. A malformed grant
    must fail closed instead of being coerced into a valid one.
    """

    def _write_image_record(self, project: Path, max_attempts: object) -> None:
        runtime = project / "05_runtime"
        runtime.mkdir(parents=True, exist_ok=True)
        (runtime / "cost_authorization.json").write_text(
            json.dumps(
                {
                    "authorization_id": "auth-test",
                    "status": "approved",
                    "operation": "image_generation",
                    "model": "gpt-image-2",
                    "max_attempts": max_attempts,
                    "approved_by": "user",
                }
            ),
            encoding="utf-8",
        )

    def _image_status(self, project: Path) -> dict:
        return paid_image_authorization_status(
            project,
            model="gpt-image-2",
            authorization_id="auth-test",
            environ={PAID_IMAGE_ENV: "1"},
        )

    def test_image_max_attempts_must_be_a_real_integer(self) -> None:
        for bad_value in (True, 2.0, 2.9, "2"):
            with self.subTest(max_attempts=bad_value):
                with tempfile.TemporaryDirectory() as temp_dir:
                    project = Path(temp_dir)
                    self._write_image_record(project, bad_value)
                    status = self._image_status(project)
                    self.assertFalse(status["allowed"], status)

    def test_image_integer_max_attempts_still_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            self._write_image_record(project, 2)
            status = self._image_status(project)
            self.assertTrue(status["allowed"], status)
            self.assertEqual(status["max_attempts"], 2)

    def _write_provider_record(
        self, project: Path, max_jobs: object, max_attempts: object
    ) -> None:
        runtime = project / "05_runtime"
        runtime.mkdir(parents=True, exist_ok=True)
        (runtime / "provider_cost_authorization.json").write_text(
            json.dumps(
                {
                    "authorization_id": "auth-test",
                    "status": "approved",
                    "approved_by": "user",
                    "valid_until": "2999-01-01T00:00:00Z",
                    "grants": [
                        {
                            "operation": "video_generation",
                            "provider_id": "provider-a",
                            "max_jobs": max_jobs,
                            "max_attempts": max_attempts,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    def _provider_status(self, project: Path, **overrides: object) -> dict:
        kwargs = {
            "operation": "video_generation",
            "provider_id": "provider-a",
            "authorization_id": "auth-test",
            "environ": {PAID_PROVIDER_ENV: "1"},
        }
        kwargs.update(overrides)
        return paid_provider_authorization_status(project, **kwargs)

    def test_provider_limits_must_be_real_integers(self) -> None:
        for max_jobs, max_attempts in ((True, 2), (10.9, 2), (10, 3.9), ("10", 2)):
            with self.subTest(max_jobs=max_jobs, max_attempts=max_attempts):
                with tempfile.TemporaryDirectory() as temp_dir:
                    project = Path(temp_dir)
                    self._write_provider_record(project, max_jobs, max_attempts)
                    status = self._provider_status(project)
                    self.assertFalse(status["allowed"], status)

    def test_provider_request_counts_must_be_real_integers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            self._write_provider_record(project, 10, 2)
            for overrides in (
                {"requested_jobs": True},
                {"requested_jobs": 1.5},
                {"requested_attempts": True},
                {"requested_attempts": 1.5},
            ):
                with self.subTest(**overrides):
                    status = self._provider_status(project, **overrides)
                    self.assertFalse(status["allowed"], status)

    def test_provider_integer_limits_still_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            self._write_provider_record(project, 10, 2)
            status = self._provider_status(
                project, requested_jobs=3, requested_attempts=2
            )
            self.assertTrue(status["allowed"], status)
            self.assertEqual(status["max_jobs"], 10)
            self.assertEqual(status["max_attempts"], 2)


if __name__ == "__main__":
    unittest.main()
