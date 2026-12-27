"""One-shot LLM discussion extraction and exact-quote finding validation."""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.request
from typing import Any

import certifi
from fastapi import HTTPException


def request_llm_findings(discussions: list[dict[str, str]]) -> list[dict[str, str]]:
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    if provider == "groq":
        api_key = os.getenv("GROQ_API_KEY")
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        host = "api.groq.com"
        key_name = "GROQ_API_KEY"
    elif provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        endpoint = "https://api.openai.com/v1/responses"
        host = "api.openai.com"
        key_name = "OPENAI_API_KEY"
    else:
        raise HTTPException(
            status_code=500, detail="LLM_PROVIDER must be 'groq' or 'openai'."
        )
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail=f"LLM analysis is not configured. Set {key_name} in the terminal before starting the app.",
        )
    if not discussions:
        return []

    prompt = (
        "Review these public GitHub issue discussions for explicit signs that maintainers "
        "may stop maintaining the project, reduce support, deprecate the project, or be "
        "unable to respond. Do not infer abandonment from ordinary bug reports, a quiet "
        "period, or issue counts. Do not treat deprecation of Python 2, another runtime, "
        "or an individual API or feature as deprecation of the project itself. Return only "
        "clear evidence found in the text. For every finding, give a short neutral summary, "
        "an exact quote copied from the supplied text, its source_id, and confidence (low, "
        "medium, high). If there is no explicit evidence, return an empty findings array. "
        'Return valid JSON with shape {"findings":[{"summary":string,"quote":string,'
        '"source_id":string,"confidence":string}]} and no other text.\n\nDISCUSSIONS:\n'
        + json.dumps(discussions, ensure_ascii=False)
    )
    if provider == "groq":
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
    else:
        payload = json.dumps({"model": model, "input": prompt, "store": False}).encode()

    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "PackageHealthRadar/0.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request,
            timeout=45,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raw_error = exc.read().decode("utf-8", errors="replace").strip()
        try:
            error_body = json.loads(raw_error)
            error = error_body.get("error", {})
            if isinstance(error, dict):
                provider_message = error.get("message", "")
            elif isinstance(error, str):
                provider_message = error
            else:
                provider_message = error_body.get("message", "")
        except (ValueError, AttributeError):
            provider_message = ""
        if exc.code == 401:
            detail = f"{provider.title()} rejected the API key (HTTP 401). Check {key_name}."
            if provider_message:
                detail += f" Provider message: {provider_message}"
            raise HTTPException(status_code=503, detail=detail) from exc
        if exc.code == 403:
            detail = f"{provider.title()} denied access to this model or endpoint (HTTP 403). Check that the key and account can use this API."
            if provider_message:
                detail += f" Provider message: {provider_message}"
            elif raw_error:
                detail += f" Provider response: {raw_error[:500]}"
            raise HTTPException(status_code=503, detail=detail) from exc
        if exc.code == 429:
            raise HTTPException(
                status_code=503,
                detail=f"{provider.title()} rate limit reached. Try again later or check your plan limits.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail=f"{provider.title()} returned HTTP {exc.code} during discussion analysis.",
        ) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach {host}: {getattr(exc, 'reason', 'connection timed out')}",
        ) from exc

    if provider == "groq":
        output_text = result.get("choices", [{}])[0].get("message", {}).get("content", "") or ""
    else:
        output_text = "".join(
            part.get("text", "")
            for output in result.get("output", [])
            for part in output.get("content", [])
            if part.get("type") == "output_text"
        )
    try:
        response_body = json.loads(output_text)
        findings = response_body.get("findings", [])
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=502,
            detail="The LLM response could not be read as structured findings.",
        )
    if not isinstance(findings, list) or any(not isinstance(item, dict) for item in findings):
        raise HTTPException(
            status_code=502,
            detail="The LLM response findings must be a JSON list of objects.",
        )
    return findings


def validate_findings(
    discussions: list[dict[str, str]], findings: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Keep only findings tied to a supplied source and exact source quote."""
    by_id = {item["id"]: item for item in discussions}
    verified_by_quote: dict[str, dict[str, Any]] = {}
    audit = {
        "raw_findings": len(findings),
        "verified_raw_findings": 0,
        "unsupported_source": 0,
        "unsupported_quote": 0,
        "duplicate_quotes_collapsed": 0,
    }
    for finding in findings:
        if not isinstance(finding, dict):
            audit["unsupported_source"] += 1
            continue
        source = by_id.get(str(finding.get("source_id", "")))
        if not source:
            audit["unsupported_source"] += 1
            continue
        quote_value = finding.get("quote", "")
        quote = quote_value.strip() if isinstance(quote_value, str) else ""
        versions = source.get("versions") or [source["text"]]
        if not quote or not any(quote in version for version in versions):
            audit["unsupported_quote"] += 1
            continue
        audit["verified_raw_findings"] += 1
        key = re.sub(r"\s+", " ", quote).casefold()
        if key in verified_by_quote:
            audit["duplicate_quotes_collapsed"] += 1
        confidence = finding.get("confidence")
        item = verified_by_quote.setdefault(
            key,
            {
                "summary": str(finding.get("summary") or "Maintenance concern mentioned."),
                "quote": quote,
                "confidence": (
                    confidence
                    if isinstance(confidence, str) and confidence in {"low", "medium", "high"}
                    else "low"
                ),
                "source_url": source["url"],
                "source_title": source["title"],
                "sources": [],
            },
        )
        if isinstance(finding.get("explanation"), str):
            item.setdefault("explanation", finding["explanation"])  # filtered before display
        if not any(existing["url"] == source["url"] for existing in item["sources"]):
            item["sources"].append({"url": source["url"], "title": source["title"]})
    return list(verified_by_quote.values()), audit


def analyze_with_llm(discussions: list[dict[str, str]]) -> list[dict[str, Any]]:
    raw_findings = request_llm_findings(discussions)
    verified_findings, _ = validate_findings(discussions, raw_findings)
    return verified_findings
