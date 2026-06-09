from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
EVAL_DIR = ROOT / "data" / "eval"


def seed_demo_docs() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    # Demo documents are committed in the repository. This script mainly guarantees
    # the directories exist for fresh Docker builds and local experiments.
    eval_path = EVAL_DIR / "eval_questions.json"
    if not eval_path.exists():
        eval_path.write_text(json.dumps(default_eval_questions(), ensure_ascii=False, indent=2), encoding="utf-8")


def default_eval_questions() -> list[dict]:
    return [
        {"question": "Annual leave must be requested how many working days in advance?", "expected_doc": "employee_handbook.md", "expected_keywords": ["three working days", "HR system"]},
        {"question": "How is emergency sick leave submitted?", "expected_doc": "employee_handbook.md", "expected_keywords": ["two working days", "returning to work"]},
        {"question": "Who approves team leave requests?", "expected_doc": "employee_handbook.md", "expected_keywords": ["Managers", "HR audits"]},
        {"question": "What documents are required for business travel reimbursement?", "expected_doc": "employee_handbook.md", "expected_keywords": ["trip request", "invoice", "itinerary"]},
        {"question": "How long does finance reimbursement review normally take?", "expected_doc": "employee_handbook.md", "expected_keywords": ["five working days"]},
        {"question": "What approval is required for a 5000 CNY expense?", "expected_doc": "employee_handbook.md", "expected_keywords": ["department head approval", "5000 CNY"]},
        {"question": "How many days per week may employees work remotely?", "expected_doc": "employee_handbook.md", "expected_keywords": ["two days", "manager approval"]},
        {"question": "What security controls are required for remote work?", "expected_doc": "employee_handbook.md", "expected_keywords": ["VPN", "multi-factor authentication"]},
        {"question": "What are the core collaboration hours?", "expected_doc": "employee_handbook.md", "expected_keywords": ["10:00", "16:00"]},
        {"question": "What should new employees receive during onboarding?", "expected_doc": "employee_handbook.md", "expected_keywords": ["mentor", "laptop", "security training checklist"]},
        {"question": "When should onboarding checklist be completed?", "expected_doc": "employee_handbook.md", "expected_keywords": ["seven calendar days"]},
        {"question": "How should employees report compliance risks?", "expected_doc": "employee_handbook.md", "expected_keywords": ["ethics mailbox"]},
        {"question": "What defines a SEV1 incident?", "expected_doc": "it_operations.md", "expected_keywords": ["production service", "customer data integrity"]},
        {"question": "How quickly must on-call acknowledge SEV1?", "expected_doc": "it_operations.md", "expected_keywords": ["10 minutes"]},
        {"question": "What must be created for a SEV1 incident?", "expected_doc": "it_operations.md", "expected_keywords": ["incident channel", "incident commander"]},
        {"question": "What defines a SEV2 incident?", "expected_doc": "it_operations.md", "expected_keywords": ["degraded", "workaround"]},
        {"question": "How often are internal SEV2 updates published?", "expected_doc": "it_operations.md", "expected_keywords": ["every hour"]},
        {"question": "How often are core databases backed up?", "expected_doc": "it_operations.md", "expected_keywords": ["six hours"]},
        {"question": "What is the RPO for core databases?", "expected_doc": "it_operations.md", "expected_keywords": ["RPO", "six hours"]},
        {"question": "What is the RTO for core services?", "expected_doc": "it_operations.md", "expected_keywords": ["RTO", "four hours"]},
        {"question": "When should deployment rollback start?", "expected_doc": "it_operations.md", "expected_keywords": ["error rate", "2%", "five consecutive minutes"]},
        {"question": "What must rollback record?", "expected_doc": "it_operations.md", "expected_keywords": ["failed version", "reason", "verification result"]},
        {"question": "Which critical alerts are monitored?", "expected_doc": "it_operations.md", "expected_keywords": ["p95 latency", "queue backlog", "replication lag"]},
        {"question": "How often should alert noise be reviewed?", "expected_doc": "it_operations.md", "expected_keywords": ["every sprint"]},
        {"question": "What workflow is required for production code changes?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["pull request"]},
        {"question": "What branch prefixes are used for feature work?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["feature/", "fix/"]},
        {"question": "What is required before merging a pull request?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["one approval", "CI checks"]},
        {"question": "What do code reviewers focus on?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["correctness", "security", "tests"]},
        {"question": "When should large pull requests be split?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["split", "possible"]},
        {"question": "What extra review is required for security-sensitive changes?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["senior reviewer"]},
        {"question": "What tests are required for new backend features?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["unit tests", "API tests"]},
        {"question": "What should bug fixes include when practical?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["regression test"]},
        {"question": "How are public APIs versioned?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["/api/v1", "versioning"]},
        {"question": "What is required for breaking API changes?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["migration notes", "deprecation windows"]},
        {"question": "What observability data should services emit?", "expected_doc": "engineering_playbook.md", "expected_keywords": ["structured logs", "trace IDs"]},
        {"question": "Where is MFA mandatory?", "expected_doc": "security_policy.txt", "expected_keywords": ["VPN", "production consoles", "source code hosting"]},
        {"question": "What is the minimum password length?", "expected_doc": "security_policy.txt", "expected_keywords": ["12 characters"]},
        {"question": "What are the data classification levels?", "expected_doc": "security_policy.txt", "expected_keywords": ["Public", "Internal", "Confidential", "Restricted"]},
        {"question": "What does Restricted data include?", "expected_doc": "security_policy.txt", "expected_keywords": ["personal information", "private keys", "payroll"]},
        {"question": "Can confidential documents be uploaded to public AI tools?", "expected_doc": "security_policy.txt", "expected_keywords": ["must not", "public AI tools"]},
        {"question": "What is required for external sharing?", "expected_doc": "security_policy.txt", "expected_keywords": ["owner approval", "business purpose"]},
        {"question": "How quickly must lost devices be reported?", "expected_doc": "security_policy.txt", "expected_keywords": ["within one hour"]},
        {"question": "What actions follow a lost device report?", "expected_doc": "security_policy.txt", "expected_keywords": ["revoke sessions", "rotate", "remote wipe"]},
        {"question": "How does production access expire?", "expected_doc": "security_policy.txt", "expected_keywords": ["automatically", "approved window"]},
        {"question": "Who owns Project Alpha?", "expected_doc": "project_alpha.json", "expected_keywords": ["Enterprise AI Platform Team"]},
        {"question": "What stage is Project Alpha in?", "expected_doc": "project_alpha.json", "expected_keywords": ["pilot"]},
        {"question": "What is Project Alpha pilot release date?", "expected_doc": "project_alpha.json", "expected_keywords": ["2026-06-30"]},
        {"question": "What is Project Alpha GA target?", "expected_doc": "project_alpha.json", "expected_keywords": ["2026-09-15"]},
        {"question": "What are Project Alpha success metrics?", "expected_doc": "project_alpha.json", "expected_keywords": ["25 percent", "3 seconds", "citation coverage"]},
        {"question": "What risks does Project Alpha track?", "expected_doc": "project_alpha.json", "expected_keywords": ["low-quality source documents", "hallucinated answers", "tenant isolation"]},
    ]


if __name__ == "__main__":
    seed_demo_docs()
    print(f"Demo data is ready under {RAW_DIR}")
