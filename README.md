# AI-Based Website Accessibility Evaluation System

An AI-assisted web accessibility auditor. Paste a URL, choose a standard, and the system scans the page, scores it, and explains every issue it finds. AI writes context-aware alt text for images and gives developers a step-by-step fix checklist for each problem.

> Final Year Project (Project 78C), Computer & Communications Engineering, American University of Beirut, 2025–2026.

![Home page](docs/screenshots/home.png)

## Setup: add your OpenAI API key

The AI features are a core part of this system. To run the full app as we designed it, **connect your own OpenAI API key** before you start:

1. Get a key at [platform.openai.com/api-keys](https://platform.openai.com/api-keys).
2. Copy `.env.example` to a new file named `.env`.
3. Paste your key after `OPENAI_API_KEY=`.

Each tester uses their own key, and it stays on your machine (`.env` is never uploaded). The default model is `gpt-4o-mini`, so a full test session costs a few cents at most.

## Features

**AI-assisted remediation (OpenAI)**
- **Refine with AI:** writes context-aware alt text for every image that is missing one, based on the image's file name, the HTML around it, and the page it sits on.
- **Developer checklist (AI):** turns any detected issue into a short, actionable fix list tailored to the elements found on the scanned page.

![AI features on an expanded issue](docs/screenshots/issue.png)

**Multi-standard scanning**
- Audits against four standards: **WCAG** (2.1 and 2.2), **U.S. Section 508**, **ISO/IEC 40500**, and **WAI-ARIA 1.2**. Each has its own ruleset.
- 15 automated checks, including missing alt text, unlabeled form inputs, colour contrast, heading hierarchy, visible keyboard focus, non-descriptive links, page language, skip navigation, page title, captions, invalid ARIA, main landmark, duplicate IDs, and minimum target size.

**Results and reporting**
- An accessibility score (0–100) plus counts of critical, serious, moderate and minor issues.
- Each issue explains the problem, its impact on users, how to fix it, and the WCAG success criterion it breaks, with before/after code.
- Printable reports, shareable result links, and a password-protected admin dashboard for managing past scans.

![Scan results](docs/screenshots/results.png)

## Run it locally

Requires Python 3.10+.

```bash
git clone https://github.com/mariokhoury-dev/ai-web-based-accessibility-project.git
cd ai-web-based-accessibility-project

python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # Windows: copy .env.example .env
# open .env and paste your OPENAI_API_KEY

python3 app.py                  # Windows: python app.py
```

Then open **http://localhost:5029**.

### Environment variables

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | Enables the AI features (alt-text generation and developer checklists). |
| `OPENAI_MODEL` | Optional. Defaults to `gpt-4o-mini`. |
| `ADMIN_PASSWORD` | Turns on the admin dashboard at `/admin`. |
| `SECRET_KEY` | Signs Flask sessions. Set this to any long random string. |

## Project structure

```
├── app.py                    # Flask app: pages, REST API, admin dashboard
├── accessibility_checker.py  # Scanning engine, detection rules, standards mapping, scoring
├── ai_service.py             # OpenAI integration: alt text and developer checklists
├── templates/                # HTML pages (home, results, report, admin)
├── static/                   # CSS and JavaScript
└── docs/                     # Presentation, proposal, standards research
```

## Documentation

| Document | Description |
|---|---|
| [Final presentation](docs/presentation.pdf) | Final defense slides: the system as built, architecture, AI features and benchmark results |
| [Project proposal](docs/project-proposal.pdf) | The original FYP proposal and requirements |
| [WCAG standards report](docs/wcag-standards-report.pdf) | Technical research on WCAG 2.1/2.2, Section 508 and ISO/IEC 40500 |

## Team

| Name | Role |
|---|---|
| Mario Khoury | Full-stack developer and AI features |
| Michel Samrani | Front-end developer |
| Riad Khoury | Front-end developer |
| Jad Dia | Back-end developer |

**Advisor:** Dr. Imad Moukadem · **Co-Advisor:** Prof. Ali Chehab
Department of Electrical and Computer Engineering, Maroun Semaan Faculty of Engineering and Architecture, American University of Beirut.

## Limitations

This is an automated tool. It catches many common issues, but it can't replace manual testing with screen readers and real users. It analyses the HTML the server returns, so content rendered later by JavaScript may not be checked.

## License

Released under the [MIT License](LICENSE).
