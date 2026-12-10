"""Wire Knowledge Wiki kit into this FastAPI host (utils + Bedrock vision)."""

from __future__ import annotations

import json
import logging
import os
import sys
import traceback
from pathlib import Path
from typing import Any
from urllib.parse import quote

import boto3
from botocore.config import Config

from application import utils
from application.viewer_html import build_markdown_viewer_page

logger = logging.getLogger("knowledge_wiki_host")

# Repo root (contains importable ``knowledge_wiki/`` package)
_KIT_ROOT = Path(__file__).resolve().parents[2]
if str(_KIT_ROOT) not in sys.path:
    sys.path.insert(0, str(_KIT_ROOT))

_configured = False


def _user_segment(user_id: str | None) -> str:
    return utils.sanitize_user_path_segment(user_id) or "default"


def _session_root(user_id: str | None) -> Path:
    return Path(utils.SESSION_STORAGE_DIR) / _user_segment(user_id)


def _s3_bucket() -> str | None:
    bucket = (getattr(utils, "s3_bucket", None) or "").strip()
    return bucket or None


def _bedrock_region() -> str:
    return getattr(utils, "bedrock_region", None) or "us-west-2"


def _sharing_url() -> str | None:
    url = (getattr(utils, "sharing_url", None) or "").strip()
    return url or None


def _content_type(file_name: str) -> str | None:
    try:
        ct = utils.get_contents_type(file_name)
    except Exception:
        return None
    if not ct or ct == "no info":
        return None
    return str(ct)


def _read_settings(user_id: str | None) -> dict[str, Any]:
    path = utils.get_user_settings_path(user_id)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_settings(user_id: str | None, data: dict[str, Any]) -> None:
    segment = utils.sanitize_user_path_segment(user_id)
    if not segment:
        raise ValueError("Invalid user_id for settings path")
    user_dir = os.path.join(utils.SESSION_STORAGE_DIR, segment)
    os.makedirs(user_dir, exist_ok=True)
    path = utils.get_user_settings_path(user_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def _s3_put(
    *,
    key: str,
    body: bytes,
    content_type: str | None = None,
    inline_pdf: bool = False,
) -> dict[str, Any] | None:
    bucket = _s3_bucket()
    if not bucket:
        logger.debug("s3_bucket not configured; skip upload for %s", key)
        return None
    try:
        s3_client = boto3.client(
            service_name="s3", region_name=_bedrock_region()
        )
        put_params: dict[str, Any] = {
            "Bucket": bucket,
            "Key": key,
            "Body": body,
        }
        if content_type:
            put_params["ContentType"] = content_type
        if inline_pdf:
            put_params["ContentDisposition"] = "inline"
        s3_client.put_object(**put_params)
        url = None
        sharing = _sharing_url()
        if sharing:
            parts = [quote(p) for p in key.split("/")]
            url = f"{sharing.rstrip('/')}/{'/'.join(parts)}"
        return {"s3_key": key, "url": url}
    except Exception:
        logger.error("S3 upload failed for %s: %s", key, traceback.format_exc())
        return None


def _s3_delete(key: str) -> None:
    if not key:
        return
    bucket = _s3_bucket()
    if not bucket:
        return
    try:
        s3_client = boto3.client(
            service_name="s3", region_name=_bedrock_region()
        )
        s3_client.delete_object(Bucket=bucket, Key=key)
    except Exception:
        logger.warning("S3 delete failed for %s: %s", key, traceback.format_exc())


def _vision_max_tokens(model_id: str, model_type: str) -> int:
    mid = (model_id or "").lower()
    if "claude-sonnet-5" in mid or "claude-5-sonnet" in mid or "claude-opus-5" in mid:
        return 128000
    if "claude-4" in mid or "claude-sonnet-4" in mid or "claude-opus-4" in mid:
        return 16384
    if model_type == "openai":
        return 8192
    return 8192


def _build_vision_chat(model_name: str | None = None):
    """Bedrock multimodal chat for Foundation Model Parser."""
    from langchain_aws import ChatBedrock

    from application import info

    preferred = (
        (model_name or "").strip()
        or (os.environ.get("DOCUMENTS_VISION_MODEL") or "").strip()
        or (os.environ.get("KNOWLEDGE_WIKI_VISION_MODEL") or "").strip()
        or "Claude 5.0 Sonnet"
    )
    models = info.get_model_info(preferred)
    if not models:
        preferred = "Claude 5.0 Sonnet"
        models = info.get_model_info(preferred)
    profile = models[0]
    model_id = profile["model_id"]
    model_type = profile["model_type"]
    region = profile.get("bedrock_region") or _bedrock_region()
    max_tokens = _vision_max_tokens(model_id, model_type)

    stop_sequence = "\n\nHuman:" if model_type == "claude" else ""
    boto3_bedrock = boto3.client(
        service_name="bedrock-runtime",
        region_name=region,
        config=Config(retries={"max_attempts": 30}, read_timeout=300),
    )
    parameters: dict[str, Any] = {"max_tokens": max_tokens}
    if model_type == "claude":
        parameters["stop_sequences"] = [stop_sequence]
        mid = (model_id or "").lower()
        if (
            "fable" in mid
            or "claude-sonnet-5" in mid
            or "claude-5-sonnet" in mid
            or "claude-opus-5" in mid
            or "claude-5-opus" in mid
        ):
            parameters.pop("temperature", None)
            parameters.pop("top_k", None)
            parameters.pop("top_p", None)

    chat_kwargs: dict[str, Any] = {
        "model_id": model_id,
        "client": boto3_bedrock,
        "model_kwargs": parameters,
        "region_name": region,
    }
    if model_type == "claude":
        chat_kwargs["provider"] = "anthropic"
    logger.info(
        "knowledge-wiki vision model=%s id=%s region=%s",
        preferred,
        model_id,
        region,
    )
    return ChatBedrock(**chat_kwargs)


def _markdown_viewer_html(md_text: str, title: str) -> str:
    # Host viewer is (file_name, text); kit API is (md_text, title).
    return build_markdown_viewer_page(title or "Markdown", md_text or "")


def distill_llm_call(system: str, user: str) -> str:
    """Bedrock text LLM for extract/resolve/analyze/organize."""
    from langchain_core.messages import HumanMessage, SystemMessage

    chat = _build_vision_chat(
        (os.environ.get("KNOWLEDGE_WIKI_DISTILL_MODEL") or "").strip() or None
    )
    result = chat.invoke(
        [SystemMessage(content=system or ""), HumanMessage(content=user or "")]
    )
    content = getattr(result, "content", result)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
            else:
                text = getattr(item, "text", None)
                if text:
                    parts.append(str(text))
        return "\n".join(parts).strip()
    return str(content or "").strip()


def run_distill(
    user_id: str,
    *,
    filenames: list[str] | None = None,
    resolve_limit: int = 10,
    max_concurrency: int = 2,
):
    ensure_configured()
    from knowledge_wiki.distill import distill

    return distill(
        user_id,
        llm=distill_llm_call,
        filenames=filenames,
        resolve_limit=resolve_limit,
        max_concurrency=max_concurrency,
    )


def ensure_configured() -> None:
    """Idempotent: configure kit backend + vision factory."""
    global _configured
    if _configured:
        return

    from knowledge_wiki import configure
    from knowledge_wiki.backend import CallableBackend
    from knowledge_wiki.pdf2text import set_vision_chat_factory

    configure(
        CallableBackend(
            user_segment_fn=_user_segment,
            session_root_fn=_session_root,
            s3_bucket_fn=_s3_bucket,
            bedrock_region_fn=_bedrock_region,
            sharing_url_fn=_sharing_url,
            content_type_fn=_content_type,
            read_settings_fn=_read_settings,
            write_settings_fn=_write_settings,
            s3_put_fn=_s3_put,
            s3_delete_fn=_s3_delete,
            markdown_viewer_html_fn=_markdown_viewer_html,
        )
    )
    set_vision_chat_factory(_build_vision_chat)
    _configured = True
    logger.info("Knowledge Wiki kit configured (kit root=%s)", _KIT_ROOT)
