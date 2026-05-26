from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Optional, Protocol, TypedDict, cast

SOURCE_URL = "https://raw.githubusercontent.com/entr0pia/SwitchyOmega-Whitelist/master/white-list.sorl"
DOMAIN_FILE = "sorl-white-domain.txt"
IP_FILE = "sorl-white-ip.txt"
SUMMARY_FILE = "summary.json"

IP_WILDCARD_RE = re.compile(r"^(\d{1,3}|\*)\.(\d{1,3}|\*)\.(\d{1,3}|\*)\.(\d{1,3}|\*)$")
DOMAIN_RE = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z0-9-]+$", re.IGNORECASE)
SIMPLE_DOMAIN_RE = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+$", re.IGNORECASE)
WILDCARD_SUFFIX_RE = re.compile(r"^[a-z0-9*.-]+$", re.IGNORECASE)


class UnsupportedEntry(TypedDict):
    line: int
    value: str
    reason: str


class UrlopenResponse(Protocol):
    def __enter__(self) -> UrlopenResponse: ...
    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None) -> None: ...
    def read(self) -> bytes: ...


@dataclass(frozen=True)
class ConversionResult:
    source: str
    domains: list[str]
    ipcidrs: list[str]
    unsupported: list[UnsupportedEntry]


@dataclass(frozen=True)
class CliOptions:
    source_url: str
    input_path: str | None
    output_dir: str
    fail_on_unsupported: bool


def _unsupported(line_number: int, value: str, reason: str) -> UnsupportedEntry:
    return {"line": line_number, "value": value, "reason": reason}


def _convert_ip_wildcard(value: str) -> str | None:
    match = IP_WILDCARD_RE.match(value)
    if not match:
        return None

    parts = match.groups()
    fixed_parts: list[str] = []
    wildcard_seen = False
    fixed_count = 0
    for part in parts:
        if part == "*":
            wildcard_seen = True
            fixed_parts.append("0")
            continue
        if wildcard_seen:
            return None
        octet = int(part)
        if octet > 255:
            return None
        fixed_count += 1
        fixed_parts.append(str(octet))

    if fixed_count == 0:
        return None

    prefix = fixed_count * 8
    network = ipaddress.ip_network(".".join(fixed_parts) + f"/{prefix}", strict=False)
    return str(network)


def _convert_domain(value: str) -> str | None:
    lower = value.lower()
    if lower.startswith("*."):
        suffix = lower[2:]
        if suffix and "/" not in suffix and "@" not in suffix and "!" not in suffix and WILDCARD_SUFFIX_RE.match(suffix):
            return "." + suffix
        return None
    if SIMPLE_DOMAIN_RE.match(lower):
        return lower
    return None


def _sort_ipcidrs(networks: set[str]) -> list[str]:
    ipv4_networks = [ipaddress.IPv4Network(item) for item in networks]
    collapsed = list(ipaddress.collapse_addresses(ipv4_networks))
    collapsed.sort(key=lambda item: (int(item.network_address), item.prefixlen))
    return [str(item) for item in collapsed]


def convert_lines(lines: Sequence[str], source: str) -> ConversionResult:
    domains: set[str] = set()
    ipcidrs: set[str] = set()
    unsupported: list[UnsupportedEntry] = []

    for line_number, raw_line in enumerate(lines, start=1):
        value = raw_line.strip()
        if not value or value.startswith(";") or value.startswith("#") or (value.startswith("[") and value.endswith("]")):
            continue

        ipcidr = _convert_ip_wildcard(value)
        if ipcidr is not None:
            ipcidrs.add(ipcidr)
            continue

        domain = _convert_domain(value)
        if domain is not None:
            domains.add(domain)
            continue

        unsupported.append(_unsupported(line_number, value, "unsupported SwitchyOmega condition"))

    return ConversionResult(source=source, domains=sorted(domains), ipcidrs=_sort_ipcidrs(ipcidrs), unsupported=unsupported)


def _read_source(options: CliOptions) -> tuple[str, str]:
    if options.input_path is not None:
        path = Path(options.input_path)
        return str(path), path.read_text(encoding="utf-8", errors="replace")

    response = cast(UrlopenResponse, urllib.request.urlopen(options.source_url, timeout=60))
    with response:
        body = response.read()
    return options.source_url, body.decode("utf-8", errors="replace")


def _write_outputs(result: ConversionResult, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    _ = (output_dir / DOMAIN_FILE).write_text("\n".join(result.domains) + ("\n" if result.domains else ""), encoding="utf-8")
    _ = (output_dir / IP_FILE).write_text("\n".join(result.ipcidrs) + ("\n" if result.ipcidrs else ""), encoding="utf-8")
    summary = {
        "source": result.source,
        "domain_count": len(result.domains),
        "ip_count": len(result.ipcidrs),
        "unsupported_count": len(result.unsupported),
        "unsupported": result.unsupported,
    }
    _ = (output_dir / SUMMARY_FILE).write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Convert SwitchyOmega white-list.sorl into Mihomo text rulesets.")
    _ = parser.add_argument("--source-url", default=SOURCE_URL, help="Remote SwitchyOmega .sorl URL used when --input is omitted.")
    _ = parser.add_argument("--input", dest="input_path", help="Local .sorl file path. When omitted, --source-url is downloaded.")
    _ = parser.add_argument("--output-dir", default="dist", help="Directory for generated text rulesets and summary.json.")
    _ = parser.add_argument("--fail-on-unsupported", action="store_true", help="Exit with status 1 when unsupported lines are found.")
    return parser


def parse_options(argv: Sequence[str] | None) -> CliOptions:
    namespace = build_parser().parse_args(argv)
    return CliOptions(
        source_url=cast(str, namespace.source_url),
        input_path=cast(Optional[str], namespace.input_path),
        output_dir=cast(str, namespace.output_dir),
        fail_on_unsupported=cast(bool, namespace.fail_on_unsupported),
    )


def main(argv: Sequence[str] | None = None) -> int:
    options = parse_options(argv)
    source, text = _read_source(options)
    result = convert_lines(text.splitlines(), source=source)
    _write_outputs(result, Path(options.output_dir))

    print(f"source={result.source}")
    print(f"domains={len(result.domains)}")
    print(f"ipcidrs={len(result.ipcidrs)}")
    print(f"unsupported={len(result.unsupported)}")

    if result.unsupported and options.fail_on_unsupported:
        for item in result.unsupported[:10]:
            print(f"unsupported line {item['line']}: {item['value']} ({item['reason']})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
