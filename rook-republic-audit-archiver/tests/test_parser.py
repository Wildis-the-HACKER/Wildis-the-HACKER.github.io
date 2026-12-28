"""Optional fixture test: python tests/test_parser.py /path/to/saved-page.html"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from parser import parse_page

fixture = Path(sys.argv[1])
parsed = parse_page(fixture.read_text(encoding="utf-8"), "https://www.chess.com/club/example/log?page=2")
assert parsed["page"] == 2
assert parsed["total_pages"] >= 2
assert parsed["events"], "Expected at least one parsed audit event."
first = parsed["events"][0]
for key in ("date", "time", "actor", "actor_url", "action"):
    assert first.get(key), f"Missing field: {key}"
print(f"PASS: page {parsed['page']}/{parsed['total_pages']}, {len(parsed['events'])} events")
print("First parsed event:", first)
