# FMStar Closed Skill Security Sandbox

## Purpose

Every third-party Agent Skill is treated as untrusted input and inspected before it can enter the trusted skill library. The scanner is a **non-executing preflight gate**: it does not import Python, run shell commands, install packages, extract archives to disk, or grant network access.

## Gate states

- `blocked`: malformed archive, unsafe path, symlink, or critical structural risk.
- `quarantined`: missing/unrecognized/unapproved license or high-risk code/data-access indicators.
- `manual_review`: instruction-injection indicators or unsupported assets need human review.
- `eligible_for_human_approval`: static checks found no configured indicators; a human must still approve activation.

No state automatically activates a skill. The API integration must keep all submitted skills outside the active skill search path until approval.

## Inspection limits

- ZIP input maximum: 8 MiB.
- Maximum 200 entries and 16 MiB expanded size.
- Maximum inspected text file: 2 MiB.
- Reject absolute paths, traversal segments, duplicate paths, and symlinks.
- Inspect supported UTF-8 text only. Binary assets and unsupported file types remain quarantined for review.
- License allowlist: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0. This is a project policy, not legal advice. A license match must be verified against the complete upstream license and applies only if the submitter has rights to grant it.

## Important limitations

Static pattern scanning cannot prove that a skill is malware-free, establish copyright ownership, or validate every license obligation. A clean report means only that configured static checks did not detect a listed indicator. It is not a security certification.

Skills containing executable scripts, dependencies, binaries, or install hooks must receive a second-stage review in a disposable OS-level microVM with no secrets, no host mounts, strict resource limits, and network egress denied by default. Never run an untrusted skill inside the FMStar web process or on the Render Free web service. The optional Render Sandboxes service is a separate, beta infrastructure capability and requires its own credentials, workspace, cost review, and operational integration.

## Activation policy

1. Preserve the original package and source URL/commit.
2. Run this static inspection.
3. Verify repository provenance and the full license text.
4. Manually review all flagged files and declared dependencies.
5. If executable content exists, run a separate disposable sandbox test.
6. Require explicit maintainer approval.
7. Copy only reviewed files into the trusted skills directory; record source, version, license, report, and approval.
8. Re-scan whenever the source commit or package contents change.

The scanner intentionally returns `accepted_for_activation: false` for every report. An approval workflow/API and OS-level sandbox runner are separate components and must be implemented before claiming end-to-end quarantine/activation is operational.
