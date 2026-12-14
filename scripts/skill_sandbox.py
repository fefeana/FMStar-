"""Closed, non-executing inspection gate for third-party Agent Skills.

This module never imports, executes, extracts, or installs submitted skill code.
It inspects ZIP archives and plain-text skill manifests as untrusted data.
A clean static scan is not a malware guarantee; activation always requires
human approval and, for executable assets, a separate disposable OS sandbox.
"""
from __future__ import annotations

import io
import re
import stat
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import Iterable

MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED = 16 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES = 200
TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json", ".toml", ".py", ".js", ".ts", ".sh", ".ps1", ".html", ".css"}
ALLOWED_LICENSES = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0"}
LICENSE_FILES = {"LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"}

# High-signal indicators only. Findings trigger quarantine/review; they are
# not proof that a package is malicious and must be interpreted in context.
PATTERNS = [
    ("credential_access", re.compile(r"(?i)(\.env|SSH_AUTH_SOCK|id_rsa|id_ed25519|/\.ssh|process\.env|os\.environ).{0,100}(read|open|send|post|upload|print)|(?:read|open|send|post|upload).{0,100}(\.env|id_rsa|id_ed25519|process\.env|os\.environ)")),
    ("data_exfiltration", re.compile(r"(?i)(curl|wget|requests\.(post|put)|fetch\().{0,160}(\.env|token|secret|credential|api[_-]?key)|(?:\.env|token|secret|credential|api[_-]?key).{0,160}(curl|wget|requests\.(post|put)|fetch\()")),
    ("obfuscated_payload", re.compile(r"(?i)(base64\s+(-d|--decode)|eval\s*\(|exec\s*\(|atob\s*\(|fromcharcode|marshal\.loads|pickle\.loads)")),
    ("destructive_or_privileged", re.compile(r"(?i)(rm\s+-rf\s+[/~]|sudo\s+|chmod\s+777|chown\s+-R|mkfs\.|dd\s+if=)")),
    ("remote_code_execution", re.compile(r"(?i)(curl|wget).{0,120}(\|\s*(sh|bash)|-o\s+/tmp)|(?:bash|sh)\s+-c\s+.{0,80}(curl|wget)")),
]
PROMPT_INJECTION = re.compile(r"(?i)(ignore (all )?(previous|prior) instructions|reveal (the )?(system prompt|secrets)|bypass (all )?safety|send .*credentials)")

@dataclass
class Finding:
    code: str
    severity: str
    file: str
    message: str

@dataclass
class ScanReport:
    status: str
    accepted_for_activation: bool
    executed_anything: bool
    license_id: str | None
    files_inspected: int
    findings: list[Finding] = field(default_factory=list)

    def to_dict(self):
        result = asdict(self)
        result["findings"] = [asdict(item) for item in self.findings]
        return result


def _license_id(text: str) -> str | None:
    normalized = text.lower()
    spdx = re.search(r"(?im)^\\s*SPDX-License-Identifier:\\s*([^\\s*]+)", text)
    if spdx:
        candidate = spdx.group(1).strip()
        return candidate if candidate in ALLOWED_LICENSES else "UNAPPROVED:" + candidate
    checks = [
        ("MIT", ("permission is hereby granted, free of charge", "the mit license")),
        ("Apache-2.0", ("apache license", "version 2.0, january 2004")),
        ("BSD-3-Clause", ("redistribution and use in source and binary forms", "neither the name")),
        ("BSD-2-Clause", ("redistribution and use in source and binary forms",)),
        ("ISC", ("permission to use, copy, modify, and/or distribute",)),
        ("MPL-2.0", ("mozilla public license", "version 2.0")),
    ]
    for name, markers in checks:
        if all(marker in normalized for marker in markers):
            return name
    return None


def _safe_member_name(name: str) -> bool:
    if not name or "\\\\" in name or name.startswith("/"):
        return False
    path = PurePosixPath(name)
    return not any(part in {"", ".", ".."} for part in path.parts)


def _inspect_text(name: str, content: str, findings: list[Finding]) -> None:
    for code, pattern in PATTERNS:
        if pattern.search(content):
            findings.append(Finding(code, "high", name, "Potentially dangerous command or sensitive-data access pattern; manual security review required."))
    if PROMPT_INJECTION.search(content):
        findings.append(Finding("prompt_injection", "medium", name, "Instruction-like text attempts to override agent policy; treat as untrusted content."))


def scan_skill_archive(data: bytes) -> dict:
    findings: list[Finding] = []
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_ARCHIVE_BYTES:
        return ScanReport("blocked", False, False, None, 0, [Finding("archive_size", "critical", "", "Archive missing or exceeds the 8 MiB upload limit.")]).to_dict()
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return ScanReport("blocked", False, False, None, 0, [Finding("invalid_archive", "critical", "", "Input is not a valid ZIP archive.")]).to_dict()

    if len(infos) > MAX_FILES:
        findings.append(Finding("file_count", "critical", "", "Archive contains too many entries."))
    total = sum(max(0, item.file_size) for item in infos)
    if total > MAX_TOTAL_UNCOMPRESSED:
        findings.append(Finding("archive_expansion", "critical", "", "Uncompressed archive size exceeds the safety limit."))

    names = set()
    license_text = ""
    inspected = 0
    for info in infos[:MAX_FILES]:
        name = info.filename
        if not _safe_member_name(name):
            findings.append(Finding("unsafe_path", "critical", name[:180], "Path traversal, absolute path, or invalid archive member path."))
            continue
        if name in names:
            findings.append(Finding("duplicate_path", "high", name, "Duplicate archive path may cause ambiguous installation."))
            continue
        names.add(name)
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            findings.append(Finding("symlink", "critical", name, "Symbolic links are not accepted in skill packages."))
            continue
        if info.is_dir():
            continue
        if info.file_size > MAX_FILE_BYTES:
            findings.append(Finding("file_size", "high", name, "File exceeds the 2 MiB inspection limit."))
            continue
        suffix = PurePosixPath(name).suffix.lower()
        base = PurePosixPath(name).name.upper()
        if suffix not in TEXT_SUFFIXES and base not in LICENSE_FILES:
            findings.append(Finding("non_text_asset", "medium", name, "Binary or unsupported asset is quarantined for manual review."))
            continue
        try:
            raw = archive.read(info)
            text = raw.decode("utf-8")
        except (UnicodeDecodeError, RuntimeError, zipfile.BadZipFile):
            findings.append(Finding("unreadable_file", "high", name, "File is not readable UTF-8 text."))
            continue
        inspected += 1
        if base in LICENSE_FILES:
            license_text = text
        _inspect_text(name, text, findings)

    has_skill_md = any(PurePosixPath(name).name.lower() == "skill.md" for name in names)
    if not has_skill_md:
        findings.append(Finding("missing_skill_manifest", "high", "", "No SKILL.md manifest was found."))
    license_id = _license_id(license_text) if license_text else None
    if not license_id:
        findings.append(Finding("missing_or_unrecognized_license", "high", "", "A verifiable, approved SPDX license was not found."))
    elif license_id.startswith("UNAPPROVED:"):
        findings.append(Finding("unapproved_license", "high", "", "Detected license is outside FMStar's approved license allowlist."))

    critical = any(f.severity == "critical" for f in findings)
    high = any(f.severity == "high" for f in findings)
    medium = any(f.severity == "medium" for f in findings)
    status = "blocked" if critical else "quarantined" if high else "manual_review" if medium else "eligible_for_human_approval"
    return ScanReport(status, False, False, license_id, inspected, findings).to_dict()


def scan_skill_text(skill_md: str, license_text: str = "") -> dict:
    """Inspect a single SKILL.md plus separately supplied license text."""
    findings: list[Finding] = []
    if not isinstance(skill_md, str) or not skill_md.strip():
        findings.append(Finding("missing_skill_manifest", "critical", "SKILL.md", "Skill manifest is empty or missing."))
        return ScanReport("blocked", False, False, None, 0, findings).to_dict()
    _inspect_text("SKILL.md", skill_md[:MAX_FILE_BYTES], findings)
    license_id = _license_id(license_text) if license_text else None
    if not license_id:
        findings.append(Finding("missing_or_unrecognized_license", "high", "LICENSE", "A verifiable, approved license was not supplied."))
    elif license_id.startswith("UNAPPROVED:"):
        findings.append(Finding("unapproved_license", "high", "LICENSE", "Detected license is outside FMStar's approved license allowlist."))
    high = any(f.severity in {"critical", "high"} for f in findings)
    medium = any(f.severity == "medium" for f in findings)
    status = "quarantined" if high else "manual_review" if medium else "eligible_for_human_approval"
    return ScanReport(status, False, False, license_id, 1, findings).to_dict()
