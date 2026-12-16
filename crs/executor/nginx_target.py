"""Isolated local Docker-based NGINX target manager."""

from __future__ import annotations

import http.client
import logging
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from crs.core.models import TargetConfig, TargetMetadata

logger = logging.getLogger(__name__)


class DockerUnavailableError(RuntimeError):
    """Raised when Docker CLI or daemon is not accessible."""


class NginxTargetManager:
    """Manages an isolated local Docker NGINX container bound to 127.0.0.1."""

    def __init__(
        self,
        config: TargetConfig,
        docker_context: Optional[Path] = None,
    ) -> None:
        self.config = config
        self.docker_context = (
            docker_context
            if docker_context is not None
            else Path(__file__).resolve().parents[2] / "docker" / "nginx"
        )
        self._container_id: Optional[str] = None

    @staticmethod
    def is_docker_available() -> bool:
        """Return True if the docker CLI is on PATH and the daemon responds."""
        if shutil.which("docker") is None:
            return False
        try:
            proc = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def _run_docker(self, args: list[str], timeout: float = 120.0) -> subprocess.CompletedProcess[str]:
        if shutil.which("docker") is None:
            raise DockerUnavailableError("Docker CLI not found on PATH.")
        return subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def build_image(self) -> None:
        """Build the isolated local NGINX image for the configured version."""
        if not self.docker_context.is_dir():
            raise FileNotFoundError(f"Docker context not found: {self.docker_context}")
        proc = self._run_docker(
            [
                "build",
                "--build-arg",
                f"NGINX_VERSION={self.config.nginx_version}",
                "-t",
                self.config.image_name,
                str(self.docker_context),
            ],
            timeout=300.0,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to build NGINX image: {proc.stderr.strip()}")
        logger.info("Built NGINX target image %s", self.config.image_name)

    def start(self) -> TargetMetadata:
        """Build (if needed) and start the local NGINX container, waiting until healthy."""
        if not self.is_docker_available():
            raise DockerUnavailableError("Docker daemon is unavailable.")

        self.stop()
        self.build_image()

        proc = self._run_docker(
            [
                "run",
                "-d",
                "--rm",
                "--name",
                self.config.container_name,
                "-p",
                f"{self.config.host}:{self.config.http2_port}:8080",
                "-p",
                f"{self.config.host}:{self.config.health_port}:8081",
                self.config.image_name,
            ],
            timeout=30.0,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to start NGINX container: {proc.stderr.strip()}")

        self._container_id = proc.stdout.strip()
        deadline = time.monotonic() + self.config.startup_timeout_seconds
        healthy = False
        while time.monotonic() < deadline:
            if self.health_check():
                healthy = True
                break
            time.sleep(0.25)

        if not healthy:
            logs = self.collect_logs(tail=50)
            self.stop()
            raise RuntimeError(
                f"NGINX target failed health check within {self.config.startup_timeout_seconds}s.\nLogs:\n{logs}"
            )

        return self.inspect_metadata()

    def health_check(self) -> bool:
        """Verify the NGINX HTTP/1.1 health endpoint responds with 200."""
        url = f"http://{self.config.host}:{self.config.health_port}/healthz"
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                return resp.status == 200
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError):
            return False

    def collect_logs(self, tail: int = 100) -> str:
        """Collect recent stdout/stderr logs from the running NGINX container."""
        if not self.is_docker_available():
            return ""
        proc = self._run_docker(
            ["logs", "--tail", str(tail), self.config.container_name],
            timeout=10.0,
        )
        if proc.returncode != 0:
            return ""
        return (proc.stdout + "\n" + proc.stderr).strip()

    def inspect_config(self) -> Optional[str]:
        """Return active NGINX configuration via `nginx -T` inside the container."""
        if not self.is_docker_available():
            return None
        proc = self._run_docker(
            ["exec", self.config.container_name, "nginx", "-T"],
            timeout=10.0,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout

    def inspect_metadata(self) -> TargetMetadata:
        """Return structured target metadata for reports."""
        config_text = None
        if self.config.manage_container and self._container_id:
            full_cfg = self.inspect_config()
            if full_cfg:
                config_text = full_cfg[:2000]
        return TargetMetadata(
            target_name=self.config.name,
            nginx_version=self.config.nginx_version,
            image_name=self.config.image_name,
            container_name=self.config.container_name,
            container_id=self._container_id,
            host=self.config.host,
            http2_port=self.config.http2_port,
            health_port=self.config.health_port,
            healthy=self.health_check(),
            config_snippet=config_text,
        )

    def stop(self) -> None:
        """Stop and remove the isolated NGINX container if present."""
        if not self.is_docker_available():
            return
        self._run_docker(["rm", "-f", self.config.container_name], timeout=15.0)
        self._container_id = None
