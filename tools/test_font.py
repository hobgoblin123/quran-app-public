import hashlib
import json

import font


def test_the_font_in_the_app_is_the_repaired_pinned_source():
    assert font.build() == font.OUT.read_bytes()


def test_the_page_breaks_were_measured_with_that_file():
    layout = json.loads(font.OUT.with_name("layout.json").read_text(encoding="utf-8"))
    assert layout["font_sha256"] == hashlib.sha256(font.OUT.read_bytes()).hexdigest()
