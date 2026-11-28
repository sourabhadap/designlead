from designlead import kit
from designlead.capture.server import render_enquiry_page
from designlead.ingest import ingest


def test_whatsapp_page_has_no_placeholders_and_is_escaped(cfg):
    cfg["business"]["name"] = 'Asha <b>"Studio"</b>'
    page = render_enquiry_page(cfg, mode="whatsapp")
    assert "{{" not in page and 'const MODE = window.DESIGNLEAD_MODE || "whatsapp"' in page
    assert "<b>" not in page and "&lt;b&gt;" in page
    assert '"919800000000"' in page
    assert 'id="privacy"' in page and "on WhatsApp at +919800000000" in page and "never sell or share" in page


def test_kit_builds_files_with_tracked_links(tmp_path, db, cfg):
    ingest(db, cfg, {"name": "Runwal: Runwal Garden City", "locality": "Dombivli East", "project_scope": "builder",
                     "timeline": -5, "notes": "project: Runwal Garden City"}, source="ai", origin="outbound")
    res = kit.build(cfg, db, tmp_path / "kit", "https://studio.example")
    assert res["projects"] == 1
    flyers = (tmp_path / "kit" / "flyers.html").read_text()
    assert "New home in Runwal Garden City?" in flyers and "src=flyer-runwal-garden-city" in flyers
    links = (tmp_path / "kit" / "links.md").read_text()
    assert "https://studio.example/?src=group-runwal-garden-city" in links and "?src=google" in links
    site = tmp_path / "kit" / "site"
    landing, contact = (site / "index.html").read_text(), (site / "contact.html").read_text()
    assert "{{" not in landing and "{{" not in contact
    assert 'href="contact.html"' in landing and 'a.href = a.getAttribute("href") + query' in landing
    assert 'href="index.html"' in contact and "Send on WhatsApp" in contact
    assert res["photos"] == 0 and 'id="work"' not in landing
    assert "name" in res["missing"]  # still the placeholder studio name


def test_parse_whatsapp_and_add_as_consented_inbound(db, cfg):
    text = ("Hi, I'd like a free interior consultation.\nName: Meera Shah\nPhone: 98765 43210\n"
            "Area: Dombivli East, Thane\nProperty: Flat / apartment, 2 BHK\nScope: Full interior\n"
            "Budget: 5 - 10 lakh\nStart: 1 - 3 months\nRef: flyer-runwal-garden-city")
    p = kit.parse_whatsapp(text)
    assert p["name"] == "Meera Shah" and p["locality"] == "Dombivli East" and p["city"] == "Thane"
    assert p["property_type"] == "apartment" and p["bhk"] == "2 BHK" and p["project_scope"] == "full"
    assert p["source"] == "flyer-runwal-garden-city"
    src = p.pop("source")
    lead = db.get_lead(ingest(db, cfg, p, source=src, origin="inbound", consent=True)["id"])
    assert lead["consent"] == 1 and lead["budget_lakh"] == 7.5 and lead["bhk"] == 2 and lead["tier"] == "hot"


def test_landing_escapes_values_and_rejects_non_web_links(cfg):
    from designlead.capture.server import render_landing_page
    cfg["business"]["name"] = "Asha {{GALLERY}} <i>"
    cfg["business"]["portfolio_url"] = "javascript:alert(1)"
    page = render_landing_page(cfg)
    assert "<i>" not in page and "Asha {{GALLERY}} &lt;i&gt;" in page
    assert "javascript:" not in page and 'class="text work" href=""' in page


def test_kit_gallery_uses_own_photos(tmp_path, db, cfg, monkeypatch):
    photos = tmp_path / "photos"
    photos.mkdir()
    (photos / "b.JPG").write_bytes(b"x")
    (photos / "a.png").write_bytes(b"x")
    (photos / "notes.txt").write_text("skip")
    cfg.setdefault("kit", {})["photos_dir"] = str(photos)
    res = kit.build(cfg, db, tmp_path / "kit", "https://studio.example")
    assert res["photos"] == 2
    assert sorted(p.name for p in (tmp_path / "kit" / "site" / "img").iterdir()) == ["work-01.png", "work-02.jpg"]
    assert 'src="img/work-01.png"' in (tmp_path / "kit" / "site" / "index.html").read_text()


def test_reviews_and_videos_only_from_real_entries(tmp_path, db, cfg):
    cfg.setdefault("kit", {}).update({
        "photos_dir": str(tmp_path / "none"), "videos_dir": str(tmp_path / "none"),
        "youtube": ["https://youtu.be/dQw4w9WgXcQ", {"url": "https://www.youtube.com/watch?v=abcdefghijk&t=3", "title": "3 BHK <Palava>"},
                    "https://evil.example/x"],
        "review": [{"name": "Meera <S>", "area": "Palava", "project": "2 BHK", "rating": 5, "source": "Google",
                    "text": "Loved the kitchen <script>"}, {"name": "", "text": "skipped"}],
        "reviews_url": "javascript:alert(1)"})
    res = kit.build(cfg, db, tmp_path / "kit", "https://studio.example")
    page = (tmp_path / "kit" / "site" / "index.html").read_text()
    assert res["reviews"] == 1 and res["videos"] == 2
    assert "Meera &lt;S&gt;" in page and "&lt;script&gt;" in page and "<script>\n  // Every" in page
    assert "youtube-nocookie.com/embed/dQw4w9WgXcQ" in page and "embed/abcdefghijk" in page and "evil.example" not in page
    assert "3 BHK &lt;Palava&gt;" in page and "javascript:" not in page and 'class="ph-box"' not in page


def test_placeholders_are_preview_only(tmp_path, db, cfg):
    cfg.setdefault("kit", {}).update({"photos_dir": str(tmp_path / "none"), "videos_dir": str(tmp_path / "none")})
    plain = kit.build(cfg, db, tmp_path / "a", "https://studio.example")
    page = (tmp_path / "a" / "site" / "index.html").read_text()
    assert 'id="reviews"' not in page and 'id="videos"' not in page and "preview-banner\"" not in page
    kit.build(cfg, db, tmp_path / "b", "https://studio.example", placeholders=True)
    preview = (tmp_path / "b" / "site" / "index.html").read_text()
    assert 'id="reviews"' in preview and 'id="videos"' in preview and "Do not upload this build" in preview
    assert plain["reviews"] == 0


def test_theme_follows_system_and_toggle(cfg):
    from designlead.capture.server import render_enquiry_page, render_landing_page
    for page in (render_landing_page(cfg), render_enquiry_page(cfg, mode="whatsapp", home="index.html")):
        assert "prefers-color-scheme: dark" in page and ':root[data-theme="dark"]' in page
        assert 'class="theme"' in page and 'localStorage.getItem("theme")' in page


def test_netlify_command(monkeypatch):
    monkeypatch.setattr(kit.shutil, "which", lambda name: None)
    assert kit.netlify_command("kit/site") is None
    monkeypatch.setattr(kit.shutil, "which", lambda name: "/usr/bin/netlify")
    live = kit.netlify_command("kit/site", "designsbyshriya", message="new photos")
    assert live == ["/usr/bin/netlify", "deploy", "--dir", "kit/site", "--prod", "--site", "designsbyshriya", "--message", "new photos"]
    assert "--prod" not in kit.netlify_command("kit/site", draft=True)


def test_netlify_command_prefers_cmd_on_windows(monkeypatch):
    monkeypatch.setattr(kit.sys, "platform", "win32")
    found = {"netlify.cmd": r"C:\\npm\\netlify.cmd", "netlify": r"C:\\npm\\netlify"}
    monkeypatch.setattr(kit.shutil, "which", lambda name: found.get(name))
    assert kit.netlify_command("kit/site")[0].endswith("netlify.cmd")
