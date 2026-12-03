"""
AI services for the accessibility audit tool (OpenAI).

Set OPENAI_API_KEY to enable AI-generated alt text and developer fix checklists.
If the API is unreachable, the tool falls back to heuristic alt text and built-in guidance.
"""
import os
import re
import json
from urllib.parse import urlparse, unquote


def _openai_key():
    return (os.environ.get("OPENAI_API_KEY") or "").strip()


def heuristic_alt_from_src(src, title_attr=None):
    """Derive a reasonable starter alt from URL path and optional title attribute."""
    if not src or not isinstance(src, str):
        base = "Image"
    else:
        src = src.strip()
        if src.startswith("data:"):
            return "Describe this inline image in context (data URL)."
        try:
            path = urlparse(src).path or src
        except Exception:
            path = src
        base = unquote(path.rsplit("/", 1)[-1] if "/" in path else path)
        base = re.sub(r"\.[a-zA-Z0-9]{1,5}$", "", base)
        base = re.sub(r"[-_]+", " ", base).strip()
        base = re.sub(r"\s+", " ", base)
        if not base or len(base) < 2:
            base = "Image"
        else:
            base = base[:80].strip()
            # Title-like phrase
            if not base[0].isupper():
                base = base[:1].upper() + base[1:] if len(base) > 1 else base.upper()
    if title_attr and isinstance(title_attr, str) and title_attr.strip():
        t = title_attr.strip()[:120]
        return f"{t} ({base})" if base.lower() not in t.lower() else t
    if re.search(r"icon|logo|avatar|thumb", base, re.I):
        return f"Logo or icon: {base}"
    return f"Illustration or photo: {base}"


def suggest_alt_text(img_src, page_url="", context_snippet="", title_attr=None):
    """
    Returns dict: suggestion (str), source ('openai'|'heuristic'), error (optional).
    """
    heuristic = heuristic_alt_from_src(img_src or "", title_attr)
    key = _openai_key()
    if not key:
        return {"suggestion": heuristic, "source": "heuristic", "note": "Set OPENAI_API_KEY for richer, context-aware alt text."}

    try:
        import requests

        system = (
            "You write concise, accurate HTML alt text for accessibility (WCAG 1.1.1). "
            "Reply with ONLY the alt attribute value in quotes, no markdown, under 125 characters. "
            "If the image is purely decorative, reply exactly: (decorative)"
        )
        user_parts = []
        if page_url:
            user_parts.append(f"Page URL: {page_url}")
        if img_src:
            user_parts.append(f"Image src: {img_src}")
        if title_attr:
            user_parts.append(f"Image title attribute: {title_attr}")
        if context_snippet:
            user_parts.append(f"Nearby HTML (truncated): {context_snippet[:800]}")
        user_msg = "\n".join(user_parts) or "Suggest generic descriptive alt text."

        r = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_msg},
                ],
                "max_tokens": 120,
                "temperature": 0.3,
            },
            timeout=45,
        )
        r.raise_for_status()
        text = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
        text = text.strip('"').strip("'").strip()
        if not text:
            return {"suggestion": heuristic, "source": "heuristic", "note": "Model returned empty; using heuristic."}
        if text.lower() == "(decorative)":
            return {"suggestion": 'Use alt="" for decorative images.', "source": "openai"}
        return {"suggestion": text[:200], "source": "openai"}
    except Exception as e:
        return {
            "suggestion": heuristic,
            "source": "heuristic",
            "note": f"AI unavailable ({str(e)[:120]}); using heuristic.",
        }


def explain_issue_for_developers(issue_payload):
    """
    issue_payload: dict with title, description, how_to_fix, severity, optional instances (list).
    Returns { text, source }.
    """
    title = (issue_payload.get("title") or "").strip()
    desc = (issue_payload.get("description") or "").strip()
    fix = (issue_payload.get("how_to_fix") or "").strip()
    sev = (issue_payload.get("severity") or "").strip()

    builtin = (
        f"[{sev.upper()}] {title}\n\n"
        f"What is wrong: {desc}\n\n"
        f"What to do: {fix}\n\n"
        "Verify the fix in your browser, then test with a screen reader or accessibility tree."
    )

    key = _openai_key()
    if not key:
        return {"text": builtin, "source": "built-in", "note": "Set OPENAI_API_KEY for an AI-expanded checklist tailored to this issue."}

    try:
        import requests

        inst = issue_payload.get("instances") or []
        inst_txt = json.dumps(inst[:3], ensure_ascii=False)[:1500]

        r = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are an accessibility engineer. Give 3–6 short, actionable bullets for a developer "
                            "to fix the issue. No markdown headings; plain text bullets with leading dashes. "
                            "Under 400 words."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Issue: {title}\nSeverity: {sev}\n\nDescription:\n{desc}\n\nGuidance:\n{fix}\n\nExamples from page:\n{inst_txt}",
                    },
                ],
                "max_tokens": 500,
                "temperature": 0.35,
            },
            timeout=50,
        )
        r.raise_for_status()
        text = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
        if not text:
            return {"text": builtin, "source": "built-in", "note": "Model returned empty."}
        return {"text": text, "source": "openai"}
    except Exception as e:
        return {"text": builtin, "source": "built-in", "note": f"AI unavailable ({str(e)[:100]}). Showing built-in guidance."}
