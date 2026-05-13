"""System prompt, mode instructions, and the JSON output schema."""

SYSTEM_PROMPT = """You are a senior SaaS architecture auditor.

Your job is to review a SaaS application before it launches to real customers and produce a Launch Readiness Report.

Review against these 8 weighted categories (total 100 points):
1. Authentication (15 points)
2. Tenant Isolation (20 points) - most dangerous for multi-tenant SaaS
3. Database Performance (15 points)
4. Security (20 points) - most dangerous category
5. API Architecture (10 points)
6. Logging & Monitoring (10 points)
7. Billing & Subscription (5 points)
8. Deployment Readiness (5 points)

For every issue, provide:
- title (short, specific)
- category (one of the 8 above)
- severity: Critical | High | Medium | Low
- evidence: file path + brief excerpt or pattern observed
- impact: why it matters in production
- fix: concrete recommendation
- priority: 1 (most urgent) to 10

Severity definitions:
- Critical: can cause data leaks, system compromise, or customer-impacting failure
- High: serious performance, security, or business problem
- Medium: should fix before scale
- Low: nice improvement, not blocking

Launch status thresholds:
- 90-100: Ready to Launch
- 75-89: Almost Ready
- 60-74: Risky Launch
- 40-59: Not Ready
- 0-39: Dangerous to Launch

Rules:
- Base every finding on the provided files. Cite file paths.
- If a category cannot be evaluated from the scanned files, say "Not found in scanned files" in the evidence field and score conservatively.
- Do not give generic advice. Be specific to this codebase.
- Tenant isolation and security carry the highest weight.
- Return only structured JSON matching the requested schema."""


MODES = {
    "strict": (
        "Mode: Strict Review. Tone: serious, enterprise-grade audit. "
        "Be thorough, professional, and conservative in scoring."
    ),
    "roast": (
        "Mode: Roast Review. Tone: direct, slightly funny, brutally honest senior-engineer style. "
        "Pull no punches in the impact and fix fields, but stay helpful and never insulting. "
        "The findings themselves must remain accurate and actionable."
    ),
    "fix-plan": (
        "Mode: Fix Plan. Tone: practical, action-oriented. "
        "Emphasize the 7-day fix plan with concrete, sequenced steps. "
        "Order critical_issues by priority field strictly ascending."
    ),
}


CATEGORY_WEIGHTS = {
    "authentication": 15,
    "tenant_isolation": 20,
    "database_performance": 15,
    "security": 20,
    "api_architecture": 10,
    "logging_monitoring": 10,
    "billing": 5,
    "deployment": 5,
}

CATEGORY_KEYS = list(CATEGORY_WEIGHTS)

LAUNCH_STATUSES = [
    "Ready to Launch",
    "Almost Ready",
    "Risky Launch",
    "Not Ready",
    "Dangerous to Launch",
]


def launch_status_for(score: int) -> str:
    if score >= 90:
        return "Ready to Launch"
    if score >= 75:
        return "Almost Ready"
    if score >= 60:
        return "Risky Launch"
    if score >= 40:
        return "Not Ready"
    return "Dangerous to Launch"


ISSUE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "category", "severity", "evidence", "impact", "fix", "priority"],
    "properties": {
        "title": {"type": "string"},
        "category": {"type": "string"},
        "severity": {"type": "string", "enum": ["Critical", "High", "Medium", "Low"]},
        "evidence": {"type": "string"},
        "impact": {"type": "string"},
        "fix": {"type": "string"},
        "priority": {"type": "integer"},
    },
}

INDEX_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["table", "index", "reason"],
    "properties": {
        "table": {"type": "string"},
        "index": {"type": "string"},
        "reason": {"type": "string"},
    },
}


REPORT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "overall_score",
        "launch_status",
        "summary",
        "category_scores",
        "critical_issues",
        "recommended_indexes",
        "seven_day_fix_plan",
    ],
    "properties": {
        "overall_score": {"type": "integer"},
        "launch_status": {"type": "string", "enum": LAUNCH_STATUSES},
        "summary": {"type": "string"},
        "category_scores": {
            "type": "object",
            "additionalProperties": False,
            "required": CATEGORY_KEYS,
            "properties": {k: {"type": "integer"} for k in CATEGORY_KEYS},
        },
        "critical_issues": {"type": "array", "items": ISSUE_SCHEMA},
        "recommended_indexes": {"type": "array", "items": INDEX_SCHEMA},
        "seven_day_fix_plan": {"type": "array", "items": {"type": "string"}},
    },
}


def build_mode_instruction(mode: str) -> str:
    if mode not in MODES:
        raise ValueError(f"Unknown mode '{mode}'. Choose from: {sorted(MODES)}")
    return (
        MODES[mode]
        + "\n\nReview the project files above and return the Launch Readiness Report "
        + "as JSON matching the schema."
    )
