from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import TypedDict, cast

from scripts.convert_sorl import ConversionResult, convert_lines, main


class Summary(TypedDict):
    source: str
    domain_count: int
    ip_count: int
    unsupported_count: int


def _summary(path: Path) -> Summary:
    return cast(Summary, json.loads(path.read_text(encoding="utf-8")))


class ConvertSorlTest(unittest.TestCase):
    def test_convert_lines_normalizes_domains_and_collapses_ipcidr(self) -> None:
        lines = [
            "",
            "; comment",
            "# another comment",
            "[SwitchyOmega Conditions]",
            "*.Example.COM",
            "Plain.Example.COM",
            "plain.example.com",
            "10.*.*.*",
            "172.16.*.*",
            "172.17.*.*",
            "172.18.*.*",
            "172.19.*.*",
            "172.20.*.*",
            "172.21.*.*",
            "172.22.*.*",
            "172.23.*.*",
            "172.24.*.*",
            "172.25.*.*",
            "172.26.*.*",
            "172.27.*.*",
            "172.28.*.*",
            "172.29.*.*",
            "172.30.*.*",
            "172.31.*.*",
            "169.254.*.*",
            "192.168.*.*",
        ]

        result = convert_lines(lines, source="fixture.sorl")

        self.assertEqual(
            result,
            ConversionResult(
                source="fixture.sorl",
                domains=[".example.com", "plain.example.com"],
                ipcidrs=[
                    "10.0.0.0/8",
                    "169.254.0.0/16",
                    "172.16.0.0/12",
                    "192.168.0.0/16",
                ],
                unsupported=[],
            ),
        )

    def test_convert_lines_keeps_switchyomega_wildcard_suffixes(self) -> None:
        result = convert_lines(["*.cn", "*.edu.*", "*.xn--fiqs8s"], source="wildcard.sorl")

        self.assertEqual(result.domains, [".cn", ".edu.*", ".xn--fiqs8s"])
        self.assertEqual(result.unsupported, [])

    def test_convert_lines_reports_unsupported_entries(self) -> None:
        result = convert_lines(["*foo*", "http://example.com", "127.*.0.*"], source="bad.sorl")

        self.assertEqual([item["value"] for item in result.unsupported], ["*foo*", "http://example.com", "127.*.0.*"])
        self.assertTrue(all(item["reason"] for item in result.unsupported))

    def test_cli_writes_outputs_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "white-list.sorl"
            _ = source.write_text("\n".join([
                "; comment",
                "[SwitchyOmega Conditions]",
                "*.Example.COM",
                "plain.example.com",
                "10.*.*.*",
                "169.254.*.*",
                "172.16.*.*",
                "172.17.*.*",
                "172.18.*.*",
                "172.19.*.*",
                "172.20.*.*",
                "172.21.*.*",
                "172.22.*.*",
                "172.23.*.*",
                "172.24.*.*",
                "172.25.*.*",
                "172.26.*.*",
                "172.27.*.*",
                "172.28.*.*",
                "172.29.*.*",
                "172.30.*.*",
                "172.31.*.*",
                "192.168.*.*",
            ]) + "\n", encoding="utf-8")

            exit_code = main(["--input", str(source), "--output-dir", str(root / "dist"), "--fail-on-unsupported"])

            self.assertEqual(exit_code, 0)
            self.assertEqual((root / "dist" / "sorl-white-domain.txt").read_text(encoding="utf-8").splitlines(), [
                ".example.com",
                "plain.example.com",
            ])
            self.assertEqual((root / "dist" / "sorl-white-ip.txt").read_text(encoding="utf-8").splitlines(), [
                "10.0.0.0/8",
                "169.254.0.0/16",
                "172.16.0.0/12",
                "192.168.0.0/16",
            ])
            summary = _summary(root / "dist" / "summary.json")
            self.assertEqual(summary["source"], str(source))
            self.assertEqual(summary["domain_count"], 2)
            self.assertEqual(summary["ip_count"], 4)
            self.assertEqual(summary["unsupported_count"], 0)

    def test_cli_summary_is_deterministic_for_same_input(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "white-list.sorl"
            _ = source.write_text("plain.example.com\n10.*.*.*\n", encoding="utf-8")
            output_dir = root / "dist"

            self.assertEqual(main(["--input", str(source), "--output-dir", str(output_dir), "--fail-on-unsupported"]), 0)
            first_summary_text = (output_dir / "summary.json").read_text(encoding="utf-8")
            first_summary = _summary(output_dir / "summary.json")
            self.assertNotIn("generated_at", first_summary)

            self.assertEqual(main(["--input", str(source), "--output-dir", str(output_dir), "--fail-on-unsupported"]), 0)
            second_summary_text = (output_dir / "summary.json").read_text(encoding="utf-8")

            self.assertEqual(second_summary_text, first_summary_text)

    def test_cli_fails_on_unsupported_when_requested(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "white-list.sorl"
            _ = source.write_text("*foo*\n", encoding="utf-8")

            exit_code = main(["--input", str(source), "--output-dir", str(root / "dist"), "--fail-on-unsupported"])

            self.assertEqual(exit_code, 1)
            summary = _summary(root / "dist" / "summary.json")
            self.assertEqual(summary["unsupported_count"], 1)


if __name__ == "__main__":
    unittest.main()
