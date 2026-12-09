"""演示机登录模式下保存每位用户的对话（切换用户或退出后再登录，原来的对话还在）。

- 每位用户保存当前会话的 session_id 和最近 MAX_TURNS 轮问答（用户原话加系统的完整响应）。
- 保存在进程内存中，并写入 JSON 文件（AUTOCS_HISTORY_FILE），服务重启后仍能恢复；
  实例被替换（重新部署）时文件随实例删除。
- 只按登录身份读写：/api/me 只返回自己的记录。
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

from autocs_conversation.models import TurnRequest, TurnResult

MAX_TURNS = 100
_LOG = logging.getLogger("autocs.history")


class ChatHistory:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, Any]] = {}
        if self._path is not None and self._path.is_file():
            try:
                loaded = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self._data = loaded
            except (OSError, ValueError) as exc:
                _LOG.warning("对话记录文件无法读取，从空记录开始：%s", type(exc).__name__)

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self._path)
        except OSError as exc:  # 写文件失败不影响对话
            _LOG.warning("对话记录写入失败：%s", type(exc).__name__)

    def record(self, actor_id: str, session_id: str, message: str, result: dict[str, Any]) -> None:
        with self._lock:
            entry = self._data.get(actor_id)
            if entry is None or entry.get("session_id") != session_id:
                entry = {"session_id": session_id, "turns": []}
                self._data[actor_id] = entry
            entry["turns"].append({"message": message, "response": result})
            entry["turns"] = entry["turns"][-MAX_TURNS:]
            self._save()

    def get(self, actor_id: str) -> dict[str, Any] | None:
        with self._lock:
            entry = self._data.get(actor_id)
            return None if entry is None else json.loads(json.dumps(entry))

    def reset(self, actor_id: str, session_id: str) -> None:
        with self._lock:
            self._data[actor_id] = {"session_id": session_id, "turns": []}
            self._save()


class RecordingOrchestrator:
    """包一层编排器：每回合处理完后把问答写入 ChatHistory。"""

    def __init__(self, inner: Any, history: ChatHistory) -> None:
        self._inner = inner
        self._history = history

    def handle(self, request: TurnRequest) -> TurnResult:
        result: TurnResult = self._inner.handle(request)
        self._history.record(
            request.actor.actor_id, request.session_id, request.message, result.to_dict()
        )
        return result
