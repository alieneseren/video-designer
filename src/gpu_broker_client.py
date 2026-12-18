"""HTTP client for communicating with the Oracle Cloud GPU Job Broker."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests


def _load_broker_settings() -> tuple[str, str]:
    url = os.environ.get("GPU_BROKER_URL", "").strip()
    token = os.environ.get("GPU_BROKER_TOKEN", "").strip()
    try:
        try:
            from settings_manager import SettingsManager
        except ImportError:
            from src.settings_manager import SettingsManager
        sm = SettingsManager()
        if not url:
            url = str(sm.get("gpu_broker_url", "") or "").strip()
        if not token:
            token = str(sm.get("gpu_broker_token", "") or "").strip()
    except Exception:
        pass
    return url.rstrip("/"), token


class GpuBrokerClient:
    """Thin authenticated client for Oracle VPS GPU Broker endpoints."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        token: Optional[str] = None,
        timeout: float = 30.0,
        session: Any = None,
    ) -> None:
        cfg_url, cfg_token = _load_broker_settings()
        self.base_url = (base_url if base_url is not None else cfg_url).rstrip("/")
        self.token = token if token is not None else cfg_token
        self.timeout = float(timeout)
        self._session = session or requests.Session()

    def is_configured(self) -> bool:
        return bool(self.base_url and self.token)

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def health(self) -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("GPU Broker URL veya Token ayarlı değil.")
        res = self._session.get(
            f"{self.base_url}/api/gpu-broker/health",
            headers=self._headers(),
            timeout=self.timeout,
        )
        res.raise_for_status()
        return res.json()

    def list_jobs(self, status: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("GPU Broker URL veya Token ayarlı değil.")
        params = {"status": status} if status else None
        res = self._session.get(
            f"{self.base_url}/api/gpu-broker/jobs",
            headers=self._headers(),
            params=params,
            timeout=self.timeout,
        )
        res.raise_for_status()
        return res.json()

    def get_job(self, job_id: str) -> Dict[str, Any]:
        res = self._session.get(
            f"{self.base_url}/api/gpu-broker/jobs/{job_id}",
            headers=self._headers(),
            timeout=self.timeout,
        )
        res.raise_for_status()
        return res.json()

    def submit_zip_job(self, zip_path: Path | str, meta: Dict[str, Any]) -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("GPU Broker URL veya Token ayarlı değil.")
        zp = Path(zip_path)
        with zp.open("rb") as fp:
            res = self._session.post(
                f"{self.base_url}/api/gpu-broker/jobs",
                headers=self._headers(),
                data={"meta": json.dumps(meta, ensure_ascii=False)},
                files={"file": (zp.name, fp, "application/zip")},
                timeout=max(self.timeout, 180.0),
            )
        if not res.ok:
            raise RuntimeError(f"GPU Broker iş yükleme hatası (HTTP {res.status_code}): {res.text[:300]}")
        return res.json()

    def submit_command_job(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("GPU Broker URL veya Token ayarlı değil.")
        res = self._session.post(
            f"{self.base_url}/api/gpu-broker/jobs/from-command",
            headers=self._headers(),
            json=payload,
            timeout=max(self.timeout, 60.0),
        )
        if not res.ok:
            raise RuntimeError(f"GPU Broker komut hatası (HTTP {res.status_code}): {res.text[:300]}")
        return res.json()

    def download_result(self, job_id: str, dest_mp4: Path | str) -> Path:
        dest = Path(dest_mp4)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._session.get(
            f"{self.base_url}/api/gpu-broker/jobs/{job_id}/result",
            headers=self._headers(),
            stream=True,
            timeout=max(self.timeout, 300.0),
        ) as res:
            res.raise_for_status()
            tmp = dest.with_suffix(".mp4.part")
            with tmp.open("wb") as fp:
                for chunk in res.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        fp.write(chunk)
            tmp.replace(dest)
        return dest

    def ack_synced(self, job_id: str) -> Dict[str, Any]:
        res = self._session.post(
            f"{self.base_url}/api/gpu-broker/jobs/{job_id}/ack-synced",
            headers=self._headers(),
            timeout=self.timeout,
        )
        res.raise_for_status()
        return res.json()

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        res = self._session.post(
            f"{self.base_url}/api/gpu-broker/jobs/{job_id}/cancel",
            headers=self._headers(),
            timeout=self.timeout,
        )
        res.raise_for_status()
        return res.json()

    def upload_voice_ref(self, clone_id: str, wav_path: Path | str, name: str = "") -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("GPU Broker URL veya Token ayarlı değil.")
        wp = Path(wav_path)
        with wp.open("rb") as fp:
            res = self._session.put(
                f"{self.base_url}/api/gpu-broker/voices/{clone_id}",
                headers=self._headers(),
                data={"name": name or clone_id},
                files={"file": (wp.name, fp, "audio/wav")},
                timeout=max(self.timeout, 60.0),
            )
        res.raise_for_status()
        return res.json()

    def list_voices(self) -> List[Dict[str, Any]]:
        if not self.is_configured():
            return []
        res = self._session.get(
            f"{self.base_url}/api/gpu-broker/voices",
            headers=self._headers(),
            timeout=self.timeout,
        )
        res.raise_for_status()
        return list(res.json().get("voices") or [])
