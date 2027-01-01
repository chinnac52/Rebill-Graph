"""Dated pricing pack tests. All packs and transcripts are synthetic."""

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rebillgraph import (
    PRICING_PACK_SCHEMA, PROFILE_SCHEMA, inspect_pricing_pack,
    pricing_pack_models, profile_sessions, profile_transcript,
    render_human, resolve_pricing, validate_output,
    validate_pricing_pack)
from rebillgraph.cli import main

ROOT = Path(__file__).resolve().parents[1]

PACK = {
    "name": "synthetic-pack",
    "schema_version": 1,
    "description": "Synthetic pack for tests. Not a price claim.",
    "rates": [
        {
            "model": "synthetic-model-a",
            "price_per_million_tokens": 2,
            "cache_read_price_per_million_tokens": 0.2,
            "cache_write_price_per_million_tokens": 2.5,
            "output_price_per_million_tokens": 10,
            "currency": "USD",
            "source": "synthetic provider price page",
            "date": "2026-01-01",
        },
        {
            "model": "synthetic-model-b",
            "price_per_million_tokens": 5,
            "currency": "USD",
            "source": "synthetic invoice reference",
            "date": "2026-06-01",
        },
    ],
}


def write_json(directory, name, payload):
    path = Path(directory) / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def write_transcript(directory):
    path = Path(directory) / "transcript.jsonl"
    rows = [
        {"role": "system", "content": "Follow the repository rules."},
        {"role": "system", "content": "Follow the repository rules."},
        {"role": "assistant", "content": "Done.",
         "usage": {"input_tokens": 1000000,
                   "cache_read_input_tokens": 500000,
                   "cache_creation_input_tokens": 100000,
                   "output_tokens": 200000}},
    ]
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


class PricingPackValidationTests(unittest.TestCase):
    def test_valid_pack_and_models(self):
        clean = validate_pricing_pack(copy.deepcopy(PACK))
        self.assertEqual(clean["name"], "synthetic-pack")
        self.assertEqual(
            pricing_pack_models(PACK),
            ["synthetic-model-a", "synthetic-model-b"])
        self.assertEqual(validate_output(PACK, "pricing-pack"), [])

    def test_rate_without_source_is_rejected(self):
        pack = copy.deepcopy(PACK)
        del pack["rates"][0]["source"]
        with self.assertRaisesRegex(ValueError, "source"):
            validate_pricing_pack(pack)
        self.assertTrue(validate_output(pack, "pricing-pack"))

    def test_rate_without_date_is_rejected(self):
        pack = copy.deepcopy(PACK)
        del pack["rates"][1]["date"]
        with self.assertRaisesRegex(ValueError, "date"):
            validate_pricing_pack(pack)
        self.assertTrue(validate_output(pack, "pricing-pack"))

    def test_bad_pack_shapes_are_rejected(self):
        cases = []
        pack = copy.deepcopy(PACK)
        pack["rates"][0]["date"] = "1 Jan 2026"
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["rates"][0]["date"] = "2026-02-30"
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["rates"][1]["model"] = "synthetic-model-a"
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["rates"] = []
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["schema_version"] = 2
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["rates"][0]["price_per_million_tokens"] = -1
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["rates"][0]["price_per_million_tokens"] = True
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        pack["rates"][0]["input_price"] = 2
        cases.append(pack)
        pack = copy.deepcopy(PACK)
        del pack["name"]
        cases.append(pack)
        for bad in cases:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_pricing_pack(bad)


class PricingResolveTests(unittest.TestCase):
    def test_model_selection_rules(self):
        resolved = resolve_pricing(
            pricing_pack=PACK, pricing_model="synthetic-model-b",
            as_of="2026-06-15")
        self.assertEqual(resolved["origin"], "pricing_pack")
        self.assertEqual(resolved["pack_name"], "synthetic-pack")
        self.assertEqual(resolved["model"], "synthetic-model-b")
        self.assertEqual(resolved["price_per_million_tokens"], 5.0)
        self.assertFalse(resolved["stale"])
        self.assertEqual(resolved["age_days"], 14)
        with self.assertRaisesRegex(ValueError, "more than one model"):
            resolve_pricing(pricing_pack=PACK, as_of="2026-06-15")
        with self.assertRaisesRegex(ValueError, "no rate for model"):
            resolve_pricing(pricing_pack=PACK, pricing_model="missing",
                            as_of="2026-06-15")
        single = copy.deepcopy(PACK)
        single["rates"] = single["rates"][:1]
        resolved = resolve_pricing(pricing_pack=single, as_of="2026-01-10")
        self.assertEqual(resolved["model"], "synthetic-model-a")

    def test_stale_pack_warning_and_threshold(self):
        resolved = resolve_pricing(
            pricing_pack=PACK, pricing_model="synthetic-model-a",
            as_of="2026-06-01")
        self.assertTrue(resolved["stale"])
        self.assertEqual(resolved["age_days"], 151)
        self.assertTrue(any("Stale pricing" in warning
                            for warning in resolved["warnings"]))
        fresh = resolve_pricing(
            pricing_pack=PACK, pricing_model="synthetic-model-a",
            as_of="2026-06-01", stale_after_days=365)
        self.assertFalse(fresh["stale"])
        self.assertEqual(fresh["warnings"], [])

    def test_future_pack_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "after the as of date"):
            resolve_pricing(
                pricing_pack=PACK, pricing_model="synthetic-model-b",
                as_of="2026-01-01")

    def test_override_keeps_pack_provenance_for_untouched_rates(self):
        resolved = resolve_pricing(
            pricing_pack=PACK, pricing_model="synthetic-model-a",
            price_override={
                "price_per_million_tokens": 3,
                "source": "synthetic checked price page",
                "date": "2026-06-01",
            },
            as_of="2026-06-15")
        self.assertEqual(resolved["origin"], "pricing_pack_with_override")
        self.assertEqual(resolved["price_per_million_tokens"], 3.0)
        self.assertEqual(
            resolved["cache_read_price_per_million_tokens"], 0.2)
        self.assertEqual(resolved["overridden_fields"],
                         ["price_per_million_tokens"])
        self.assertEqual(
            resolved["rate_provenance"]["price_per_million_tokens"],
            {"source": "synthetic checked price page",
             "date": "2026-06-01", "origin": "price_override"})
        self.assertEqual(
            resolved["rate_provenance"]
            ["cache_read_price_per_million_tokens"]["date"],
            "2026-01-01")
        # The inherited tier rates are stale even though the override
        # is fresh, and the warning names them, not the new rate.
        self.assertTrue(resolved["stale"])
        stale = [w for w in resolved["warnings"]
                 if w.startswith("Stale pricing")]
        self.assertEqual(len(stale), 1)
        self.assertTrue(stale[0].startswith(
            "Stale pricing: cache_read_price_per_million_tokens, "
            "cache_write_price_per_million_tokens, "
            "output_price_per_million_tokens dated 2026-01-01"))

    def test_override_needs_own_source_and_date(self):
        for override in (
                {"price_per_million_tokens": 3, "date": "2026-06-01"},
                {"price_per_million_tokens": 3, "source": "synthetic"},
                {"source": "synthetic", "date": "2026-06-01"},
                {"price_per_million_tokens": 3, "source": "synthetic",
                 "date": "June 2026"}):
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    resolve_pricing(
                        pricing_pack=PACK,
                        pricing_model="synthetic-model-a",
                        price_override=override, as_of="2026-06-15")

    def test_currency_override_must_cover_inherited_tiers(self):
        with self.assertRaisesRegex(ValueError, "currency"):
            resolve_pricing(
                pricing_pack=PACK, pricing_model="synthetic-model-a",
                price_override={
                    "price_per_million_tokens": 3, "currency": "GBP",
                    "source": "synthetic", "date": "2026-06-01"},
                as_of="2026-06-15")
        resolved = resolve_pricing(
            pricing_pack=PACK, pricing_model="synthetic-model-a",
            price_override={
                "price_per_million_tokens": 3,
                "cache_read_price_per_million_tokens": 0.3,
                "cache_write_price_per_million_tokens": 3.5,
                "output_price_per_million_tokens": 12,
                "currency": "GBP", "source": "synthetic",
                "date": "2026-06-01"},
            as_of="2026-06-15")
        self.assertEqual(resolved["currency"], "GBP")
        self.assertIn("currency", resolved["overridden_fields"])
        self.assertFalse(resolved["stale"])

    def test_conflicting_pricing_routes_are_rejected(self):
        config = {"price_per_million_tokens": 1, "currency": "USD",
                  "source": "synthetic", "date": "2026-06-01"}
        with self.assertRaises(ValueError):
            resolve_pricing(price_config=config, pricing_pack=PACK)
        with self.assertRaises(ValueError):
            resolve_pricing(price_override={
                "price_per_million_tokens": 1, "source": "synthetic",
                "date": "2026-06-01"})
        with self.assertRaises(ValueError):
            resolve_pricing(pricing_model="synthetic-model-a")
        self.assertIsNone(resolve_pricing())

    def test_plain_config_origin_stale_and_unchecked_date(self):
        resolved = resolve_pricing(price_config={
            "price_per_million_tokens": 1, "currency": "USD",
            "source": "synthetic", "date": "2025-01-01"},
            as_of="2026-01-01")
        self.assertEqual(resolved["origin"], "user_config")
        self.assertIsNone(resolved["pack_name"])
        self.assertTrue(resolved["stale"])
        unchecked = resolve_pricing(price_config={
            "price_per_million_tokens": 1, "currency": "USD",
            "source": "synthetic", "date": "checked last spring"},
            as_of="2026-01-01")
        self.assertIsNone(unchecked["age_days"])
        self.assertTrue(any("staleness cannot be checked" in warning
                            for warning in unchecked["warnings"]))

    def test_inspect_pack_shows_age_and_stale(self):
        summary = inspect_pricing_pack(PACK, as_of="2026-06-15")
        self.assertEqual(summary["name"], "synthetic-pack")
        self.assertTrue(summary["rates"][0]["stale"])
        self.assertFalse(summary["rates"][1]["stale"])
        self.assertIn("not fetched live", summary["label"])


class PricingProfileAndCliTests(unittest.TestCase):
    def test_profile_with_pack_costs_and_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = profile_transcript(write_transcript(tmp), {
                "pricing_pack": PACK,
                "pricing_model": "synthetic-model-a",
                "pricing_as_of": "2026-01-15",
            })
        pricing = report["pricing"]
        self.assertEqual(pricing["origin"], "pricing_pack")
        self.assertFalse(pricing["stale"])
        # Reported buckets: 1M uncached at 2, 0.5M cache read at 0.2,
        # 0.1M cache write at 2.5, 0.2M output at 10.
        self.assertEqual(pricing["reported_usage_total_cost"], 4.35)
        self.assertGreater(pricing["estimated_total_cost"], 0)
        self.assertIn("not a savings claim", pricing["label"])
        self.assertEqual(validate_output(report, "profile"), [])
        human = render_human(report)
        self.assertIn("Dated pricing pack: synthetic-pack", human)
        self.assertIn("model synthetic-model-a", human)

    def test_profile_stale_pack_warns_in_human_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = profile_transcript(write_transcript(tmp), {
                "pricing_pack": PACK,
                "pricing_model": "synthetic-model-a",
                "pricing_as_of": "2027-01-01",
            })
        self.assertTrue(report["pricing"]["stale"])
        human = render_human(report)
        self.assertIn("Pricing warning: Stale pricing", human)
        self.assertIn("not a bill", human)

    def test_cli_profile_pack_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp)
            pack_path = write_json(tmp, "pack.json", PACK)
            override_path = write_json(tmp, "override.json", {
                "output_price_per_million_tokens": 20,
                "source": "synthetic checked price page",
                "date": "2026-06-01",
            })
            out = io.StringIO()
            with redirect_stdout(out):
                code = main([
                    "profile", str(transcript), "json",
                    "pricing-pack=" + str(pack_path),
                    "pricing-model=synthetic-model-a",
                    "price-override=" + str(override_path),
                    "pricing-as-of=2026-06-15",
                ])
            self.assertEqual(code, 0)
            pricing = json.loads(out.getvalue())["pricing"]
            self.assertEqual(pricing["origin"],
                             "pricing_pack_with_override")
            self.assertEqual(pricing["output_price_per_million_tokens"],
                             20.0)

    def test_cli_pricing_pack_inspect_and_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            pack_path = write_json(tmp, "pack.json", PACK)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["pricing-pack", str(pack_path),
                             "as-of=2026-06-15"])
            self.assertEqual(code, 0)
            self.assertIn("synthetic-model-a", out.getvalue())
            self.assertIn("Stale pricing", out.getvalue())
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["pricing-pack", str(pack_path),
                             "format=json", "as-of=2026-06-15"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())["name"],
                             "synthetic-pack")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["schema", "pricing-pack"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue()),
                             PRICING_PACK_SCHEMA)

    def test_cli_rejects_pack_without_source_or_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp)
            for field in ("source", "date"):
                pack = copy.deepcopy(PACK)
                del pack["rates"][0][field]
                pack_path = write_json(tmp, "bad-" + field + ".json", pack)
                err = io.StringIO()
                with redirect_stderr(err):
                    code = main([
                        "profile", str(transcript), "json",
                        "pricing-pack=" + str(pack_path),
                        "pricing-model=synthetic-model-a",
                    ])
                self.assertEqual(code, 2)
                self.assertIn(field, err.getvalue())

    def test_sessions_refuse_pricing_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = write_transcript(tmp)
            second = Path(tmp) / "second.jsonl"
            second.write_text(
                json.dumps({"role": "user", "content": "Hello"}) + "\n",
                encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pricing_pack"):
                profile_sessions([first, second],
                                 {"pricing_pack": PACK})

    def test_example_pack_is_placeholder_and_schema_files_match(self):
        example = json.loads(
            (ROOT / "examples" / "pricing-pack.example.json")
            .read_text(encoding="utf-8"))
        clean = validate_pricing_pack(example)
        self.assertIn("placeholder", clean["description"].lower())
        resolved = resolve_pricing(
            pricing_pack=example, pricing_model="synthetic-model-a",
            as_of="2026-12-26")
        self.assertTrue(any("zero" in warning
                            for warning in resolved["warnings"]))
        on_disk_profile = json.loads(
            (ROOT / "schemas" / "profile-0.9.schema.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(on_disk_profile, PROFILE_SCHEMA)
        on_disk_pack = json.loads(
            (ROOT / "schemas" / "pricing-pack-0.9.schema.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(on_disk_pack, PRICING_PACK_SCHEMA)


if __name__ == "__main__":
    unittest.main()
