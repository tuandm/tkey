"""Offline reference checks against MIT-licensed Vietnamese input methods."""

import json
from pathlib import Path
import unittest

from tkey.engine import Engine


FIXTURES = Path(__file__).resolve().parent / "fixtures"
BEHAVIORS = {"transform", "keep_as_typed", "cancel_keep_composed"}


def render_vector(row, restore=False):
    words = []
    for word in row["keys"].split(" "):
        engine = Engine(method=row["method"], new_style=row["new_style"], restore=restore)
        output = ""
        for char in word:
            # ASCII-only, as in Session.on_key: anything else ends the word and passes through.
            if char.isascii() and (char.isalpha()
                                   or char.isdigit() and row["method"] == "vni"):
                engine.feed(char)
            else:
                output += engine.render() + char
                engine.reset()
        words.append(output + engine.render())
    return " ".join(words)


def discrepancies(*, rows, allowlist, restore=False):
    errors = []
    seen = set()
    for row in rows:
        key = row["source"] + "|" + row["keys"]
        seen.add(key)
        got = render_vector(row=row, restore=restore)
        detail = (f"{row['source']}: keys={row['keys']!r}, "
                  f"expected={row['expected']!r}, got={got!r}")
        if got != row["expected"] and key not in allowlist:
            errors.append("unallowlisted mismatch: " + detail)
        elif got == row["expected"] and key in allowlist:
            errors.append("stale allowlist: " + detail)
    for key, reason in allowlist.items():
        if key not in seen:
            errors.append("unknown allowlist entry: " + key)
        if not isinstance(reason, str) or not reason.strip() or "\n" in reason:
            errors.append("invalid allowlist reason: " + key)
    return errors


ROWS = [row for row in (
    json.loads(line) for line in
    (FIXTURES / "vietnamese_reference.jsonl").read_text(encoding="utf-8").splitlines()
) if row["behavior"] in BEHAVIORS]
ALLOWLIST = json.loads(
    (FIXTURES / "reference_allowlist.json").read_text(encoding="utf-8"))
RESTORE_DIFFERENCES = {
    "VietTelex|tieengsm": "Typo after a complete word restores the raw keys.",
    "bamboo-core|kimso": "Tone before the final vowel restores the raw keys.",
}


class ReferenceVectorsTest(unittest.TestCase):
    maxDiff = None

    def test_all_non_allowlisted_rows_pass(self):
        self.assertEqual(first=discrepancies(rows=ROWS, allowlist=ALLOWLIST), second=[])

    def test_restore_preserves_imported_vietnamese_reference_discrepancies(self):
        regressions = []
        for row in ROWS:
            key = row["source"] + "|" + row["keys"]
            before = render_vector(row=row)
            after = render_vector(row=row, restore=True)
            if before == row["expected"] and after != row["expected"]:
                if key not in RESTORE_DIFFERENCES:
                    regressions.append(key)
        self.assertEqual(first=regressions, second=[])
        for key, reason in RESTORE_DIFFERENCES.items():
            self.assertTrue(reason.strip() and "\n" not in reason, msg=key)

    def test_unallowlisted_failure_is_reported(self):
        row = dict(source="test", keys="aw", method="telex", new_style=False,
                   expected="wrong", behavior="transform")
        errors = discrepancies(rows=[row], allowlist={})
        self.assertEqual(first=len(errors), second=1)
        self.assertIn(member="unallowlisted mismatch", container=errors[0])

    def test_stale_allowlist_fails_when_row_starts_passing(self):
        row = dict(source="test", keys="aw", method="telex", new_style=False,
                   expected="ă", behavior="transform")
        errors = discrepancies(rows=[row], allowlist={"test|aw": "old failure"})
        self.assertEqual(first=len(errors), second=1)
        self.assertIn(member="stale allowlist", container=errors[0])

    def test_owner_sentence_passes_without_allowlist(self):
        rows = [row for row in ROWS if row["source"] == "owner-report-2026-12-23"]
        self.assertEqual(first=len(rows), second=1)
        self.assertEqual(first=discrepancies(rows=rows, allowlist={}), second=[])

    def test_punctuation_separated_word_converts_after_boundary(self):
        row = dict(source="test", keys="anh/chij", method="telex", new_style=False,
                   expected="anh/chị", behavior="transform")
        self.assertEqual(first=discrepancies(rows=[row], allowlist={}), second=[])

    def test_telex_digit_resets_word(self):
        row = dict(source="test", keys="5trawm", method="telex", new_style=False,
                   expected="5trăm", behavior="transform")
        self.assertEqual(first=discrepancies(rows=[row], allowlist={}), second=[])

    def test_vni_digit_still_acts_as_tone_mark(self):
        row = dict(source="test", keys="a1", method="vni", new_style=False,
                   expected="á", behavior="transform")
        self.assertEqual(first=discrepancies(rows=[row], allowlist={}), second=[])

    def test_imported_row_counts(self):
        self.assertGreaterEqual(a=sum(row["source"] == "VietTelex" for row in ROWS), b=800)
        self.assertGreaterEqual(a=sum(row["source"] == "bamboo-core" for row in ROWS), b=40)


if __name__ == "__main__":
    import sys
    if "--summary" in sys.argv:
        from collections import Counter
        print("Imported:", dict(Counter(row["source"] for row in ROWS)))
        directions = Counter()
        for row in ROWS:
            before = render_vector(row=row)
            after = render_vector(row=row, restore=True)
            if before != after:
                direction = ("passing_to_failing" if before == row["expected"] else
                             "failing_to_passing" if after == row["expected"] else
                             "failing_to_different_failure")
                directions[direction] += 1
                if direction == "passing_to_failing":
                    print("Restore difference:", row["source"] + "|" + row["keys"])
        print("Restore directions:", dict(directions))
        print("Allowlist:", dict(Counter(key.split("|")[0] for key in ALLOWLIST)))
        reasons = Counter(reason.split(": tkey renders ")[0] for reason in ALLOWLIST.values())
        print("Top 10 reasons:", reasons.most_common(10))
    else:
        unittest.main()
