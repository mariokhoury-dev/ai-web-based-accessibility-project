import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

from ai_service import heuristic_alt_from_src

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Reference standards for reporting; automated checks map to WCAG 2.1 success criteria.
STANDARDS = [
    {
        "id": "section508",
        "name": "U.S. Section 508 & WCAG 2.0 AA",
        "url": "https://www.section508.gov/manage/laws-and-policies/",
    },
    {
        "id": "wcag21",
        "name": "WCAG 2.1 (W3C)",
        "url": "https://www.w3.org/WAI/WCAG21/quickref/",
    },
    {
        "id": "wcag22",
        "name": "WCAG 2.2 (W3C)",
        "url": "https://www.w3.org/WAI/WCAG22/quickref/",
    },
    {
        "id": "iso40500",
        "name": "ISO/IEC 40500 (WCAG 2.2)",
        "url": "https://www.iso.org/standard/91029.html",
    },
    {
        "id": "wai-aria",
        "name": "WAI-ARIA 1.2",
        "url": "https://www.w3.org/WAI/standards-guidelines/aria/",
    },
]

WCAG_BASE = "https://www.w3.org/WAI/WCAG21/quickref/"

ISSUE_TEMPLATES = {
    "images_missing_alt": {
        "title": "Images missing alternative text",
        "severity": "critical",
        "wcag_id": "1.1.1",
        "wcag_name": "Non-text Content (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#non-text-content",
        "description": "Several images on the page do not have alt attributes, making them inaccessible to screen reader users.",
        "impact": "Users with visual impairments cannot understand the content or purpose of these images.",
        "how_to_fix": "Add descriptive alt attributes to all images. For decorative images, use alt=\"\".",
        "code_before": '<img src="/hero-image.jpg">',
        "code_after": '<img src="/hero-image.jpg" alt="Team collaboration in modern office">',
        "why_matters": "Screen reader users hear nothing for images without alt text; fixing this makes visual content understandable for everyone.",
    },
    "form_inputs_without_labels": {
        "title": "Form inputs without labels",
        "severity": "critical",
        "wcag_id": "3.3.2",
        "wcag_name": "Labels or Instructions (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#labels-or-instructions",
        "description": "Form inputs lack associated label elements, making them difficult to identify for screen reader users.",
        "impact": "Users relying on assistive technologies cannot determine what information to enter.",
        "how_to_fix": "Add <label> elements associated with each form input using the for attribute.",
        "code_before": '<input type="text" name="email">',
        "code_after": '<label for="email">Email</label>\n<input type="text" id="email" name="email">',
        "why_matters": "Labels let assistive tech users know what to enter; unlabeled inputs create barriers in forms.",
    },
    "insufficient_color_contrast": {
        "title": "Insufficient color contrast",
        "severity": "serious",
        "wcag_id": "1.4.3",
        "wcag_name": "Contrast (Minimum) (Level AA)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#contrast-minimum",
        "description": "Text elements have insufficient contrast ratio against their background colors.",
        "impact": "Users with low vision or color blindness may struggle to read the content.",
        "how_to_fix": "Ensure text has a contrast ratio of at least 4.5:1 for normal text and 3:1 for large text.",
        "code_before": "/* Before */\n.subtitle { color: #999; background: #fff; }",
        "code_after": "/* After */\n.subtitle { color: #666; background: #fff; }",
        "why_matters": "Low contrast excludes people with low vision and many in bright light; good contrast is readable for more users.",
    },
    "missing_heading_hierarchy": {
        "title": "Missing heading hierarchy",
        "severity": "serious",
        "wcag_id": "1.3.1",
        "wcag_name": "Info and Relationships (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#info-and-relationships",
        "description": "Page skips heading levels, jumping from h1 to h3 without an h2.",
        "impact": "Screen reader users who navigate by headings may miss content or become confused.",
        "how_to_fix": "Maintain a logical heading hierarchy without skipping levels.",
        "code_before": "<!-- Before -->\n<h1>Main Title</h1>\n<h3>Subsection</h3>",
        "code_after": "<!-- After -->\n<h1>Main Title</h1>\n<h2>Section</h2>\n<h3>Subsection</h3>",
        "why_matters": "Heading hierarchy lets screen reader users jump by section; skipping levels makes navigation confusing.",
    },
    "keyboard_focus_not_visible": {
        "title": "Keyboard focus not visible",
        "severity": "serious",
        "wcag_id": "2.4.7",
        "wcag_name": "Focus Visible (Level AA)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#focus-visible",
        "description": "Interactive elements do not have a visible focus indicator when navigated via keyboard.",
        "impact": "Keyboard users cannot see which element currently has focus.",
        "how_to_fix": "Ensure all interactive elements have a visible focus indicator. Do not remove default outlines without providing an alternative.",
        "code_before": None,
        "code_after": "button:focus { outline: 2px solid #005fcc; outline-offset: 2px; }",
        "why_matters": "Keyboard users need to see where focus is; without a visible indicator they cannot use the page effectively.",
    },
    "links_non_descriptive": { 
        "title": "Links with non-descriptive text",
        "severity": "moderate",
        "wcag_id": "2.4.4",
        "wcag_name": "Link Purpose (In Context) (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#link-purpose-in-context",
        "description": "Links use generic text such as 'Click here' or 'Read more' without context.",
        "impact": "Screen reader users may not understand the destination or purpose of the link.",
        "how_to_fix": "Use descriptive link text that makes sense out of context.",
        "code_before": '<a href="/report">Click here</a>',
        "code_after": '<a href="/report">Download the annual report (PDF)</a>',
        "why_matters": "Descriptive link text makes sense when read alone; generic text forces users to guess where links go.",
    },
    "missing_lang_attribute": {
        "title": "Missing page language attribute",
        "severity": "moderate",
        "wcag_id": "3.1.1",
        "wcag_name": "Language of Page (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#language-of-page",
        "description": "The page does not declare a language in the html element.",
        "impact": "Screen readers may use the wrong pronunciation; translation tools may not work correctly.",
        "how_to_fix": "Add the lang attribute to the <html> element (e.g. lang=\"en\").",
        "code_before": "<html>",
        "code_after": '<html lang="en">',
        "why_matters": "A declared language ensures correct pronunciation and enables translation tools to work properly.",
    },
    "no_skip_navigation": {
        "title": "No skip navigation link",
        "severity": "moderate",
        "wcag_id": "2.4.1",
        "wcag_name": "Bypass Blocks (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#bypass-blocks",
        "description": "Page does not provide a skip link to bypass repeated navigation.",
        "impact": "Keyboard and screen reader users must tab through all navigation on every page load.",
        "how_to_fix": "Add a skip link at the top that links to the main content area.",
        "code_before": "<body>\n  <nav>...</nav>",
        "code_after": "<body>\n  <a href=\"#main\" class=\"skip-link\">Skip to main content</a>\n  <nav>...</nav>\n  <main id=\"main\">",
        "why_matters": "Skip links let keyboard and screen reader users bypass repeated navigation and reach content faster.",
    },
    "ambiguous_button_labels": {
        "title": "Ambiguous button labels",
        "severity": "minor",
        "wcag_id": "2.4.6",
        "wcag_name": "Headings and Labels (Level AA)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#headings-and-labels",
        "description": "Buttons have labels that are unclear without visual context.",
        "impact": "Screen reader users may not understand the button purpose.",
        "how_to_fix": "Use aria-label or aria-labelledby to provide context for ambiguous buttons.",
        "code_before": "<button>Delete</button>",
        "code_after": '<button aria-label="Delete user account">Delete</button>',
        "why_matters": "Clear button labels remove ambiguity so screen reader users understand the action without visual context.",
    },
    "missing_page_title": {
        "title": "Missing or empty page title",
        "severity": "moderate",
        "wcag_id": "2.4.2",
        "wcag_name": "Page Titled (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#page-titled",
        "description": "The page has no <title> or the title is empty, making it hard to identify in browser tabs and screen readers.",
        "impact": "Users cannot identify the page when switching tabs or using assistive technology.",
        "how_to_fix": "Add a descriptive <title> in the <head> that describes the page topic or purpose.",
        "code_before": "<head></head>",
        "code_after": "<head><title>Contact Us – Company Name</title></head>",
        "why_matters": "A page title helps everyone identify the page in tabs and when using assistive technology.",
    },
    "media_without_captions": {
        "title": "Video or audio without captions or transcript",
        "severity": "serious",
        "wcag_id": "1.2.1",
        "wcag_name": "Audio-only and Video-only (Prerecorded) (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#audio-only-and-video-only-prerecorded",
        "description": "Time-based media (video or audio) does not provide captions, transcripts, or audio descriptions.",
        "impact": "Users who are deaf or hard of hearing cannot access the content.",
        "how_to_fix": "Provide captions for video using <track kind=\"captions\"> or a transcript for audio-only content.",
        "code_before": "<video src=\"talk.mp4\" controls></video>",
        "code_after": "<video src=\"talk.mp4\" controls><track kind=\"captions\" src=\"talk.vtt\" srclang=\"en\" label=\"English\"></video>",
        "why_matters": "Captions and transcripts make audio and video content accessible to people who are deaf or hard of hearing.",
    },
    "redundant_or_invalid_aria": {
        "title": "Redundant or invalid ARIA",
        "severity": "minor",
        "wcag_id": "4.1.2",
        "wcag_name": "Name, Role, Value (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#name-role-value",
        "description": "Elements use redundant ARIA (e.g. role=\"button\" on a <button>) or invalid role/state combinations.",
        "impact": "Assistive technologies may misinterpret or duplicate semantics; invalid ARIA can cause unpredictable behavior.",
        "how_to_fix": "Prefer native HTML semantics. Use ARIA only when native semantics are insufficient; avoid redundant roles.",
        "code_before": "<button role=\"button\">Submit</button>",
        "code_after": "<button>Submit</button>",
        "why_matters": "Correct ARIA avoids confusing or breaking assistive technologies; prefer native HTML when possible.",
    },
    "missing_main_landmark": {
        "title": "Missing main landmark",
        "severity": "moderate",
        "wcag_id": "1.3.1",
        "wcag_name": "Info and Relationships (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG21/quickref/#info-and-relationships",
        "description": "The page has no <main> landmark or equivalent (e.g. role=\"main\"), making it harder to skip to primary content.",
        "impact": "Screen reader and keyboard users cannot quickly jump to the main content.",
        "how_to_fix": "Wrap the primary content in a <main> element or use role=\"main\" on the main content container.",
        "code_before": "<body><nav>...</nav><div class=\"content\">...</div></body>",
        "code_after": "<body><nav>...</nav><main id=\"main\">...</main></body>",
        "why_matters": "A main landmark lets users jump straight to primary content instead of tabbing through navigation.",
    },
    "duplicate_element_ids": {
        "title": "Duplicate id attribute values",
        "severity": "serious",
        "wcag_id": "4.1.1",
        "wcag_name": "Parsing (Level A)",
        "wcag_url": "https://www.w3.org/WAI/WCAG22/Understanding/parsing.html",
        "description": "The same id value appears on more than one element. IDs must be unique so labels, ARIA relationships, and scripts resolve correctly.",
        "impact": "Assistive technologies and scripts may target the wrong element; form labels and aria-labelledby can break.",
        "how_to_fix": "Ensure every id in the document is unique. Rename duplicates and update references (for, aria-labelledby, href=\"#id\").",
        "code_before": '<div id="section">…</div>\n<div id="section">…</div>',
        "code_after": '<div id="section-intro">…</div>\n<div id="section-details">…</div>',
        "why_matters": "Unique IDs are required for accessible names and relationships; duplicates create unpredictable behavior.",
    },
    "minimum_target_size": {
        "title": "Interactive control may be too small (target size)",
        "severity": "moderate",
        "wcag_id": "2.5.8",
        "wcag_name": "Target Size (Minimum) (Level AA)",
        "wcag_url": "https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html",
        "description": "A link or button uses inline width and height in CSS that are both under 24 CSS pixels. WCAG 2.2 expects at least 24×24 CSS pixels for the target (with common exceptions).",
        "impact": "Users with motor impairments may struggle to activate small targets, especially on touch devices.",
        "how_to_fix": "Increase padding or min-width/min-height so the clickable area is at least 24×24 CSS pixels, or rely on spacing so targets do not overlap.",
        "code_before": '<a href="/x" style="width:16px;height:16px;display:inline-block;">×</a>',
        "code_after": '<a href="/x" style="min-width:24px;min-height:24px;display:inline-flex;align-items:center;justify-content:center;">Close</a>',
        "why_matters": "Larger targets reduce mis-taps and support people with limited dexterity.",
    },
}


# Per-instance penalty so multiple missing alts, links, etc. lower the score (not “one hit = same as five”).
_SEVERITY_WEIGHT_PER_INSTANCE = {
    "critical": 4.0,
    "serious": 2.5,
    "moderate": 1.5,
    "minor": 0.75,
}


def summary_and_penalty_from_issues(issues):
    """Build severity counts from instance totals and a continuous penalty for scoring."""
    summary = {"critical": 0, "serious": 0, "moderate": 0, "minor": 0}
    penalty = 0.0
    for issue in issues:
        sev = (issue.get("severity") or "moderate").lower()
        if sev not in summary:
            sev = "moderate"
        n = len(issue.get("instances") or [])
        if n < 1:
            n = 1
        summary[sev] += n
        w = _SEVERITY_WEIGHT_PER_INSTANCE.get(sev, 1.5)
        penalty += w * float(n)
    return summary, penalty


def compute_score_from_penalty(penalty_float):
    score = max(0, min(100, int(round(100.0 - penalty_float))))
    if score >= 90:
        label = "Good"
    elif score >= 70:
        label = "Needs improvement"
    elif score >= 50:
        label = "Poor"
    else:
        label = "Critical"
    return {"score": score, "label": label}


def compute_score(summary):
    """Legacy path: score from pre-built severity counts (used if no raw issues list)."""
    penalty = (
        (summary.get("critical") or 0) * 4
        + (summary.get("serious") or 0) * 2.5
        + (summary.get("moderate") or 0) * 1.5
        + (summary.get("minor") or 0) * 0.75
    )
    return compute_score_from_penalty(penalty)

NON_DESCRIPTIVE_LINK_PHRASES = re.compile(
    r"^(click\s+here|read\s+more|more\s+info|link|here|this|learn\s+more|see\s+more|go|submit|continue)$",
    re.I,
)


def get_standard_by_id(standard_id):
    sid = (standard_id or "").strip()
    if not sid:
        return STANDARDS[0]
    for s in STANDARDS:
        if s["id"] == sid or s["id"].lower() == sid.lower():
            return s
    return STANDARDS[0]


def fetch_page(url, timeout=15):
    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; AccessibilityAudit/1.0)"}
        r = requests.get(url, timeout=timeout, verify=False, headers=headers, allow_redirects=True)
        r.raise_for_status()
        return r.text, r.url
    except requests.exceptions.Timeout:
        return None, "The request timed out. The site may be slow or unreachable. Try again or check the URL."
    except requests.exceptions.ConnectionError as e:
        if "Name or service not known" in str(e) or "nodename" in str(e).lower():
            return None, "Could not resolve the website address. Check the URL for typos."
        return None, "Could not connect to the website. It may be down or blocking requests. Try again later."
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return None, "The page was not found (404). Check that the URL is correct."
        return None, "The server returned an error. Check the URL and try again."
    except requests.RequestException as e:
        return None, str(e) or "Scan failed. Please check the URL and try again."


def check_images_missing_alt(soup):
    issues = []
    for img in soup.find_all("img"):
        alt = img.get("alt")
        src = (img.get("src") or "")[:500]
        title_attr = img.get("title")
        if alt is None:
            issues.append({
                "element": str(img)[:200],
                "note": "Missing alt attribute",
                "src": src,
                "suggested_alt": heuristic_alt_from_src(src, title_attr),
            })
        elif not alt.strip() and img.get("role") != "presentation":
            if not any(x in (src or "").lower() for x in ["spacer", "pixel", "blank", "1x1"]):
                issues.append({
                    "element": str(img)[:200],
                    "note": "Empty alt; ensure image is decorative",
                    "src": src,
                    "suggested_alt": heuristic_alt_from_src(src, title_attr),
                })
    return issues


def check_form_labels(soup):
    issues = []
    for inp in soup.find_all(["input", "textarea", "select"]):
        if inp.get("type") in ("hidden", "submit", "button", "image", "reset"):
            continue
        id_ = inp.get("id")
        has_label = False
        if id_:
            if soup.find("label", attrs={"for": id_}):
                has_label = True
        if not has_label:
            parent = inp.parent
            if parent and parent.name == "label":
                has_label = True
        if not has_label and (inp.get("aria-label") or inp.get("aria-labelledby")):
            has_label = True
        if not has_label:
            issues.append({"element": str(inp)[:200], "name": inp.get("name", "unnamed")})
    return issues


def check_heading_hierarchy(soup):
    issues = []
    headings = soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
    prev_level = 0
    for h in headings:
        level = int(h.name[1])
        if level > prev_level + 1 and prev_level != 0:
            issues.append({"element": h.name, "text": (h.get_text() or "").strip()[:80], "level": level, "prev": prev_level})
        prev_level = level
    return issues


def check_focus_visible(soup):
    issues = []
    for tag in soup.find_all(True):
        style = tag.get("style") or ""
        if "outline" in style.lower() and ("none" in style or "0" in style):
            if tag.name in ("a", "button") or tag.get("role") in ("button", "link", "tab") or tag.get("tabindex") is not None:
                issues.append({"element": tag.name, "style": style[:100]})
    return issues


def check_non_descriptive_links(soup):
    issues = []
    for a in soup.find_all("a", href=True):
        text = (a.get_text() or "").strip()
        if not text:
            issues.append({"element": str(a)[:150], "note": "Empty link text"})
        elif NON_DESCRIPTIVE_LINK_PHRASES.match(text):
            issues.append({"element": str(a)[:150], "text": text})
    return issues


def check_lang_attribute(soup):
    html = soup.find("html")
    if not html or not html.get("lang"):
        return [{"note": "Missing lang on <html>"}]
    return []


def check_skip_link(soup):
    body = soup.find("body")
    if not body:
        return [{"note": "No body"}]
    first_links = body.find_all("a", limit=12)
    for a in first_links:
        text = (a.get_text() or "").lower()
        href = (a.get("href") or "").lower()
        if "skip" in text or "skip" in href:
            return []
        if href.startswith("#") and ("main" in href or "content" in href):
            return []
        if "main" in text and "content" in text:
            return []
        if "jump to" in text or "go to content" in text:
            return []
    return [{"note": "No skip navigation link detected. Add a skip link at the top linking to main content."}]


def check_button_labels(soup):
    issues = []
    for btn in soup.find_all(["button"]) + soup.find_all(attrs={"role": "button"}):
        text = (btn.get_text() or "").strip()
        if btn.get("aria-label") or btn.get("aria-labelledby"):
            continue
        if not text or len(text) < 2:
            issues.append({"element": str(btn)[:150], "text": "(no text)"})
        elif text.lower() in ("ok", "go", "click", "here"):
            issues.append({"element": str(btn)[:150], "text": text})
    return issues


def check_contrast_heuristic(soup):
    issues = []
    for tag in soup.find_all(True):
        style = (tag.get("style") or "").strip()
        if not style or "color" not in style.lower():
            continue
        style_lower = style.lower()
        if "background" in style_lower and "transparent" not in style_lower:
            continue
        if "#fff" in style or "#ffffff" in style or "rgb(255" in style or "white" in style_lower:
            issues.append({"element": tag.name, "style": style[:120]})
        elif "#999" in style or "#ccc" in style or "#ddd" in style:
            issues.append({"element": tag.name, "style": style[:120]})
    return issues[:5]


def check_page_title(soup):
    title = soup.find("title")
    if not title or not (title.get_text() or "").strip():
        return [{"note": "Missing or empty <title>"}]
    return []


def check_media_captions(soup):
    issues = []
    for tag in soup.find_all(["video", "audio"]):
        tracks = tag.find_all("track", kind="captions") or tag.find_all("track", kind="subtitles")
        if not tracks and tag.name == "video":
            issues.append({"element": str(tag)[:200], "note": "Video without <track kind=\"captions\">"})
        if tag.name == "audio" and not tag.find_all("track"):
            issues.append({"element": str(tag)[:200], "note": "Audio without captions or transcript"})
    return issues


def check_redundant_aria(soup):
    issues = []
    redundant_map = {
        "button": "button",
        "link": "a",
        "heading": ["h1", "h2", "h3", "h4", "h5", "h6"],
        "textbox": "input",
        "img": "img",
    }
    for tag in soup.find_all(True):
        role = (tag.get("role") or "").strip().lower()
        if not role:
            continue
        if role == "button" and tag.name == "button":
            issues.append({"element": str(tag)[:150], "note": "Redundant role=\"button\" on <button>"})
        if role == "link" and tag.name == "a":
            issues.append({"element": str(tag)[:150], "note": "Redundant role=\"link\" on <a>"})
        if role == "textbox" and tag.name == "input" and (tag.get("type") or "text") in ("text", "search", "email", "url", "tel"):
            issues.append({"element": str(tag)[:150], "note": "Redundant role=\"textbox\" on <input>"})
        if role == "img" and tag.name == "img":
            issues.append({"element": str(tag)[:150], "note": "Redundant role=\"img\" on <img>"})
    return issues


def check_main_landmark(soup):
    if soup.find("main"):
        return []
    if soup.find(attrs={"role": re.compile(r"^main$", re.I)}):
        return []
    if soup.find(id=re.compile(r"^(main|content)$", re.I)):
        return []
    return [{"note": "No <main> or role=\"main\" landmark found"}]


def check_duplicate_element_ids(soup):
    """Duplicate id values break labels and ARIA references (WCAG 4.1.1)."""
    seen = {}
    issues = []
    for tag in soup.find_all(attrs={"id": True}):
        id_val = (tag.get("id") or "").strip()
        if not id_val:
            continue
        if id_val in seen:
            issues.append({
                "id": id_val,
                "note": "Duplicate id",
                "element": "<{} id=\"{}\"> (also used on <{}>)".format(tag.name, id_val, seen[id_val]),
            })
        else:
            seen[id_val] = tag.name
    return issues


def check_minimum_target_size(soup):
    """Heuristic for WCAG 2.5.8 when inline width and height are both under 24px."""
    issues = []
    size_re = re.compile(r"([\d.]+)\s*px")
    for tag in soup.find_all(["a", "button", "input"]):
        if tag.name == "input":
            t = (tag.get("type") or "text").lower()
            if t not in ("submit", "button", "reset", "image"):
                continue
        style = (tag.get("style") or "").lower().replace(" ", "")
        wm = re.search(r"width:([\d.]+)px", style)
        hm = re.search(r"height:([\d.]+)px", style)
        if not wm or not hm:
            continue
        try:
            w = float(wm.group(1))
            h = float(hm.group(1))
        except ValueError:
            continue
        if w < 24 and h < 24:
            issues.append({"element": tag.name, "style": (tag.get("style") or "")[:120]})
    return issues


# Ordered checks: core WCAG-oriented rules plus WCAG 2.2 extras at the end.
_ORDERED_CHECKS = [
    ("images_missing_alt", check_images_missing_alt),
    ("form_inputs_without_labels", check_form_labels),
    ("insufficient_color_contrast", check_contrast_heuristic),
    ("missing_heading_hierarchy", check_heading_hierarchy),
    ("keyboard_focus_not_visible", check_focus_visible),
    ("links_non_descriptive", check_non_descriptive_links),
    ("missing_lang_attribute", check_lang_attribute),
    ("no_skip_navigation", check_skip_link),
    ("ambiguous_button_labels", check_button_labels),
    ("missing_page_title", check_page_title),
    ("media_without_captions", check_media_captions),
    ("redundant_or_invalid_aria", check_redundant_aria),
    ("missing_main_landmark", check_main_landmark),
    ("duplicate_element_ids", check_duplicate_element_ids),
    ("minimum_target_size", check_minimum_target_size),
]

_WCAG22_ONLY = frozenset({"duplicate_element_ids", "minimum_target_size"})

_WAI_ARIA_ISSUES = frozenset({
    "images_missing_alt",
    "form_inputs_without_labels",
    "missing_heading_hierarchy",
    "keyboard_focus_not_visible",
    "links_non_descriptive",
    "ambiguous_button_labels",
    "redundant_or_invalid_aria",
    "missing_main_landmark",
})

_STANDARD_PROFILE = {
    "section508": {
        "exclude": frozenset({"insufficient_color_contrast"}).union(_WCAG22_ONLY),
        "blurb": "Section 508 / WCAG 2.0 AA–oriented ruleset: full checks except inline color-contrast guessing and WCAG 2.2–only extras.",
    },
    "wcag21": {
        "exclude": _WCAG22_ONLY,
        "blurb": "WCAG 2.1–oriented ruleset: all core automated checks (no WCAG 2.2–only duplicate-ID or target-size rules).",
    },
    "wcag22": {
        "exclude": frozenset(),
        "blurb": "WCAG 2.2–oriented ruleset: core checks plus duplicate id and minimum target size (inline CSS) heuristics.",
    },
    "iso40500": {
        "exclude": frozenset(),
        "blurb": "ISO/IEC 40500 (WCAG 2.2) profile: same automated scope as WCAG 2.2 for this tool.",
    },
    "wai-aria": {
        "only": _WAI_ARIA_ISSUES,
        "blurb": "WAI-ARIA–focused profile: names, roles, structure, and keyboard-related checks only (smaller issue set).",
    },
}


def _allowed_issue_ids(standard_id):
    sid = get_standard_by_id(standard_id)["id"]
    profile = _STANDARD_PROFILE.get(sid) or _STANDARD_PROFILE["wcag21"]
    all_ids = {c[0] for c in _ORDERED_CHECKS}
    if "only" in profile:
        return frozenset(profile["only"]) & all_ids
    ex = profile.get("exclude") or frozenset()
    return frozenset(i for i in all_ids if i not in ex)


def run_checks(html_content, standard_id, base_url=None):
    if not html_content or not isinstance(html_content, str):
        return []
    html_content = html_content.strip()
    if len(html_content) < 150:
        return []
    soup = BeautifulSoup(html_content, "html.parser")

    allowed = _allowed_issue_ids(standard_id)
    results = []
    for issue_id, check_fn in _ORDERED_CHECKS:
        if issue_id not in allowed:
            continue
        instances = check_fn(soup)
        if not instances:
            continue
        template = ISSUE_TEMPLATES.get(issue_id)
        if not template:
            continue
        results.append({
            "id": issue_id,
            "title": template["title"],
            "severity": template["severity"],
            "wcag_id": template["wcag_id"],
            "wcag_name": template["wcag_name"],
            "wcag_url": template.get("wcag_url", WCAG_BASE),
            "description": template["description"],
            "impact": template["impact"],
            "how_to_fix": template["how_to_fix"],
            "code_before": template.get("code_before"),
            "code_after": template.get("code_after"),
            "why_matters": template.get("why_matters", ""),
            "instances": instances[:5],
        })

    return results


def scan_url(url, standard_id="section508"):
    standard = get_standard_by_id(standard_id)
    html, final_url = fetch_page(url)
    if html is None:
        return {"success": False, "error": final_url, "url": url, "standard_id": standard_id}
    if not html or len(html.strip()) < 200:
        return {"success": False, "error": "The page returned too little content (or an error page). Try a different URL or check the site.", "url": url, "standard_id": standard_id}

    profile = _STANDARD_PROFILE.get(standard["id"], _STANDARD_PROFILE["wcag21"])
    issues = run_checks(html, standard["id"], final_url)
    summary_dict, penalty_total = summary_and_penalty_from_issues(issues)
    score_info = compute_score_from_penalty(penalty_total)

    return {
        "success": True,
        "url": url,
        "final_url": final_url,
        "standard_id": standard["id"],
        "standard_name": standard["name"],
        "standard_url": standard["url"],
        "standard_profile_note": profile.get("blurb", ""),
        "issues": issues,
        "summary": summary_dict,
        "total": len(issues),
        "score": score_info["score"],
        "score_label": score_info["label"],
    }
