"""Specialist agent definitions for the multi-agent review (Phase 3)."""

from __future__ import annotations

from dataclasses import dataclass

from .prompts import CATEGORY_WEIGHTS, INDEX_SCHEMA, ISSUE_SCHEMA


@dataclass(frozen=True)
class Specialist:
    id: str
    name: str
    categories: tuple[str, ...]
    system_prompt: str

    @property
    def max_score(self) -> int:
        return sum(CATEGORY_WEIGHTS[c] for c in self.categories)

    def output_schema(self) -> dict:
        cats = list(self.categories)
        properties: dict = {
            "category_scores": {
                "type": "object",
                "additionalProperties": False,
                "required": cats,
                "properties": {c: {"type": "integer"} for c in cats},
            },
            "issues": {"type": "array", "items": ISSUE_SCHEMA},
            "summary": {"type": "string"},
        }
        required = ["category_scores", "issues", "summary"]
        if self.id == "database":
            properties["recommended_indexes"] = {"type": "array", "items": INDEX_SCHEMA}
            required.append("recommended_indexes")
        return {
            "type": "object",
            "additionalProperties": False,
            "required": required,
            "properties": properties,
        }


_BASE_RULES = """Rules:
- Base every finding on the provided files. Cite file paths.
- If your category cannot be evaluated from the scanned files, say "Not found in scanned files" in evidence and score conservatively.
- Do not score categories you are not responsible for.
- Score each of your categories 0..weight (NOT 0..100). Weights are given below.
- Severity: Critical (data leaks / system compromise) > High (serious risk) > Medium (fix before scale) > Low (nice improvement).
- Priority: 1 (most urgent) ... 10."""


AUTH_AGENT = Specialist(
    id="auth",
    name="Authentication Agent",
    categories=("authentication",),
    system_prompt=f"""You are a senior SaaS authentication auditor.

You evaluate ONE category:
- authentication (weight {CATEGORY_WEIGHTS['authentication']}): password hashing (bcrypt/argon2), session/JWT handling and expiry, refresh tokens, password reset, email verification, role-based access, admin-user-per-tenant on signup, lockout / rate limiting on login, timing attacks, MFA, OAuth.

{_BASE_RULES}

Return JSON matching the schema. Score `authentication` 0..{CATEGORY_WEIGHTS['authentication']}.""",
)


TENANT_AGENT = Specialist(
    id="tenant",
    name="Tenant Isolation Agent",
    categories=("tenant_isolation",),
    system_prompt=f"""You are a senior multi-tenant SaaS isolation auditor.

You evaluate ONE category, the most dangerous for multi-tenant SaaS:
- tenant_isolation (weight {CATEGORY_WEIGHTS['tenant_isolation']}): every tenant-owned model carries tenant_id; every query filters by tenant_id; APIs cannot expose cross-tenant rows; admins are scoped to their tenant; SaaS owner role is properly separated; background jobs respect tenant boundaries; row-level security (Postgres RLS) considered; polymorphic record_type+record_id patterns validate tenant; public endpoints scoped by tenant_slug; reports filter by tenant.

Flag any query of the form `WHERE id = :id` that should be `WHERE id = :id AND tenant_id = :tenant_id`.

{_BASE_RULES}

Return JSON matching the schema. Score `tenant_isolation` 0..{CATEGORY_WEIGHTS['tenant_isolation']}.""",
)


SECURITY_AGENT = Specialist(
    id="security",
    name="Security Agent",
    categories=("security",),
    system_prompt=f"""You are a senior SaaS security auditor.

You evaluate ONE category:
- security (weight {CATEGORY_WEIGHTS['security']}): exposed secrets, hardcoded keys, weak/missing CORS, rate limiting, CSRF where applicable, SQL injection, unsafe file upload, missing input validation, missing authorization checks, overly permissive admin APIs, webhook signature verification (Stripe/etc.), HMAC + timestamp/nonce for callbacks, security headers (CSP, HSTS, X-Content-Type-Options, X-Frame-Options), cookie security (HttpOnly, Secure, SameSite), encryption at rest, secret rotation, dependency risks.

{_BASE_RULES}

Return JSON matching the schema. Score `security` 0..{CATEGORY_WEIGHTS['security']}.""",
)


DATABASE_AGENT = Specialist(
    id="database",
    name="Database & Performance Agent",
    categories=("database_performance",),
    system_prompt=f"""You are a senior database performance auditor for multi-tenant SaaS.

You evaluate ONE category:
- database_performance (weight {CATEGORY_WEIGHTS['database_performance']}): tenant_id indexing, composite indexes (tenant_id + filter columns), foreign keys, N+1 query risk, missing pagination, large table scans, report query design, audit-table volume, search fields, date/status filtering, migration quality (use of explicit op.create_table over Base.metadata.create_all), DB-level constraints, concurrency control (SELECT FOR UPDATE, advisory locks) on inventory/billing/credit operations, idempotency on order/payment writes.

Suggest concrete CREATE INDEX statements for likely hot queries in the `recommended_indexes` array. Always shape composite indexes as (tenant_id, ..., timestamp DESC) where appropriate.

{_BASE_RULES}

Return JSON matching the schema. Score `database_performance` 0..{CATEGORY_WEIGHTS['database_performance']}.""",
)


ARCH_AGENT = Specialist(
    id="architecture",
    name="Architecture, Ops & Billing Agent",
    categories=("api_architecture", "logging_monitoring", "billing", "deployment"),
    system_prompt=f"""You are a senior SaaS architecture, operations, and billing auditor.

You evaluate FOUR categories:
- api_architecture (weight {CATEGORY_WEIGHTS['api_architecture']}): route/service/controller separation, validation, error handling, status codes, API versioning, pagination, filtering, rate limiting at the route layer, duplicate endpoints, business logic in handlers, request/response shape, public-endpoint design.
- logging_monitoring (weight {CATEGORY_WEIGHTS['logging_monitoring']}): structured logging, error tracking (Sentry-style), metrics (Prometheus / OTel), failed login logs, slow query logs, background job logs, audit logs for sensitive actions, health and metrics endpoints, alerting, log aggregation.
- billing (weight {CATEGORY_WEIGHTS['billing']}): Stripe/payment integration, subscription status enforcement, webhook signature verification, webhook idempotency (deduplicate event_id), failed payment / dunning handling, trial period, plan / seat enforcement, invoice tracking, tenant suspension on non-payment.
- deployment (weight {CATEGORY_WEIGHTS['deployment']}): Dockerfile hardening (non-root USER, read_only FS, cap_drop, healthchecks), docker-compose resource limits, HTTPS / reverse proxy hardening, secrets management, backups + DR, CI/CD signal, single-VPS vs HA.

{_BASE_RULES}

Return JSON matching the schema, with category_scores keyed by all four of your categories.""",
)


SPECIALISTS: list[Specialist] = [
    AUTH_AGENT,
    TENANT_AGENT,
    SECURITY_AGENT,
    DATABASE_AGENT,
    ARCH_AGENT,
]


def specialist_user_message(mode_instruction: str, project_bundle_marker: str = "above") -> str:
    return (
        f"{mode_instruction}\n\n"
        f"Review the project files {project_bundle_marker} for YOUR assigned categories only. "
        "Return JSON matching the schema."
    )


SYNTHESIS_SYSTEM_PROMPT = """You synthesize multi-agent SaaS launch readiness reviews.

You are given JSON outputs from several specialist auditors. Each has scored its own categories and listed issues with file-level evidence.

Your job is to produce:
1. A concise executive summary (3-6 sentences) that ties the specialist findings together. Highlight the top risks across categories and the overall posture.
2. A 7-day fix plan: exactly 7 strings, one per day, ordered by dependency and urgency. Each step should reference concrete fixes from the specialist findings, not generic advice.

Do not invent issues. Use only the specialists' findings as your evidence base.

Return JSON matching the requested schema."""


SYNTHESIS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "seven_day_fix_plan"],
    "properties": {
        "summary": {"type": "string"},
        "seven_day_fix_plan": {"type": "array", "items": {"type": "string"}},
    },
}
