"""Optional Fish Audio TTS for a reviewed voice_script. Never sends by default."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ENDPOINT = "https://api.fish.audio/v1/tts"
MAX_AUDIO_BYTES = 12 * 1024 * 1024
PROJECT_ROOT = Path(__file__).resolve().parents[1]


class VoiceError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise VoiceError("Fish 返回重定向，已停止请求。")


def read_event(path: Path) -> tuple[str, str]:
    try:
        event = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VoiceError("事件 JSON 无法读取或格式不正确。") from exc
    if not isinstance(event, dict):
        raise VoiceError("事件必须是 JSON 对象。")
    script = event.get("voice_script")
    event_id = event.get("event_id")
    if not isinstance(script, str) or not 1 <= len(script.strip()) <= 1200:
        raise VoiceError("事件 voice_script 必须是 1–1200 字的文本。")
    if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", event_id):
        raise VoiceError("事件 event_id 格式不正确。")
    return event_id, script.strip()


def output_path(event_id: str, supplied: str | None) -> Path:
    target = Path(supplied).expanduser() if supplied else Path.home() / ".astra-sentinel" / "audio" / f"{event_id}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.mp3"
    target = target.resolve(strict=False)
    if target.suffix.lower() != ".mp3":
        raise VoiceError("输出文件必须是 .mp3。")
    if target.is_relative_to(PROJECT_ROOT):
        raise VoiceError("语音文件必须保存到仓库外。")
    if target.exists():
        raise VoiceError("输出文件已存在，未覆盖。")
    return target


def is_mp3(data: bytes) -> bool:
    if data.startswith(b"ID3") and len(data) > 128:
        return True
    return len(data) > 128 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0


def generate(script: str, key: str, reference_id: str, model: str) -> bytes:
    body = json.dumps({"text": script, "reference_id": reference_id, "format": "mp3"}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        ENDPOINT,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
            "model": model,
        },
    )
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=40) as response:
            if response.status != 200:
                raise VoiceError(f"Fish 返回 HTTP {response.status}，未生成文件。")
            content_type = response.headers.get_content_type().lower()
            if content_type not in {"audio/mpeg", "audio/mp3", "application/octet-stream"}:
                raise VoiceError("Fish 返回的内容类型不是 MP3。")
            data = response.read(MAX_AUDIO_BYTES + 1)
    except VoiceError:
        raise
    except urllib.error.HTTPError as exc:
        raise VoiceError(f"Fish 返回 HTTP {exc.code}，未生成文件。") from None
    except urllib.error.URLError as exc:
        raise VoiceError("Fish 连接失败，未生成文件。") from None
    except TimeoutError as exc:
        raise VoiceError("Fish 请求超时，未生成文件。") from None
    if len(data) > MAX_AUDIO_BYTES:
        raise VoiceError("Fish 返回的音频超过 12 MB 限制。")
    if not is_mp3(data):
        raise VoiceError("Fish 返回内容没有有效 MP3 文件头。")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从事件 voice_script 生成可选 Fish MP3，默认仅预览。")
    parser.add_argument("--event", required=True, help="本地事件 JSON 文件")
    parser.add_argument("--output", help="仓库外的目标 MP3 路径，默认保存到用户目录")
    parser.add_argument("--send", action="store_true", help="明确同意本次把 voice_script 发给 Fish Audio")
    parser.add_argument("--allow-paid-model", action="store_true", help="允许使用 FISH_MODEL 指定的非免费型号")
    args = parser.parse_args(argv)
    try:
        event_id, script = read_event(Path(args.event))
        target = output_path(event_id, args.output)
        model = os.environ.get("FISH_MODEL", "s3-pro-free").strip() or "s3-pro-free"
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,63}", model):
            raise VoiceError("FISH_MODEL 格式不正确。")
        if model != "s3-pro-free" and not args.allow_paid_model:
            raise VoiceError("FISH_MODEL 不是 s3-pro-free。若明确接受其可能产生费用，添加 --allow-paid-model。")
        if not args.send:
            print(json.dumps({"status": "preview", "event_id": event_id, "characters": len(script), "model": model, "output": str(target), "sent": False}, ensure_ascii=False))
            return 0
        key = os.environ.get("FISH_API_KEY", "").strip()
        reference_id = os.environ.get("FISH_REFERENCE_ID", "").strip()
        if not key or not reference_id:
            raise VoiceError("缺少 FISH_API_KEY 或 FISH_REFERENCE_ID 环境变量，未发送。")
        if "\r" in key or "\n" in key or not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", reference_id):
            raise VoiceError("Fish 环境变量格式不正确，未发送。")
        data = generate(script, key, reference_id, model)
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        descriptor = os.open(target, flags, 0o600)
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
        print(json.dumps({"status": "saved", "event_id": event_id, "model": model, "output": str(target), "bytes": len(data), "sent": True}, ensure_ascii=False))
        return 0
    except VoiceError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print(json.dumps({"status": "error", "error": "无法安全写入 MP3，未覆盖已有文件。"}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
