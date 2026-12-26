# Candidate Profile: Ayush Sharma

Human-readable profile. Built from `Ayush_Sharma_Resume_RedTeam.pdf` on 26 Dec 2026 and updated the same day with answers from Ayush.

The agent reads `master_cv.json`, `answers.json` and `config.json` in this folder. Keep this file in step with them.

**Rules for the agent**

- Use only facts in this file. Do not add skills, dates, employers, numbers or certifications.
- Any field marked `ASK` has no answer yet. If a form requires it, send the job to the needs-you queue.
- Keep the evidence level in section 5. Lab skills must never be described as client or employer work.
- This file contains contact details. Keep it local and out of public repositories.

## 1. Identity and contact

| Field | Value |
|---|---|
| Full name | Ayush Sharma |
| Email | ayushcybertech@gmail.com |
| Phone | +91-8287070188 |
| LinkedIn | https://www.linkedin.com/in/ayush-sharma-11250a291 |
| GitHub / portfolio | `ASK` |
| Hack The Box / TryHackMe profile | `ASK` |
| Current city | Pune (taken from the current job location. Confirm.) |

## 2. Target job titles

| # | Title | Fit | Reason |
|---|---|---|---|
| 1 | **Penetration Tester / Penetration Testing Engineer** | Strong | Same as current role |
| 2 | **VAPT Analyst / VAPT Engineer** | Strong | Web and internal network testing, Nessus, CVSS, reporting |
| 3 | **Application Security Engineer (junior)** | Strong | Burp Suite, OWASP, remediation work with development teams |
| 4 | **Security Consultant, Offensive Security** | Good | Testing plus report writing. Consulting firms often call pentesters this |
| 5 | **Offensive Security Engineer** | Good | Professional pentesting plus AD and C2 lab work |
| 6 | **Red Team Analyst / Red Team Operator (junior)** | Stretch | Skills are relevant, but red team experience is lab-only |
| 7 | **Digital Forensics Analyst (junior)** | Backup | Police cyber cell internship plus browser forensics project |

**Share of applications:** about 70% to titles 1 to 3, 20% to titles 4 and 5, 10% to titles 6 and 7.

**Search keywords:** penetration tester, pentester, VAPT, application security, AppSec, web security testing, offensive security, ethical hacker, red team, adversary simulation, security consultant VAPT, DFIR analyst

**Skip titles containing:** Senior, Lead, Principal, Manager, Architect, Head, Sales, GRC-only, QA-only

## 3. Job preferences

| Field | Value |
|---|---|
| Expected salary | ₹12 to 15 LPA |
| Figure to enter when one number is required | ₹12 LPA (change `expected_ctc` in `answers.json` to enter a higher figure) |
| Lowest acceptable salary | ₹12 LPA |
| Current salary | ₹9 LPA |
| Notice period | 3 months |
| Preferred cities | Open to any |
| Remote / hybrid / on-site | Open to any |
| Willing to relocate | Yes |
| Work authorisation | Yes, India |
| Shift work or client travel | `ASK` |
| Companies to avoid | Johnson Controls and its group companies (current employer). Others: `ASK` |

**Salary filter:** when a post lists pay with a maximum below the lowest acceptable salary, skip it. When no pay is listed, keep the job.

## 4. Experience

| Type | Duration |
|---|---|
| Johnson Controls | About 1 year: intern Jan to Jun 2026, then Graduate Engineer Trainee (GET) from Jun 2026. The GET role runs to Jun 2027, then converts to full-time. |
| Earlier internships | About 6 months (Jun to Nov 2025) |

**For forms:** enter 1 year of experience. If a form asks for full-time experience only, the agent stops and asks you. Apply to posts asking for 0 to 2 years, and to 3-year posts only when the skills match closely.

### Johnson Controls India, Pune
**Graduate Engineer Trainee, Penetration Testing: Jun 2026 to present**
**Penetration Testing Intern: Jan 2026 to Jun 2026**

- Web application and internal network penetration testing, aligned with the OWASP testing methodology
- Assessments with Burp Suite Professional, finding SQL injection, XSS, IDOR, CSRF and authentication flaws
- Reconnaissance, exploitation and traffic analysis with Nmap, Metasploit, Nessus, Wireshark and OWASP ZAP
- Vulnerability assessments and security audits covering misconfigurations and exposure risks
- Manual and automated testing that simulates real attack scenarios
- CVSS scoring, technical reports and remediation recommendations
- Work with development and product teams on secure coding and fixes
- AI-assisted vulnerability analysis and pattern recognition

### Digital Forensics Intern, Delhi Police Cyber Cell (IFSO)
**Aug 2025 to Nov 2025**

- Assisted forensic acquisition and analysis of phones and laptops
- Assisted in 15+ cybercrime investigations, including evidence analysis and case documentation
- Built a browser forensics tool that extracts history, cookies, saved credentials and session data
- Helped correlate forensic data with OSINT and malware analysis findings

### Cybersecurity and Policy Research Intern, NITI Aayog
**Jun 2025 to Aug 2025**

- Researched emerging threats, attack vectors and global security trends for policy recommendations
- Assisted in reviewing national and international security frameworks for gaps
- Prepared research briefs, technical summaries and presentations

## 5. Skills by evidence level

| Level | Skills | How to describe them |
|---|---|---|
| **Professional** | Web app and internal network pentesting, Burp Suite Professional, Nmap, Metasploit, Nessus, Wireshark, OWASP ZAP, CVSS, VAPT reporting | "Professional experience" |
| **Internship** | Digital forensics, evidence handling, OSINT, exposure to malware analysis | "Internship experience" |
| **Lab only** | Active Directory attacks (Pass-the-Hash, Pass-the-Ticket, DCSync), lateral movement, C2 (Havoc, Sliver, Mythic, Cobalt Strike), MITRE ATT&CK emulation, Hack The Box, TryHackMe | "Hands-on lab experience" |
| **Listed, level not stated** | Kerberos, LDAP, NTLM, SMB, WinRM, Veil, BeEF, GoPhish, payload development (shellcode, loaders) | List as skills only. Level: `ASK` |
| **Projects** | HDBSCAN, XGBoost, Prometheus, Grafana, log analysis | "Project experience" |
| **Programming and tools** | Python, Bash, JavaScript, HTML, CSS, SQL, Git, GitHub, Linux, React, WordPress | List as skills |

## 6. Projects

**AI Threat Intelligence and Monitoring System**
Threat detection pipeline using HDBSCAN clustering and XGBoost for anomaly detection and classification. Includes real-time monitoring in Prometheus and Grafana, plus automated log processing and threat scoring.
Use for: AppSec, detection-related and AI security roles.

**Advanced Browser Forensics and Investigation Framework**
Cross-browser tool that extracts and visualises history, cookies, downloads, bookmarks and saved credentials. Includes safe database handling, artifact correlation and HTML, PDF and CSV reports.
Use for: forensics roles, and as proof of Python tool building if Python was the language used (`ASK`).

**Active Directory Red Team Lab**
Self-hosted AD environment for assumed-breach practice, credential attacks, lateral movement and C2 operations.
Use for: red team and offensive security roles.

## 7. Education and certifications

| Item | Detail |
|---|---|
| B.Tech Computer Science | Shri Balwant Institute of Technology (SBIT), GGSIPU, Sonipat. Graduation listed as Nov 2026 |
| Degree status | Completed (passed) |
| B.Tech start date and CGPA | `ASK` |
| Class 12 | Bhai Parmanand Vidya Mandir, New Delhi, May 2022 |
| Class 10 | Same school. Year `ASK`: the old CV said May 2022, which is now the Class 12 date. Left off the CV until confirmed. |
| Certification | Google Cybersecurity Professional Certificate, Coursera, Sep 2024 |

**Training, not certifications:** Web Application Penetration Testing, VAPT, Network Security and Digital Forensics. The CV gives no issuer for these, so do not enter them in certification fields until one is supplied.

**Not held according to the CV:** OSCP, CRTP, CEH, eJPT. Answer "No" if a form asks. Skip jobs where one of these is mandatory.

## 8. CV versions the agent should produce

| Version | For titles | Lead with | Move down or shorten |
|---|---|---|---|
| **A. Pentest / VAPT** | 1, 2, 4 | Johnson Controls work, Burp Suite, reporting | C2 tooling, policy internship |
| **B. AppSec** | 3 | OWASP findings, developer collaboration, Python | AD attacks, forensics |
| **C. Offensive / Red Team** | 5, 6 | Pentest work, then AD lab and ATT&CK | Policy internship, React, WordPress |
| **D. Forensics** | 7 | Cyber cell internship, forensics tool | C2 tooling, payload development |

Keep each version to 1 or 2 pages. The current CV is 3 pages.

### Base summary, version A
Penetration testing engineer with about a year of professional experience in web application and internal network testing. Skilled in Burp Suite Professional, Nmap, Nessus and Metasploit, with findings scored in CVSS and reported with clear remediation steps. Builds on internships in digital forensics and cybersecurity research, plus hands-on Active Directory lab practice.

## 9. Match scoring

| Factor | Points |
|---|---|
| Title and duties match section 2 | 30 |
| Required skills at professional level | 30 |
| Experience range includes 1 year | 20 |
| Location and work mode fit | 10 |
| Salary fit, or salary not listed | 10 |

Apply at 70 or above. India locations score 10, remote 8, unknown 5. Jobs outside India are skipped until work authorisation is answered.

## 10. Questions still open

**Blocking for many forms**

1. Exact job titles at Johnson Controls for the intern and GET periods, as they appear on your offer letters.
2. Which bullets belong to the internship and which to the GET role, if they differ.
3. Is "open to any location" limited to India? The agent assumes yes.

**Useful**

4. B.Tech start year and CGPA
5. Class 10 year
6. Measurable results from Johnson Controls that you are allowed to share
7. GitHub, portfolio, Hack The Box and TryHackMe links
8. Issuers and dates for the three training items
9. Reason for leaving the current role
10. Shift work and client travel
11. Date of birth, if you want the agent to fill it
12. Other companies to avoid
