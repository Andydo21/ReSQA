"""System tests - Hotels, admin part (agoda-admin /hotel): SYS-HTL-51 .. SYS-HTL-75 (as in the Hotels sheet)."""
import re
import time
from pathlib import Path

from .conftest import ADMIN, api, api_token, case, db_query

ROWS = ".ant-table-tbody tr.ant-table-row"
MODAL = ".ant-modal:visible"
MEDIA = Path(__file__).resolve().parents[2] / "media" / "hotel_images" / "1-1.jpg"


def login_as(page, username="admin"):
    page.goto(f"{ADMIN}/login")
    page.fill("input[placeholder='Nhập tài khoản']", username)
    page.fill("input[placeholder='Nhập mật khẩu']", "123456")
    page.click("form button[type=submit], button:has-text('Sign in'), button:has-text('Đăng nhập') >> nth=-1")
    page.wait_for_timeout(2500)


def open_hotels(page, username="admin"):
    login_as(page, username)
    page.goto(f"{ADMIN}/hotel")
    page.wait_for_selector(ROWS, timeout=20000)
    page.wait_for_timeout(800)


def hotel_requests(page):
    """Collect the list requests GET /api/hotels/hotels/?... sent by the table."""
    urls = []
    page.on("request", lambda r: urls.append(r.url) if "/api/hotels/hotels/?" in r.url else None)
    return urls


def total_shown(page):
    m = re.search(r"trên (\d+) bản ghi", page.inner_text("body"))
    return int(m.group(1)) if m else None


def column_filter(page, title):
    """Open the filter dropdown of a table column and return the visible dropdown."""
    page.locator(f"th:has-text('{title}') .ant-table-filter-trigger").first.click()
    page.wait_for_timeout(600)
    return page.locator(".ant-table-filter-dropdown:visible").last


def pick(page, form_label, text):
    """Choose an option of a DebounceSelect inside the hotel modal."""
    page.locator(f"{MODAL} .ant-form-item:has(label:text-is('{form_label}')) .ant-select-selector").click()
    page.wait_for_timeout(1500)
    page.locator(".ant-select-dropdown:visible .ant-select-item-option", has_text=text).first.click()


def open_create(page):
    page.click("button:has-text('Thêm mới')")
    page.wait_for_selector(f"{MODAL} >> text=Thêm mới hotel")


def fill_hotel(page, name, lat="21.0285", lng="105.8542", star="4.5", location="12 Hàng Trống"):
    pick(page, "Thành phố", "Hà Nội")
    pick(page, "Chủ khách sạn", "@owner")
    page.fill(f"{MODAL} input#name", name)
    page.fill(f"{MODAL} input#lat", lat)
    page.fill(f"{MODAL} input#lng", lng)
    page.fill(f"{MODAL} input#avg_star", star)
    page.fill(f"{MODAL} input#location", location)


def submit(page):
    page.locator(f"{MODAL} .ant-modal-footer button.ant-btn-primary").click()
    page.wait_for_timeout(2500)


def toasts(page):
    return [t.inner_text().strip() for t in page.query_selector_all(".Toastify__toast") if t.is_visible()]


def api_hotel(name):
    """Precondition: a throw-away hotel created through the API (removed by the DB rollback)."""
    api("POST", "/hotels/hotels/create/", {"city": 21, "owner": 18, "name": name, "lat": 21.03, "lng": 105.85,
                                           "location": "1 Test"}, api_token("admin"))
    return db_query("SELECT id FROM hotels_hotel WHERE name=?", (name,))[0]["id"]


# ------------------------------------------------------------------ GUI
@case("SYS-HTL-51", "Admin hotel list page opens and displays all columns", "Appendix D - GUI (table & layout)",
      "1. Log in to http://localhost:5173 as admin / 123456\n2. Open 'Khách sạn' (/hotel)", "Admin route /hotel",
      "Table 'Danh sách hotel' renders columns ID, Thành phố, Khách sạn, Chủ khách sạn, Địa chỉ, Giá trị, Ngày tạo, Hành động with pagination")
def test_admin_hotel_columns(page, actual):
    open_hotels(page)
    heads = [h.strip() for h in page.locator(".ant-table-thead th").all_inner_texts() if h.strip()]
    need = ["ID", "Thành phố", "Khách sạn", "Chủ khách sạn", "Địa chỉ", "Giá trị", "Ngày tạo", "Hành động"]
    actual["text"] = f"headers {heads}; title shown {'Danh sách hotel' in page.inner_text('body')}; total {total_shown(page)}"
    assert all(any(n == h for h in heads) for n in need) and total_shown(page)


@case("SYS-HTL-52", "Admin hotel list 'Giá trị' column price label and VND format", "Appendix D - GUI (consistent formats)",
      "1. Open /hotel in agoda-admin\n2. Read the 'Giá trị' column of the first hotel row", "First hotel row (min_price in DB)",
      "Label accurately indicates minimum price ('Giá từ') with consistent VND dot-grouped format")
def test_admin_hotel_price_label(page, actual):
    open_hotels(page)
    cell = page.locator(ROWS).first.locator("td", has_text="Sao trung bình").inner_text()
    actual["text"] = f"'Giá trị' cell: {cell!r}"
    assert "Giá từ" in cell


@case("SYS-HTL-53", "Admin 'Thêm mới' opens the hotel creation modal", "Appendix D - GUI (dialog)",
      "1. Open /hotel as admin\n2. Click 'Thêm mới'", "Button 'Thêm mới'",
      "Modal 'Thêm mới hotel' opens with Thành phố, Chủ khách sạn, Tên, Vĩ độ (lat), Kinh độ (lng), Số sao trung bình, Địa điểm, Ảnh khách sạn")
def test_admin_hotel_create_modal(page, actual):
    open_hotels(page)
    open_create(page)
    labels = page.locator(f"{MODAL} .ant-form-item-label label").all_inner_texts()
    need = ["Thành phố", "Chủ khách sạn", "Tên", "Vĩ độ (lat)", "Kinh độ (lng)", "Số sao trung bình", "Địa điểm", "Ảnh khách sạn"]
    actual["text"] = f"labels {labels}"
    assert all(n in labels for n in need)


@case("SYS-HTL-54", "Admin hotel detail modal displays address without area unit", "Appendix D - GUI (text)",
      "1. Open /hotel as admin\n2. Click a hotel card ('Click để xem chi tiết')\n3. Read 'Địa điểm' in 'Chi tiết khách sạn'",
      "First hotel of the list", "Address is displayed cleanly without area units ('m²')")
def test_admin_hotel_detail_address(page, actual):
    open_hotels(page)
    page.locator("text=Click để xem chi tiết").first.click()
    page.wait_for_selector(f"{MODAL} >> text=Địa điểm:")
    line = page.locator(f"{MODAL} p", has_text="Địa điểm:").first.inner_text()
    actual["text"] = f"detail line: {line!r}"
    assert "m²" not in line


@case("SYS-HTL-55", "Admin portal sidebar and hotel upload UI language", "Appendix D - GUI (language / leftovers)",
      "1. Log in to agoda-admin and open /hotel\n2. Inspect sidebar menu and upload widget locale", "Admin /hotel",
      "Only Vietnamese Agoda menus and Vietnamese UI labels; no English template leftovers")
def test_admin_hotel_language(page, actual):
    open_hotels(page)
    menu = page.inner_text("aside") if page.query_selector("aside") else page.inner_text("body")
    leftovers = [t for t in ("Charts", "UI Elements", "Authentication", "Sign In", "Sign Up") if t in menu]
    open_create(page)
    upload = page.locator(f"{MODAL} .ant-form-item:has(label:text-is('Ảnh khách sạn'))").inner_text()
    english = [t for t in ("Upload", "Uploading", "Preview") if t in upload]
    actual["text"] = f"sidebar leftovers {leftovers}; upload widget English text {english} ({upload!r})"
    assert not leftovers and not english


# ------------------------------------------------------------------ create form validation
@case("SYS-HTL-56", "Admin submits an empty hotel creation form", "Appendix F - mandatory field",
      "1. Open 'Thêm mới hotel' modal\n2. Leave required fields empty and click 'Thêm mới'", "Empty creation form",
      "Required-field validation 'Trường này là bắt buộc' appears for Thành phố, Tên, Vĩ độ, Kinh độ, Địa điểm; form is not submitted")
def test_admin_hotel_empty_form(page, actual):
    open_hotels(page)
    before = db_query("SELECT COUNT(*) AS n FROM hotels_hotel")[0]["n"]
    open_create(page)
    submit(page)
    errors = page.locator(f"{MODAL} .ant-form-item-explain-error", has_text="Trường này là bắt buộc").count()
    after = db_query("SELECT COUNT(*) AS n FROM hotels_hotel")[0]["n"]
    actual["text"] = f"required messages {errors}; hotels before {before}, after {after}"
    assert errors >= 5 and after == before


@case("SYS-HTL-57", "Admin creates hotel with out-of-range star rating (avg_star = 10)", "BVA (avg_star > 5)",
      "1. Open 'Thêm mới hotel'\n2. Fill required fields and enter avg_star = 10\n3. Click 'Thêm mới'", "avg_star = 10 (invalid > 5)",
      "Validation rejects avg_star outside [0, 5] and prevents saving")
def test_admin_hotel_star_out_of_range(page, actual):
    open_hotels(page)
    open_create(page)
    fill_hotel(page, "SYS HTL57 Star10", star="10")
    submit(page)
    rows = db_query("SELECT avg_star FROM hotels_hotel WHERE name='SYS HTL57 Star10'")
    actual["text"] = f"saved rows {rows}; toasts {toasts(page)}"
    assert not rows


@case("SYS-HTL-58", "Admin creates hotel with out-of-range GPS coordinates (lat = 999, lng = -999)", "BVA (invalid coordinates)",
      "1. Open 'Thêm mới hotel'\n2. Fill required fields with lat = 999, lng = -999\n3. Click 'Thêm mới'", "lat = 999, lng = -999",
      "Validation rejects coordinates outside lat [-90, 90] and lng [-180, 180]")
def test_admin_hotel_bad_coordinates(page, actual):
    open_hotels(page)
    open_create(page)
    fill_hotel(page, "SYS HTL58 BadGPS", lat="999", lng="-999")
    submit(page)
    rows = db_query("SELECT lat, lng FROM hotels_hotel WHERE name='SYS HTL58 BadGPS'")
    actual["text"] = f"saved rows {rows}; toasts {toasts(page)}"
    assert not rows


# ------------------------------------------------------------------ search / filter / sort
@case("SYS-HTL-59", "Admin 'Làm lại' button clears hotel search inputs", "Appendix D - controls",
      "1. Open /hotel\n2. Enter 'Test' in search input 'Tên' and click 'Tìm kiếm'\n3. Click 'Làm lại'", "Search Tên = 'Test'",
      "Search fields are cleared and the full hotel list reloads")
def test_admin_hotel_reset_search(page, actual):
    open_hotels(page)
    box = page.locator("form input#name").first
    box.fill("Test")
    page.click("button:has-text('Tìm kiếm')")
    page.wait_for_timeout(1500)
    filtered = total_shown(page)
    page.click("button:has-text('Làm lại')")
    page.wait_for_timeout(2000)
    total = db_query("SELECT COUNT(*) AS n FROM hotels_hotel")[0]["n"]
    actual["text"] = f"box after reset {box.input_value()!r}; total filtered {filtered}, after reset {total_shown(page)} (DB {total})"
    assert box.input_value() == "" and total_shown(page) == total


@case("SYS-HTL-60", "Admin filters hotels by City ('Thành phố')", "EP (filter by city) + CheckDB",
      "1. Open /hotel\n2. Open filter dropdown on 'Thành phố', select 'Hà Nội', click 'Tìm'", "cityId = Hà Nội",
      "Table sends GET /api/hotels/hotels/?cityId=<id> and lists only Hà Nội hotels")
def test_admin_hotel_filter_city(page, actual):
    open_hotels(page)
    urls = hotel_requests(page)
    drop = column_filter(page, "Thành phố")
    drop.locator(".ant-select-selector").click()
    page.locator(".ant-select-dropdown:visible .ant-select-item-option", has_text="Hà Nội").first.click()
    drop.locator("button:has-text('Tìm')").click()
    page.wait_for_timeout(2000)
    city = db_query("SELECT id FROM cities_city WHERE name='Hà Nội'")[0]["id"]
    n = db_query("SELECT COUNT(*) AS n FROM hotels_hotel WHERE city_id=?", (city,))[0]["n"]
    actual["text"] = f"requests {urls[-1:]}; total shown {total_shown(page)} (DB {n})"
    assert any(f"cityId={city}" in u for u in urls) and total_shown(page) == n


@case("SYS-HTL-61", "Admin filters hotels by Owner ('Chủ khách sạn')", "EP (filter by owner) + CheckDB",
      "1. Open /hotel as admin\n2. Open filter dropdown on 'Chủ khách sạn', select an owner, click 'Tìm'", "ownerId = owner #1",
      "Table sends GET /api/hotels/hotels/?ownerId=<id> and lists only that owner's hotels")
def test_admin_hotel_filter_owner(page, actual):
    open_hotels(page)
    urls = hotel_requests(page)
    drop = column_filter(page, "Chủ khách sạn")
    drop.locator(".ant-select-selector").click()
    page.locator(".ant-select-dropdown:visible .ant-select-item-option", has_text="@owner").first.click()
    drop.locator("button:has-text('Tìm')").click()
    page.wait_for_timeout(2000)
    owner = db_query("SELECT id FROM accounts_customuser WHERE username='owner'")[0]["id"]
    n = db_query("SELECT COUNT(*) AS n FROM hotels_hotel WHERE owner_id=?", (owner,))[0]["n"]
    actual["text"] = f"requests {urls[-1:]}; total shown {total_shown(page)} (DB {n})"
    assert any(f"ownerId={owner}" in u for u in urls) and total_shown(page) == n


@case("SYS-HTL-62", "Admin filters by Price/Star range and resets filter", "State Transition (filter -> reset)",
      "1. Open /hotel, filter 'Giá trị' with min_avg_price = 1000000 -> 'Tìm'\n2. Click 'Reset' in filter dropdown\n3. Inspect subsequent list",
      "min_avg_price = 1000000 then Reset", "Clearing filter resets min_price__gte so all hotels return cleanly")
def test_admin_hotel_filter_reset(page, actual):
    open_hotels(page)
    urls = hotel_requests(page)
    drop = column_filter(page, "Giá trị")
    drop.locator("input[placeholder='Giá từ']").fill("1000000")
    drop.locator("button:has-text('Tìm')").click()
    page.wait_for_timeout(2000)
    filtered = total_shown(page)
    drop = column_filter(page, "Giá trị")
    drop.locator("button:has-text('Reset')").click()
    page.wait_for_timeout(2000)
    total = db_query("SELECT COUNT(*) AS n FROM hotels_hotel")[0]["n"]
    actual["text"] = f"filtered total {filtered}; after reset {total_shown(page)} (DB {total}); last request {urls[-1:]}"
    assert any("min_avg_price=1000000" in u for u in urls) and "min_avg_price" not in urls[-1] and total_shown(page) == total


@case("SYS-HTL-71", "Admin sorts hotel table by ID or Created Date", "Decision Table (sort rule)",
      "1. Open /hotel\n2. Click column sorter on 'ID'", "Sort = id-asc",
      "Table sends sort parameter and orders rows accordingly")
def test_admin_hotel_sort(page, actual):
    open_hotels(page)
    urls = hotel_requests(page)
    page.locator(".ant-table-thead th", has_text="ID").first.click()
    page.wait_for_timeout(2000)
    first = page.locator(ROWS).first.locator("td").first.inner_text().strip()
    low = db_query("SELECT MIN(id) AS n FROM hotels_hotel")[0]["n"]
    actual["text"] = f"request {urls[-1:]}; first row ID {first} (DB min {low})"
    assert any("sort=id-asc" in u for u in urls) and first == str(low)


# ------------------------------------------------------------------ CRUD
@case("SYS-HTL-63", "Admin creates a new hotel with valid data (Create + CheckDB)", "Use Case (Create) + CheckDB",
      "1. Open 'Thêm mới hotel'\n2. Select City 'Hà Nội', Owner, enter Name, lat=21.0285, lng=105.8542, avg_star=4.5, location='12 Hàng Trống'\n3. Click 'Thêm mới'",
      "Valid hotel payload", "Toast 'Thêm mới hotel thành công' appears, modal closes, table reloads, and new row exists in hotels_hotel")
def test_admin_hotel_create(page, actual):
    open_hotels(page)
    open_create(page)
    fill_hotel(page, "SYS HTL63 Valid")
    submit(page)
    rows = db_query("SELECT name, lat, lng, avg_star, location FROM hotels_hotel WHERE name='SYS HTL63 Valid'")
    actual["text"] = f"toasts {toasts(page)}; DB {rows}"
    assert "Thêm mới hotel thành công" in toasts(page) and len(rows) == 1


@case("SYS-HTL-64", "Admin creates a hotel with uploaded image (Create + Media + CheckDB)", "Use Case (Create + Upload) + CheckDB",
      "1. Open 'Thêm mới hotel'\n2. Upload a valid .jpg image in 'Ảnh khách sạn' and submit", "Valid hotel + 1 image file",
      "Image uploads via /api/upload/ and hotels_hotelimage stores the linked image record")
def test_admin_hotel_create_with_image(page, actual):
    open_hotels(page)
    open_create(page)
    fill_hotel(page, "SYS HTL64 Image")
    page.locator(f"{MODAL} input[type=file]").set_input_files(str(MEDIA))
    page.wait_for_timeout(3000)
    submit(page)
    imgs = db_query("SELECT i.image FROM hotels_hotelimage i JOIN hotels_hotel h ON h.id=i.hotel_id WHERE h.name='SYS HTL64 Image'")
    actual["text"] = f"toasts {toasts(page)}; hotelimage rows {imgs}"
    assert len(imgs) == 1


@case("SYS-HTL-65", "Admin views hotel detail modal and nested room table (Read + CheckDB)", "Use Case (Read Detail) + CheckDB",
      "1. Open /hotel\n2. Click a hotel card in 'Khách sạn' column", "First hotel of the list",
      "Modal 'Chi tiết khách sạn' opens with image gallery, map, statistics, and RoomTable for that hotel")
def test_admin_hotel_detail(page, actual):
    open_hotels(page)
    name = page.locator(ROWS).first.locator("p.font-semibold").inner_text().strip()
    page.locator("text=Click để xem chi tiết").first.click()
    page.wait_for_selector(f"{MODAL} >> text=Địa điểm:")
    page.wait_for_timeout(2000)
    body = page.locator(MODAL).inner_text()
    rooms = db_query("SELECT r.room_type FROM rooms_room r JOIN hotels_hotel h ON h.id=r.hotel_id WHERE h.name=?", (name,))
    shown = [r["room_type"] for r in rooms if r["room_type"] in body]
    actual["text"] = f"{name}: modal has map {page.locator(MODAL + ' iframe').count() > 0}; rooms shown {len(shown)}/{len(rooms)}"
    assert "Chi tiết khách sạn" in body and name in body and rooms and len(shown) == len(rooms)


@case("SYS-HTL-66", "Admin edits an existing hotel's name and address (Update + CheckDB)", "Use Case (Update) + CheckDB",
      "1. Click Edit icon on a test hotel row\n2. Update 'Tên' and 'Địa điểm', click 'Xác nhận'", "Updated name & location",
      "Toast 'Cập nhật hotel thành công' appears, modal closes, table and hotels_hotel DB reflect updated values")
def test_admin_hotel_update(page, actual):
    hid = api_hotel("SYS HTL66 Before")
    open_hotels(page)
    page.locator(ROWS).first.locator(".anticon-edit").click()
    page.wait_for_selector(f"{MODAL} >> text=Cập nhật hotel")
    page.wait_for_timeout(1000)
    page.fill(f"{MODAL} input#name", "SYS HTL66 After")
    page.fill(f"{MODAL} input#location", "99 Phố Huế")
    submit(page)
    row = db_query("SELECT name, location FROM hotels_hotel WHERE id=?", (hid,))[0]
    actual["text"] = f"toasts {toasts(page)}; DB {row}"
    assert "Cập nhật hotel thành công" in toasts(page) and row == {"name": "SYS HTL66 After", "location": "99 Phố Huế"}


@case("SYS-HTL-67", "Admin updates a hotel without re-uploading images preserves existing images", "Use Case (Update) + CheckDB",
      "1. Open Edit modal for a hotel with existing images\n2. Change 'Tên' only and click 'Xác nhận'", "Existing images untouched",
      "Existing hotels_hotelimage records remain linked to the hotel after update")
def test_admin_hotel_update_keeps_images(page, actual):
    open_hotels(page)
    hid = db_query("SELECT MAX(id) AS n FROM hotels_hotel")[0]["n"]  # first row (sort id-desc)
    before = db_query("SELECT image FROM hotels_hotelimage WHERE hotel_id=? ORDER BY image", (hid,))
    page.locator(ROWS).first.locator(".anticon-edit").click()
    page.wait_for_selector(f"{MODAL} >> text=Cập nhật hotel")
    page.wait_for_timeout(1500)
    page.fill(f"{MODAL} input#name", "SYS HTL67 Renamed")
    submit(page)
    after = db_query("SELECT image FROM hotels_hotelimage WHERE hotel_id=? ORDER BY image", (hid,))
    actual["text"] = f"hotel {hid}: images before {len(before)}, after {len(after)}; toasts {toasts(page)}"
    assert before and after == before


@case("SYS-HTL-68", "Admin edits a hotel with whitespace-only name", "Appendix F - blank input",
      "1. Open Edit modal for an existing hotel\n2. Replace 'Tên' with '   ' (spaces only) and click 'Xác nhận'", "name = '   ' (spaces only)",
      "Client form validation rejects whitespace-only name before sending API request")
def test_admin_hotel_blank_name(page, actual):
    open_hotels(page)
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    page.locator(ROWS).first.locator(".anticon-edit").click()
    page.wait_for_selector(f"{MODAL} >> text=Cập nhật hotel")
    page.wait_for_timeout(1000)
    page.fill(f"{MODAL} input#name", "   ")
    submit(page)
    errors = page.locator(f"{MODAL} .ant-form-item-explain-error").all_inner_texts()
    actual["text"] = f"client errors {errors}; PUT requests sent {len(puts)}; toasts {toasts(page)}"
    assert errors and not puts


@case("SYS-HTL-69", "Admin cancels hotel deletion in confirmation popup", "Use Case (Delete cancel)",
      "1. Click Delete icon on a hotel row\n2. Click 'Hủy' in 'Xác nhận xóa khách sạn' Popconfirm", "Cancel delete",
      "Popconfirm closes, no DELETE request is sent, and hotel remains in table and DB")
def test_admin_hotel_delete_cancel(page, actual):
    open_hotels(page)
    deletes = []
    page.on("request", lambda r: deletes.append(r.url) if r.method == "DELETE" else None)
    before = db_query("SELECT COUNT(*) AS n FROM hotels_hotel")[0]["n"]
    page.locator(ROWS).first.locator(".anticon-delete").click()
    page.click(".ant-popover:visible button:has-text('Hủy')")
    page.wait_for_timeout(1500)
    after = db_query("SELECT COUNT(*) AS n FROM hotels_hotel")[0]["n"]
    actual["text"] = f"DELETE requests {len(deletes)}; hotels before {before}, after {after}"
    assert not deletes and after == before


@case("SYS-HTL-70", "Admin confirms hotel deletion shows success feedback and reloads table (Delete + CheckDB)", "Use Case (Delete) + CheckDB",
      "1. Click Delete icon on a test hotel row\n2. Click 'Xác nhận' in Popconfirm", "Confirm delete",
      "Toast 'Xóa hotel thành công' appears and table reloads automatically without the deleted hotel")
def test_admin_hotel_delete_confirm(page, actual):
    hid = api_hotel("SYS HTL70 Delete")
    open_hotels(page)
    page.locator(ROWS).first.locator(".anticon-delete").click()
    page.click(".ant-popover:visible button:has-text('Xác nhận')")
    page.wait_for_timeout(2500)
    in_db = db_query("SELECT COUNT(*) AS n FROM hotels_hotel WHERE id=?", (hid,))[0]["n"]
    still_listed = "SYS HTL70 Delete" in page.locator(".ant-table-tbody").inner_text()
    actual["text"] = f"toasts {toasts(page)}; row in DB {in_db}; still listed {still_listed}"
    assert "Xóa hotel thành công" in toasts(page) and in_db == 0 and not still_listed


# ------------------------------------------------------------------ security / non-functional
@case("SYS-HTL-72", "Customer account cannot call Admin Hotel Create/Update/Delete API", "Security (RBAC / BOLA)",
      "1. Authenticate as customer / 123456 (ROLE.CUSTOMER)\n2. Send POST /api/hotels/hotels/create/ with Bearer token",
      "Customer JWT + valid hotel body", "Server returns 403 Forbidden and rejects the mutation")
def test_customer_cannot_create_hotel(page, actual):
    import urllib.error
    try:
        api("POST", "/hotels/hotels/create/", {"city": 21, "owner": 18, "name": "SYS HTL72 Customer", "lat": 21.0,
                                               "lng": 105.0, "location": "x"}, api_token("customer"))
        code = 200
    except urllib.error.HTTPError as e:
        code = e.code
    rows = db_query("SELECT COUNT(*) AS n FROM hotels_hotel WHERE name='SYS HTL72 Customer'")[0]["n"]
    actual["text"] = f"HTTP {code}; rows created {rows}"
    assert code == 403 and rows == 0


@case("SYS-HTL-73", "Owner role only sees their own hotels in Admin /hotel", "Security (data isolation) + CheckDB",
      "1. Log in to agoda-admin as owner (ROLE.OWNER)\n2. Open /hotel", "Owner account",
      "API request includes ownerId=<user.id> and table lists only hotels owned by that owner")
def test_owner_sees_own_hotels(page, actual):
    urls = hotel_requests(page)
    open_hotels(page, "owner")
    owner = db_query("SELECT id FROM accounts_customuser WHERE username='owner'")[0]["id"]
    n = db_query("SELECT COUNT(*) AS n FROM hotels_hotel WHERE owner_id=?", (owner,))[0]["n"]
    actual["text"] = f"request {urls[-1:]}; total shown {total_shown(page)} (DB {n})"
    assert any(f"ownerId={owner}" in u for u in urls) and total_shown(page) == n


@case("SYS-HTL-74", "Admin /hotel page load time", "Non-functional (Efficiency - McCall)",
      "1. Log in as admin\n2. Navigate to http://localhost:5173/hotel and measure until table rows render", "Admin /hotel",
      "Page load and initial hotel list render in < 5000 ms")
def test_admin_hotel_load_time(page, actual):
    login_as(page)
    start = time.perf_counter()
    page.goto(f"{ADMIN}/hotel")
    page.wait_for_selector(ROWS, timeout=20000)
    ms = (time.perf_counter() - start) * 1000
    actual["text"] = f"rows rendered after {ms:.0f} ms"
    assert ms < 5000


@case("SYS-HTL-75", "Admin /hotel route smoke check", "Smoke (admin navigation)",
      "1. Log in as admin and open /hotel\n2. Reload page (F5)", "Admin /hotel",
      "Route renders 'Danh sách hotel' cleanly with HTTP 200 and no fatal runtime errors")
def test_admin_hotel_smoke(page, actual):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    open_hotels(page)
    resp = page.reload()
    page.wait_for_selector(ROWS, timeout=20000)
    actual["text"] = f"reload HTTP {resp.status if resp else None}; title shown {'Danh sách hotel' in page.inner_text('body')}; runtime errors {errors[:2]}"
    assert resp and resp.status == 200 and "Danh sách hotel" in page.inner_text("body") and not errors
