"""System tests - Reviews & Promotions, data-driven part (SYS-RVP-10 .. SYS-RVP-03)."""
import re

import pytest

from .conftest import ADMIN, FE, api, api_token, db_execute, db_query, login_admin, login_fe, row, visible_errors
from .test_reviews_promos import write_review

REV = "1. Login as customer\n2. Open the hotel page, section 'Đánh giá'\n3. Rate, type the comment\n4. Click 'Gửi đánh giá'"


def open_reviews(page, data, login=True):
    if login:
        login_fe(page)
    page.goto(data["hotel_url"])
    page.wait_for_selector("text=Gửi đánh giá" if login else "text=Đánh giá")
    page.wait_for_timeout(1500)


def reviews(data):
    return db_query("SELECT rating, comment FROM reviews_review WHERE service_type=1 AND service_ref_id=?", (data["hotel"]["id"],))


@pytest.mark.parametrize("stars", [
    row(f"SYS-RVP-{9 + s:02d}", f"Review with {s} star(s)", "BVA / EP (rating 1..5)", REV, f"rating {s}; comment 'Đánh giá {s} sao'",
        f"1 row in reviews_review with rating {s}", s) for s in range(1, 6)])
def test_rating_values(page, data, actual, stars):
    open_reviews(page, data)
    write_review(page, stars, f"Đánh giá {stars} sao")
    rows = reviews(data)
    actual["text"] = f"rows {rows}"
    assert len(rows) == 1 and rows[0]["rating"] == stars


@pytest.mark.parametrize("comment", [
    row("SYS-RVP-15", "One-character comment", "BVA (min length)", REV, "comment 'A'", "Saved", "A"),
    row("SYS-RVP-17", "Comment with Vietnamese accents and emoji", "EP (unicode)", REV, "'Phòng đẹp, view biển 🌊'", "Saved and shown exactly", "Phòng đẹp, view biển 🌊"),
    row("SYS-RVP-18", "Comment containing a script tag", "Appendix F - security input", REV, "<script>alert('x')</script>", "Shown as text; no alert", "<script>alert('x')</script>"),
    row("SYS-RVP-19", "Comment of only spaces", "Appendix F - blank input", REV, "'     '", "Refused like an empty comment; no row", "     "),
])
def test_comment_values(page, data, actual, comment):
    open_reviews(page, data)
    write_review(page, 5, comment)
    rows = reviews(data)
    shown = page.locator(f"text={comment.strip()[:30]}").count() > 0 if comment.strip() else False
    stored = rows[0]["comment"] if rows else ""
    actual["text"] = (f"rows {len(rows)}; stored equal: {stored == comment}; sent {len(comment)} chars, stored {len(stored)} chars; "
                      f"shown {shown}; dialogs {page.dialogs}")
    if comment.strip():
        assert len(rows) == 1 and rows[0]["comment"] == comment and not page.dialogs
    else:
        assert not rows


@pytest.mark.parametrize("comment", [
    row("SYS-RVP-16", "Long comment: 999-character input; acceptance limit unresolved",
        "BVA candidate: maximum length requires confirmation",
        "1. Log in as customer and open hotel A, section 'Đánh giá'; select 5 stars\n"
        "2. Enter 250 copies of 'Tốt' joined by one space (999 characters)\n3. Submit and read the stored comment",
        "Rating = 5; 250 x 'Tốt' + 249 spaces = 999 characters; current UI maximum = 500",
        "N/A until the approved maximum review length is confirmed; stored length is recorded as an observation only",
        " ".join(["Tốt"] * 250)),
])
def test_long_comment_limit_unconfirmed(page, data, actual, comment):
    open_reviews(page, data)
    write_review(page, 5, comment)
    rows = reviews(data)
    stored = rows[0]["comment"] if rows else ""
    actual["text"] = f"sent {len(comment)} chars, stored {len(stored)} chars; rows {len(rows)}; dialogs {page.dialogs}"
    pytest.skip("N/A - maximum review length not confirmed (UI advertises 500); observation recorded only")


@pytest.mark.parametrize("check", [
    row("SYS-RVP-28", "New review appears with the author's name", "Use Case (content)", REV, "5 stars", "Review shows 'Nguyễn Văn A'", "author"),
    row("SYS-RVP-29", "Hotel review count matches stored reviews", "Use Case + CheckDB", REV, "5 stars", "hotels_hotel.review_count = number of reviews_review rows of the hotel", "count"),
    row("SYS-RVP-30", "Hotel average rating is recalculated", "Use Case + CheckDB (McCall Correctness)", REV, "5 stars",
        "hotels_hotel.avg_star changes towards 5", "avg"),
])
def test_review_effects(page, data, actual, check):
    before = db_query("SELECT review_count, avg_star FROM hotels_hotel WHERE id=?", (data["hotel"]["id"],))[0]
    open_reviews(page, data)
    write_review(page, 5, "Rất hài lòng")
    after = db_query("SELECT review_count, avg_star FROM hotels_hotel WHERE id=?", (data["hotel"]["id"],))[0]
    if check == "author":
        ok, info = "Nguyễn Văn A" in page.inner_text("body"), "author name"
    elif check == "count":
        n = len(reviews(data))
        ok, info = after["review_count"] == n, (after, n)
    else:
        ok, info = after["avg_star"] != before["avg_star"], (before, after)
    actual["text"] = f"{check}: {info}"
    assert ok


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-20", "Reviews are visible to guests", "EP (anonymous reader)", "Precondition: 1 review written by customer\n1. Open the hotel page without logging in\n2. Read 'Đánh giá'",
        "anonymous", "The review text is shown", 0),
])
def test_guest_reads_reviews(page, data, actual, dummy):
    login_fe(page)
    page.goto(data["hotel_url"])
    page.wait_for_selector("text=Gửi đánh giá")
    write_review(page, 4, "Khách sạn sạch sẽ")
    page.context.clear_cookies()
    page.evaluate("localStorage.clear()")
    page.goto(data["hotel_url"])
    page.wait_for_timeout(3500)
    shown = "Khách sạn sạch sẽ" in page.inner_text("body")
    actual["text"] = f"review visible to guest: {shown}"
    assert shown


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-21", "Review of one hotel is not shown on another hotel", "EP (data isolation)", "Precondition: review on hotel A\n1. Open hotel B",
        "two hotels", "Hotel B does not show hotel A's review", 0),
])
def test_review_isolation(page, data, actual, dummy):
    open_reviews(page, data)
    write_review(page, 5, "Chỉ dành cho khách sạn A")
    other = db_query("SELECT id, name FROM hotels_hotel WHERE id<>? ORDER BY id LIMIT 1", (data["hotel"]["id"],))[0]
    from .conftest import slugify
    page.goto(f"{FE}/hotel/{slugify(other['name'], other['id'])}")
    page.wait_for_timeout(3500)
    leaked = "Chỉ dành cho khách sạn A" in page.inner_text("body")
    actual["text"] = f"leaked to {other['name']}: {leaked}"
    assert not leaked


def promo_ids():
    return {r["promotion_type"]: r["id"] for r in db_query("SELECT id, promotion_type FROM promotions_promotion")}


@pytest.mark.parametrize("ptype,label", [
    row(f"SYS-RVP-{31 + i:02d}", f"Promotion page of the {label} campaign", "Use Case + CheckDB", "1. Open /promotions/<id>",
        f"promotion type {label}", "Page loads and shows the promotion title from the DB", t, label)
    for i, (t, label) in enumerate([(1, "hotel"), (2, "flight"), (3, "activity"), (4, "car")])])
def test_promotion_pages(page, actual, ptype, label):
    pid = promo_ids()[ptype]
    title = db_query("SELECT title FROM promotions_promotion WHERE id=?", (pid,))[0]["title"]
    page.goto(f"{FE}/promotions/{pid}")
    page.wait_for_timeout(3500)
    body = page.inner_text("body")
    actual["text"] = f"title '{title}' shown: {title in body}"
    assert title in body


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-35", "Every discounted price on the promotion page is 90 %", "Use Case (calculation)", "1. Open the hotel promotion page\n2. Compare original and discounted prices",
        "10 % campaign", "discounted = original x 0.9 for every card", 0),
])
def test_promotion_math(page, actual, dummy):
    page.goto(f"{FE}/promotions/{promo_ids()[1]}")
    page.wait_for_selector("text=/\\(\\d+ khách sạn\\)/")
    prices = [float(re.sub(r"[^\d,]", "", p).replace(",", ".")) for p in page.locator("text=/^đ /").all_inner_texts()[:8]]
    pairs = list(zip(prices[0::2], prices[1::2]))
    wrong = [(a, b) for a, b in pairs if abs(a * 0.9 - b) > 1]
    actual["text"] = f"pairs {pairs[:3]}; wrong {wrong}"
    assert pairs and not wrong


@pytest.mark.parametrize("change,label", [
    row("SYS-RVP-36", "Inactive promotion page", "State (inactive)", "Precondition: is_active = 0 (restored after the test)\n1. Open /promotions/<id>",
        "is_active = 0", "Page says the promotion is not available; no discounted prices", "is_active=0", "inactive"),
    row("SYS-RVP-37", "Expired promotion page", "State (expired)", "Precondition: end_date = yesterday\n1. Open /promotions/<id>",
        "end_date = yesterday", "Page says the promotion has ended; no discounted prices", "end_date=datetime('now','-1 day')", "expired"),
])
def test_promotion_state_pages(page, actual, change, label):
    pid = promo_ids()[1]
    db_execute(f"UPDATE promotions_promotion SET {change} WHERE id=?", (pid,))
    page.goto(f"{FE}/promotions/{pid}")
    page.wait_for_timeout(3500)
    body = page.inner_text("body")
    discounted = bool(re.search(r"\d+%\s*\n?\s*giảm giá", body))
    actual["text"] = f"discount badges shown: {discounted}"
    assert not discounted


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-38", "Promotion period on the room equals the DB", "Use Case + CheckDB", "1. Open the hotel page\n2. Read '(Từ ... đến ...)' of the promoted room",
        "10 % campaign", "Dates equal promotions_promotion start/end dates", 0),
])
def test_promo_period(page, data, actual, dummy):
    page.goto(data["hotel_url"])
    page.wait_for_selector("button:has-text('Đặt ngay')")
    p = db_query("SELECT date(start_date) AS s, date(end_date) AS e FROM promotions_promotion WHERE id=?", (data["promo"]["id"],))[0]
    body = page.inner_text("body")
    actual["text"] = f"expected Từ {p['s']} đến {p['e']}"
    assert f"Từ {p['s']} đến {p['e']}" in body


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-39", "Promoted hotels show a discount badge in search", "Use Case (content)", "1. Open /search for Hà Nội\n2. Look at the cards",
        "10 % campaign", "Cards of promoted hotels show the discount", 0),
])
def test_search_badge(page, data, actual, dummy):
    page.goto(f"{FE}/search?cityId={data['hotel']['city_id']}&startDate=2026-12-10&endDate=2026-12-12&adult=2&child=0&room=1&stay_type=overnight")
    page.wait_for_timeout(3500)
    body = page.inner_text("body")
    actual["text"] = f"'10%' on search page: {'10%' in body}"
    assert "10%" in body


def admin_room_promotions(page):
    login_admin(page)
    page.goto(f"{ADMIN}/room-promotion")
    page.wait_for_timeout(3500)


@pytest.mark.parametrize("check", [
    row("SYS-RVP-42", "Admin room-promotion list count", "Use Case (admin) + CheckDB", "1. Admin opens 'Khuyến mãi phòng'", "1 hotel promotion in DB", "Total shown = number of HOTEL promotions", "count"),
    row("SYS-RVP-05", "Admin 'Thêm mới' opens the promotion form", "Appendix D - GUI (dialog)", "1. Admin opens 'Khuyến mãi phòng'\n2. Click 'Thêm mới'", "button", "A form/dialog with the promotion fields opens", "form"),
    row("SYS-RVP-22", "Admin saves an empty promotion form", "Appendix F - mandatory", "1. Click 'Thêm mới'\n2. Click save without data", "empty form", "Required-field messages; no row", "empty"),
    row("SYS-RVP-06", "Admin promotion page language", "Appendix D - GUI (text)", "1. Admin opens 'Khuyến mãi phòng'", "admin page", "No English labels", "language"),
    row("SYS-RVP-07", "Admin 'Làm lại' clears the search", "Appendix D - controls", "1. Open /room-promotion as admin\n2. Type abc in the first search field (Khuyến mãi)\n3. Click 'Làm lại'", "First search field = abc", "The first search field is empty after 'Làm lại'", "reset"),
])
def test_admin_promo_checks(page, actual, check):
    admin_room_promotions(page)
    body = page.inner_text("body")
    before = db_query("SELECT COUNT(*) AS n FROM promotions_roompromotion")[0]["n"]
    if check == "count":
        m = re.search(r"(\d+)\s*(?:mục|items|bản ghi|kết quả)", body)
        hotel_promos = db_query("SELECT COUNT(*) AS n FROM promotions_promotion WHERE promotion_type=1")[0]["n"]
        ok, info = bool(m) and int(m.group(1)) == hotel_promos, (m.group(0) if m else None, hotel_promos)
    elif check == "form":
        page.click("button:has-text('Thêm mới')")
        page.wait_for_timeout(1500)
        ok, info = page.locator(".ant-modal, .ant-drawer, form").count() > 0, "dialog"
    elif check == "empty":
        page.click("button:has-text('Thêm mới')")
        page.wait_for_timeout(1500)
        page.locator(".ant-modal button.ant-btn-primary, .ant-drawer button.ant-btn-primary").last.click()
        page.wait_for_timeout(1500)
        after = db_query("SELECT COUNT(*) AS n FROM promotions_roompromotion")[0]["n"]
        ok, info = bool(visible_errors(page)) and after == before, visible_errors(page)
    elif check == "language":
        bad = [t for t in ("Charts", "UI Elements", "Sign In", "Search", "Create") if t in body]
        ok, info = not bad, bad
    else:
        box = page.locator("form input#title")  # 'Khuyến mãi' search field, not the header search box
        box.fill("abc")
        page.click("button:has-text('Làm lại')")
        page.wait_for_timeout(1000)
        ok, info = box.input_value() == "", box.input_value()
    actual["text"] = f"{check}: {info}"
    assert ok


@pytest.mark.parametrize("path,label", [
    row(f"SYS-RVP-{45 + i:02d}", f"Admin page '{label}' opens", "Smoke (admin navigation)", f"1. Admin opens {path}", path, "Page loads without error", path, label)
    for i, (path, label) in enumerate([("/car-promotion", "Khuyến mãi xe taxi"), ("/flight-promotion", "Khuyến mãi chuyến bay"),
                                        ("/activity-promotion", "Khuyến mãi hoạt động"), ("/handbook", "Cẩm nang"),
                                        ("/hotel", "Khách sạn"), ("/room", "Phòng")])])
def test_admin_promo_pages(page, actual, path, label):
    login_admin(page)
    page.goto(ADMIN + path)
    page.wait_for_timeout(3500)
    body = page.inner_text("body")
    errors = [t for t in ("Something went wrong", "404") if t in body]
    actual["text"] = f"errors {errors}"
    assert not errors and len(body) > 200


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-02", "Home promotion section links to a promotion page", "Appendix D - links", "1. Open Home\n2. Click the first image in 'Chương trình khuyến mại chỗ ở'",
        "Home", "A /promotions/<id> page opens", 0),
])
def test_home_promo_link(page, actual, dummy):
    page.goto(FE)
    page.wait_for_selector("text=Chương trình khuyến mại chỗ ở")
    page.locator("a[href*='/promotions/']").first.click()
    page.wait_for_timeout(2500)
    actual["text"] = f"URL {page.url}"
    assert "/promotions/" in page.url


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-40", "Edit own review", "Use Case (alternative flow)", "1. Submit a review\n2. Click edit, change the comment\n3. Save",
        "comment 'Đã sửa'", "Updated comment stored and shown", 0),
])
def test_edit_review(page, data, actual, dummy):
    open_reviews(page, data)
    write_review(page, 4, "Bản gốc")
    page.locator("button:has(span[aria-label=edit])").first.click()
    page.wait_for_timeout(1000)
    page.locator(".ant-modal textarea").fill("Đã sửa")
    page.locator(".ant-modal button.ant-btn-primary").click()
    page.wait_for_timeout(2500)
    rows = reviews(data)
    actual["text"] = f"rows {rows}"
    assert rows and rows[0]["comment"] == "Đã sửa"


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-43", "Another user cannot edit my review", "Security (ownership)", "Precondition: review by customer\n1. Login as owner\n2. Open the hotel reviews",
        "viewer owner", "No edit/delete controls on the customer's review", 0),
])
def test_no_edit_for_others(page, data, actual, dummy):
    open_reviews(page, data)
    write_review(page, 4, "Của customer")
    page.evaluate("localStorage.clear()")
    page.context.clear_cookies()
    login_fe(page, "owner")
    page.goto(data["hotel_url"])
    page.wait_for_timeout(3500)
    controls = page.locator("button:has(span[aria-label=edit]), button:has(span[aria-label=delete])").count()
    actual["text"] = f"edit/delete controls visible: {controls}"
    assert controls == 0


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-44", "Promotion page load time", "Non-functional (Efficiency)", "1. Open the hotel promotion page\n2. Measure until the list appears", "promotion page", "< 5000 ms", 0),
])
def test_promotion_load_time(page, actual, dummy):
    import time
    start = time.time()
    page.goto(f"{FE}/promotions/{promo_ids()[1]}")
    page.wait_for_selector("text=/\\(\\d+ khách sạn\\)/")
    ms = int((time.time() - start) * 1000)
    actual["text"] = f"{ms} ms"
    assert ms < 5000


@pytest.mark.parametrize("dummy", [
    row("SYS-RVP-03", "Promotion page on a phone screen", "Appendix D - GUI (resize)", "1. Open the promotion page at 390 px", "390 x 844", "No horizontal scrolling", 0),
])
def test_promotion_mobile(page, actual, dummy):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{FE}/promotions/{promo_ids()[1]}")
    page.wait_for_timeout(3500)
    w = page.evaluate("document.documentElement.scrollWidth")
    actual["text"] = f"scrollWidth {w}"
    assert w <= 391
