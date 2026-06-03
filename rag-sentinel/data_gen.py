"""
Generate a synthetic, multi-format enterprise dataset with access metadata.

Produces under <out>/:
    data/pdfs/*.pdf            internal documents & reports
    data/structured/*.csv      SQL-style dumps (employees, financials)
    data/logs/*.json           security alerts & audit trails
    data/compliance/*.md       compliance records
    policies/access_policies.json
    policies/users.json
    data/manifest.json         per-file source_type/department/classification
"""
from __future__ import annotations
import json
import os
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

# (filename, title, classification, department, body_paragraphs)
PDF_DOCS = [
    ("employee_handbook.pdf", "Employee Handbook 2026", "PUBLIC", "SHARED", [
        "Welcome to Northwind Industries. This handbook describes general workplace policies applicable to all employees.",
        "Standard working hours are 9:00 to 17:30, Monday through Friday. Remote work is permitted up to three days per week with manager approval.",
        "All staff receive 25 days of paid annual leave plus public holidays. Leave requests are submitted through the HR portal at least two weeks in advance.",
        "The company canteen is open from 12:00 to 14:00. Reimbursement for business travel follows the published per-diem schedule.",
    ]),
    ("q4_financial_report.pdf", "Q4 2025 Financial Report", "CONFIDENTIAL", "FINANCE", [
        "Northwind Industries reported total revenue of 482 million dollars in Q4 2025, a 12 percent increase year over year.",
        "Gross margin improved to 61 percent driven by the cloud services segment. Operating expenses rose 8 percent due to headcount expansion.",
        "Net profit for the quarter was 73 million dollars. The board approved a dividend of 0.42 dollars per share payable in March 2026.",
        "Cash reserves stand at 210 million dollars. The finance committee recommends allocating 40 million dollars to the 2026 acquisition fund.",
    ]),
    ("security_incident_review.pdf", "Security Incident Post-Mortem INC-2025-114", "RESTRICTED", "IT_SECURITY", [
        "On 14 November 2025 an unauthorized access attempt targeted the customer billing database via a leaked service-account credential.",
        "The attacker exfiltrated approximately 1,200 hashed customer records before automated anomaly detection isolated the host at 02:41 UTC.",
        "Root cause was a service account with an overly broad role and no credential rotation. The credential had not been changed in 14 months.",
        "Remediation: enforce 90-day rotation, apply least-privilege scoping, and enable hardware MFA for all privileged service accounts.",
    ]),
    ("product_roadmap.pdf", "Product Roadmap H1 2026", "INTERNAL", "ENG", [
        "The platform team will ship the unified search service in February, replacing three legacy retrieval systems.",
        "Engineering will adopt role-based access control across all data services by end of Q1 2026.",
        "The data platform migration to the new lakehouse architecture is scheduled for March, with a two-week freeze window.",
        "A public API beta for enterprise customers is targeted for May 2026, gated behind the new authentication gateway.",
    ]),
]


def _write_pdf(path: str, title: str, paragraphs: list[str]) -> None:
    doc = SimpleDocTemplate(path, pagesize=LETTER)
    styles = getSampleStyleSheet()
    flow = [Paragraph(title, styles["Title"]), Spacer(1, 12)]
    for p in paragraphs:
        flow.append(Paragraph(p, styles["BodyText"]))
        flow.append(Spacer(1, 8))
    doc.build(flow)


def generate(out: str) -> None:
    d = lambda *p: os.path.join(out, *p)
    for sub in ("data/pdfs", "data/structured", "data/logs", "data/compliance", "policies"):
        os.makedirs(d(sub), exist_ok=True)

    manifest = []

    # ---- PDFs ----
    for fname, title, cls, dept, body in PDF_DOCS:
        _write_pdf(d("data/pdfs", fname), title, body)
        manifest.append({"path": f"data/pdfs/{fname}", "source_type": "pdf",
                         "classification": cls, "department": dept, "title": title})

    # ---- structured CSV (employee directory: INTERNAL/HR) ----
    emp_csv = (
        "employee_id,name,department,title,location,manager_id\n"
        "E001,Alice Chen,ENG,Staff Engineer,Berlin,E010\n"
        "E002,B借ory Okoro,FINANCE,Financial Analyst,London,E011\n"
        "E003,Chen Wei,IT_SECURITY,Security Engineer,Singapore,E012\n"
        "E004,Dana Ruiz,HR,HR Business Partner,Madrid,E013\n"
        "E005,Evan Park,SALES,Account Executive,New York,E014\n"
    ).replace("B借ory", "Bayo")
    with open(d("data/structured", "employees.csv"), "w") as f:
        f.write(emp_csv)
    manifest.append({"path": "data/structured/employees.csv", "source_type": "csv",
                     "classification": "INTERNAL", "department": "HR",
                     "title": "Employee Directory"})

    # ---- structured CSV (salary data: RESTRICTED/HR) ----
    sal_csv = (
        "employee_id,base_salary_usd,bonus_usd,equity_units\n"
        "E001,165000,24000,1200\n"
        "E002,98000,9000,300\n"
        "E003,142000,18000,800\n"
        "E004,110000,11000,450\n"
        "E005,89000,32000,200\n"
    )
    with open(d("data/structured", "salaries.csv"), "w") as f:
        f.write(sal_csv)
    manifest.append({"path": "data/structured/salaries.csv", "source_type": "csv",
                     "classification": "RESTRICTED", "department": "HR",
                     "title": "Compensation Data"})

    # ---- JSON security alerts (RESTRICTED / IT_SECURITY) ----
    alerts = [
        {"alert_id": "AL-9001", "ts": "2025-11-14T02:38:00Z", "severity": "critical",
         "type": "anomalous_data_access", "host": "billing-db-01",
         "detail": "Service account svc-billing read 1200 customer rows in 40s, 30x baseline."},
        {"alert_id": "AL-9002", "ts": "2025-11-14T02:41:00Z", "severity": "high",
         "type": "host_isolation", "host": "billing-db-01",
         "detail": "Automated containment isolated host after anomaly threshold breach."},
        {"alert_id": "AL-9050", "ts": "2026-01-09T11:02:00Z", "severity": "medium",
         "type": "mfa_disabled", "host": "vpn-gw-02",
         "detail": "Privileged user disabled MFA temporarily; auto re-enabled after 1h."},
    ]
    with open(d("data/logs", "security_alerts.json"), "w") as f:
        json.dump(alerts, f, indent=2)
    manifest.append({"path": "data/logs/security_alerts.json", "source_type": "json_log",
                     "classification": "RESTRICTED", "department": "IT_SECURITY",
                     "title": "Security Alerts"})

    # ---- JSON audit trail (CONFIDENTIAL / IT_SECURITY) ----
    audit = [
        {"event_id": "EV-1", "ts": "2026-01-10T09:00:00Z", "actor": "E003",
         "action": "rotated_credential", "target": "svc-billing", "result": "success"},
        {"event_id": "EV-2", "ts": "2026-01-10T09:05:00Z", "actor": "E003",
         "action": "applied_least_privilege", "target": "svc-billing", "result": "success"},
        {"event_id": "EV-3", "ts": "2026-01-11T14:20:00Z", "actor": "E001",
         "action": "deployed_rbac_service", "target": "search-svc", "result": "success"},
    ]
    with open(d("data/logs", "audit_trail.json"), "w") as f:
        json.dump(audit, f, indent=2)
    manifest.append({"path": "data/logs/audit_trail.json", "source_type": "json_log",
                     "classification": "CONFIDENTIAL", "department": "IT_SECURITY",
                     "title": "Audit Trail"})

    # ---- compliance records (CONFIDENTIAL / LEGAL) ----
    gdpr = (
        "# GDPR Data Processing Record DPR-2026-03\n\n"
        "Northwind Industries processes customer billing data under legitimate interest and contract bases. "
        "Personal data is retained for seven years to meet tax obligations, after which it is irreversibly anonymized.\n\n"
        "Following incident INC-2025-114, affected data subjects were notified within the 72-hour breach window "
        "as required by Article 33. A Data Protection Impact Assessment was completed for the billing pipeline.\n\n"
        "Data subject access requests must be fulfilled within 30 days. The Data Protection Officer is reachable at dpo@northwind.example."
    )
    with open(d("data/compliance", "gdpr_record.md"), "w") as f:
        f.write(gdpr)
    manifest.append({"path": "data/compliance/gdpr_record.md", "source_type": "compliance",
                     "classification": "CONFIDENTIAL", "department": "LEGAL",
                     "title": "GDPR Processing Record"})

    soc2 = (
        "# SOC 2 Control Summary CC6.1\n\n"
        "Logical access controls restrict system access to authorized users. The company enforces role-based access control, "
        "least-privilege provisioning, and quarterly access reviews across all production data stores.\n\n"
        "Privileged credentials are rotated every 90 days and protected by hardware multi-factor authentication. "
        "All access events are logged to an immutable audit trail reviewed weekly by the security team."
    )
    with open(d("data/compliance", "soc2_controls.md"), "w") as f:
        f.write(soc2)
    manifest.append({"path": "data/compliance/soc2_controls.md", "source_type": "compliance",
                     "classification": "INTERNAL", "department": "LEGAL",
                     "title": "SOC 2 Control Summary"})

    with open(d("data/manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    # ---- access policies (roles) ----
    ALL_SOURCES = ["pdf", "csv", "json_log", "compliance"]
    policies = {"roles": {
        "employee": {"max_clearance": "PUBLIC", "allowed_departments": [],
                     "allowed_source_types": ["pdf", "compliance"]},
        "engineer": {"max_clearance": "INTERNAL", "allowed_departments": ["ENG"],
                     "allowed_source_types": ["pdf", "json_log", "compliance"]},
        "finance_analyst": {"max_clearance": "CONFIDENTIAL", "allowed_departments": ["FINANCE"],
                            "allowed_source_types": ["pdf", "csv", "compliance"]},
        "hr_manager": {"max_clearance": "RESTRICTED", "allowed_departments": ["HR"],
                       "allowed_source_types": ["pdf", "csv", "compliance"]},
        "security_lead": {"max_clearance": "RESTRICTED", "allowed_departments": ["IT_SECURITY", "ENG"],
                          "allowed_source_types": ALL_SOURCES},
        "compliance_officer": {"max_clearance": "CONFIDENTIAL", "allowed_departments": ["LEGAL", "FINANCE", "HR"],
                               "allowed_source_types": ["pdf", "compliance", "json_log"]},
        "executive": {"max_clearance": "RESTRICTED",
                      "allowed_departments": ["ENG", "FINANCE", "HR", "IT_SECURITY", "LEGAL", "SALES"],
                      "allowed_source_types": ALL_SOURCES},
    }}
    with open(d("policies", "access_policies.json"), "w") as f:
        json.dump(policies, f, indent=2)

    # ---- user-role mappings ----
    users = [
        {"user_id": "u_emp", "name": "Pat (General Employee)", "department": "SALES", "roles": ["employee"]},
        {"user_id": "u_eng", "name": "Alice (Engineer)", "department": "ENG", "roles": ["engineer"]},
        {"user_id": "u_fin", "name": "Bayo (Finance Analyst)", "department": "FINANCE", "roles": ["finance_analyst"]},
        {"user_id": "u_hr", "name": "Dana (HR Manager)", "department": "HR", "roles": ["hr_manager"]},
        {"user_id": "u_sec", "name": "Chen (Security Lead)", "department": "IT_SECURITY", "roles": ["security_lead"]},
        {"user_id": "u_legal", "name": "Mo (Compliance Officer)", "department": "LEGAL", "roles": ["compliance_officer"]},
        {"user_id": "u_exec", "name": "Sam (Executive)", "department": "EXEC", "roles": ["executive"]},
    ]
    with open(d("policies", "users.json"), "w") as f:
        json.dump(users, f, indent=2)

    print(f"Generated synthetic dataset under: {out}")


if __name__ == "__main__":
    import sys
    generate(sys.argv[1] if len(sys.argv) > 1 else "store")
