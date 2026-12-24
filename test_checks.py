"""python test_checks.py — the two places where a silent bug would hurt: the evidence check and the URL guard."""
import web

page = web.to_text("<html><body><p>Apps are reviewed within <b>10&nbsp;business days</b>.</p><script>secret text here please</script></body></html>")
assert web.quote_on_page("Apps are reviewed within 10 business days", page)
assert not web.quote_on_page("Apps are reviewed within 5 business days", page)
assert not web.quote_on_page("secret text here please", page), "script content is not page text"
assert not web.quote_on_page("10", page), "too short to be evidence"
assert not web.quote_on_page("pps are reviewed within 10 business day", page), "whole words only"
assert "reviewed within" in web.around("10 business days", page)
for bad in ("http://127.0.0.1/", "http://169.254.169.254/latest", "file:///etc/passwd", "http://localhost:8000/", "https://example.com:8443/"):
    try:
        web.assert_public(bad)
    except ValueError:
        continue
    raise AssertionError(f"allowed {bad}")
print("ok")
