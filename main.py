import streamlit as st
import pandas as pd
import io
import os
import re
import pickle
import numpy as np
from datetime import datetime
from st_aggrid import AgGrid, GridOptionsBuilder, JsCode, GridUpdateMode
import streamlit_authenticator as stauth

# Cấu hình giao diện trang web
st.set_page_config(page_title="Hệ thống Phân bổ Vật tư & Kế hoạch Sản xuất", layout="wide", page_icon="📦")

# ----------------- ĐĂNG NHẬP: chặn toàn bộ nội dung phía dưới nếu chưa đăng nhập, để có thể đưa app lên
# Streamlit Cloud và chia sẻ link cho nhiều người dùng qua tài khoản riêng (thay vì chỉ chạy trên 1 máy). Tài
# khoản/mật khẩu lấy từ st.secrets (.streamlit/secrets.toml khi chạy máy này, hoặc mục Secrets trên Streamlit
# Cloud khi deploy) - KHÔNG hard-code trong code để không lộ mật khẩu khi đưa code lên GitHub. -----------------
credentials = {"usernames": {}}
USER_ROLES = {}
for _uname, _info in st.secrets["credentials"]["usernames"].items():
    credentials["usernames"][_uname] = {"name": _info["name"], "password": _info["password"]}
    # Mặc định "viewer" (chỉ xem) nếu không ghi role trong Secrets - tránh vô tình cấp quyền admin cho ai đó.
    USER_ROLES[_uname] = _info["role"] if "role" in _info else "viewer"

authenticator = stauth.Authenticate(
    credentials,
    st.secrets["cookie"]["name"],
    st.secrets["cookie"]["key"],
    st.secrets["cookie"]["expiry_days"],
)

# Bọc form đăng nhập trong cột giữa hẹp hơn - trang đang để layout="wide" nên nếu không bọc, form sẽ kéo dài
# hết chiều ngang màn hình rất mất thẩm mỹ, trong khi 1 form đăng nhập chỉ cần gọn ở giữa trang.
_col_login_l, _col_login_mid, _col_login_r = st.columns([1, 1.4, 1])
with _col_login_mid:
    authenticator.login(fields={
        'Form name': 'Đăng nhập', 'Username': 'Tên đăng nhập', 'Password': 'Mật khẩu', 'Login': 'Đăng nhập'
    })

    _auth_status = st.session_state.get('authentication_status')
    if _auth_status is False:
        st.error("❌ Sai tên đăng nhập hoặc mật khẩu.")
        st.stop()
    elif _auth_status is None:
        st.info("👋 Vui lòng đăng nhập để sử dụng hệ thống.")
        st.stop()

IS_ADMIN = USER_ROLES.get(st.session_state.get('username'), 'viewer') == 'admin'
st.session_state['is_admin'] = IS_ADMIN

with st.sidebar:
    st.markdown(
        "<div style='color: #ffffff; font-size: 19px; font-weight: 700; padding: 4px 0 10px 0;'>"
        "📦 Phân Bổ NVL &amp; KHSX</div>",
        unsafe_allow_html=True
    )
    # Tên đăng nhập đặt ngay đầu sidebar (dưới logo) - nút "Đăng xuất" ẩn trong 1 popover, chỉ hiện khi bấm vào
    # tên đăng nhập, đỡ chiếm chỗ.
    with st.popover(f"👤 {st.session_state['name']}", use_container_width=True):
        authenticator.logout("🚪 Đăng xuất", "main")

# --- GIAO DIỆN KIỂU DASHBOARD (card bo tròn, tab dạng pill, khung tải file bo tròn) - theo ảnh mẫu người dùng cung cấp ---
st.markdown("""
<style>
:root {
    --brand-blue: #2563eb;
    --brand-blue-dark: #1d4ed8;
    --brand-teal: #0d9488;
    --card-bg: #ffffff;
    --card-border: #e5e9f0;
}

/* Nền tổng thể hơi ngả xám nhạt cho nổi khối card trắng */
[data-testid="stAppViewContainer"] > .main {
    background-color: #f5f7fa;
}

/* Giảm khoảng trắng mặc định (khá lớn) phía trên cùng trang, để tiêu đề/tên đăng nhập nằm gần thanh công cụ
   (Share/GitHub...) của Streamlit Cloud hơn thay vì cách xa 1 khoảng lớn như mặc định. Xác nhận đúng tên
   data-testid="stMainBlockContainer" bằng cách soi trực tiếp trong file JS đã build kèm theo bản Streamlit
   đang cài (1.58.0), không đoán suông theo class .block-container (dễ đổi tên giữa các bản).
   LƯU Ý: để 0rem bị đè khuất sau thanh Share/GitHub cố định của Streamlit Cloud (thanh đó nổi đè lên phần đầu
   trang) - phải chừa lại đủ khoảng trống mới không bị che mất nội dung. */
[data-testid="stMainBlockContainer"] { padding-top: 3.5rem !important; }
[data-testid="stSidebar"] [data-testid="stMainBlockContainer"] { padding-top: 1rem !important; }
/* Popover tên đăng nhập + hàng chứa nó không cần khoảng cách dưới lớn - kéo khối tab bên dưới lên sát hơn */
div[data-testid="stPopover"] { margin-bottom: -8px; }

/* Tab dạng pill bo tròn, nền sáng chữ đậm - ĐÃ XÁC NHẬN đọc rõ được (không phụ thuộc phải thắng CSS nội bộ của
   BaseWeb mới hiện được chữ) - quay lại kiểu này sau khi thử "nền xanh đậm nguyên thanh + chữ trắng" bị lỗi
   chữ chìm mất, không đọc được, theo phản hồi trực tiếp của người dùng. */
.stTabs [data-baseweb="tab-list"] { gap: 8px; background-color: transparent; }
.stTabs [data-baseweb="tab"] {
    background-color: #eaf1fd;
    border-radius: 999px !important;
    padding: 8px 20px;
    color: var(--brand-blue-dark);
    font-weight: 600;
    border: none !important;
}
.stTabs [aria-selected="true"] {
    background-color: var(--brand-blue) !important;
    color: #ffffff !important;
}
.stTabs [data-baseweb="tab-highlight"] { display: none; }

/* Thanh điều hướng dạng pill nằm ngang, tô nền xanh đậm nguyên dải - dùng st.radio(horizontal=True) bọc trong
   st.container(key=...) THAY CHO st.tabs() ở những chỗ không cần giữ trạng thái widget qua lại giữa các mục
   (5 sheet kết quả) - cùng kỹ thuật với menu dọc sidebar (đã xác nhận hoạt động đúng, đọc rõ được) nên chắc
   chắn tô màu + đổi màu chữ thành công, không phụ thuộc phải thắng CSS nội bộ của BaseWeb như st.tabs(). */
[class*="pill_nav"] {
    background-color: var(--brand-blue-dark);
    border-radius: 14px;
    padding: 10px;
    margin-bottom: 10px;
}
[class*="pill_nav"] .stRadio [role="radiogroup"] { flex-direction: row; flex-wrap: wrap; gap: 6px; }
[class*="pill_nav"] .stRadio label {
    background-color: rgba(255,255,255,0.12);
    border-radius: 999px;
    padding: 8px 18px;
    width: auto;
    border: 1px solid transparent;
}
[class*="pill_nav"] .stRadio label div[data-testid="stMarkdownContainer"] p {
    color: #ffffff !important;
    font-weight: 600;
}
[class*="pill_nav"] .stRadio label:hover { background-color: rgba(255,255,255,0.22); }
[class*="pill_nav"] .stRadio label:has(input:checked) {
    background-color: #ffffff !important;
    border-color: #ffffff !important;
}
[class*="pill_nav"] .stRadio label:has(input:checked) div[data-testid="stMarkdownContainer"] p {
    color: var(--brand-blue-dark) !important;
    font-weight: 700 !important;
}

/* Toàn bộ sidebar tô nền xanh đậm (giống cột menu trái trong ảnh mẫu), chữ trắng để đọc được trên nền đậm.
   Chỉ áp màu trắng cho các đoạn chữ hiển thị (markdown/caption), KHÔNG áp bừa lên mọi thẻ - tránh làm chữ bên
   trong nút bấm (vốn có nền riêng màu sáng) bị chìm mất vì trùng màu nền của chính nút đó. */
[data-testid="stSidebar"] { background-color: var(--brand-blue-dark); }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] hr { color: #ffffff; }
[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,0.25); }

/* Nút bấm tên đăng nhập (st.popover) trong sidebar - nền kính mờ trắng nhạt, chữ trắng, hợp nền xanh đậm */
[data-testid="stSidebar"] div[data-testid="stPopover"] button {
    background-color: rgba(255,255,255,0.14) !important;
    border-color: rgba(255,255,255,0.3) !important;
}
[data-testid="stSidebar"] div[data-testid="stPopover"] button p { color: #ffffff !important; }

/* Menu điều hướng dạng danh sách dọc trong sidebar (st.sidebar.radio dùng để chọn khu vực/sheet) - trông giống
   cột menu trái trong ảnh mẫu người dùng cung cấp, thay vì nút radio nhỏ mặc định của Streamlit */
[data-testid="stSidebar"] .stRadio [role="radiogroup"] { gap: 4px; }
[data-testid="stSidebar"] .stRadio label {
    padding: 10px 12px;
    border-radius: 10px;
    width: 100%;
    font-weight: 500;
    border: 1px solid transparent;
    background-color: rgba(255,255,255,0.10);
}
[data-testid="stSidebar"] .stRadio label div[data-testid="stMarkdownContainer"] p { color: #ffffff; }
[data-testid="stSidebar"] .stRadio label:hover { background-color: rgba(255,255,255,0.20); }
/* :has(input:checked) đọc thẳng trạng thái chọn của thẻ <input type="radio"> gốc - đáng tin cậy hơn dò theo
   thuộc tính data-* riêng của Streamlit (có thể đổi tên giữa các bản), giống cách chọn CSS chuẩn của trình duyệt */
[data-testid="stSidebar"] .stRadio label:has(input:checked) {
    background-color: #ffffff !important;
    border-color: #ffffff !important;
}
[data-testid="stSidebar"] .stRadio label:has(input:checked) div[data-testid="stMarkdownContainer"] p {
    color: var(--brand-blue-dark) !important;
    font-weight: 700;
}

/* Hàng ô chọn nhanh (checklist_cols multiselect) ngay trên mỗi bảng - tô nền xanh nhạt để nổi bật thành 1 dải
   riêng, thay vì chìm vào nền trắng như trước. Container tạo qua st.container(key=f"{key}_filter_row") nên
   luôn có "_filter_row" trong tên class - dùng chọn theo kiểu "chứa chuỗi con" để áp dụng chung mọi bảng. */
[class*="_filter_row"] {
    background-color: #eaf1fd;
    border-radius: 12px;
    padding: 14px 16px 4px 16px;
    margin-bottom: 10px;
}

/* Card bo tròn cho container/expander có viền (st.container(border=True), st.expander) */
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] {
    border-radius: 14px !important;
    border: 1px solid var(--card-border) !important;
    box-shadow: 0 1px 3px rgba(16, 24, 40, 0.06);
    background-color: var(--card-bg);
}

/* Khung kéo-thả tải file bo tròn, nổi bật icon giữa khung */
[data-testid="stFileUploaderDropzone"] {
    border-radius: 14px !important;
    background-color: #fafbfd !important;
    border: 1.5px dashed #c7d2e0 !important;
}

/* Nút bấm bo tròn kiểu pill, đồng bộ màu thương hiệu */
.stButton > button, .stDownloadButton > button {
    border-radius: 999px !important;
    font-weight: 600;
    border: none;
}
.stDownloadButton > button {
    background-color: var(--brand-teal);
    color: #ffffff;
}

/* Banner thông báo (st.info) bo tròn giống banner xanh trong ảnh mẫu */
[data-testid="stAlertContainer"], [data-testid="stAlert"] {
    border-radius: 12px !important;
}

/* Thẻ số liệu (st.metric) trông như card KPI */
[data-testid="stMetric"] {
    background-color: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 14px;
    padding: 14px 16px;
    box-shadow: 0 1px 3px rgba(16, 24, 40, 0.06);
}
</style>
""", unsafe_allow_html=True)


# ----------------- HÀM XỬ LÝ ĐỌC FILE THÔNG MINH -----------------
HEADER_KEYWORDS = ['mã', 'tên', 'số lượng', 'định mức', 'tồn']

def find_header_row(df_raw, max_scan=10):
    """Dò dòng tiêu đề thật trong vài dòng đầu, bỏ qua các dòng mở đầu kiểu báo cáo/ngày tháng/kho."""
    for i in range(min(max_scan, len(df_raw))):
        row = df_raw.iloc[i]
        if row.notna().sum() >= 2 and any(any(k in str(val).lower() for k in HEADER_KEYWORDS) for val in row):
            return i
    return 0

def load_uploaded_file(uploaded_file):
    if uploaded_file is None:
        return None

    filename = uploaded_file.name.lower()

    # 1. Đọc file Excel (.xlsx/.xlsm dùng openpyxl; .xls nhị phân cũ dùng xlrd - openpyxl không đọc được .xls)
    if filename.endswith(('.xlsx', '.xls', '.xlsm')):
        engine = 'xlrd' if filename.endswith('.xls') else 'openpyxl'
        try:
            df_raw = pd.read_excel(uploaded_file, engine=engine, header=None)
            header_row = find_header_row(df_raw)
            df = pd.read_excel(uploaded_file, skiprows=header_row, engine=engine)
            return df
        except Exception as e:
            st.error(f"Lỗi đọc file Excel {uploaded_file.name}: {e}")
            return None

    # 2. Đọc file CSV
    separators = [';', ',']
    encodings = ['utf-8-sig', 'cp1252', 'cp1258', 'utf-8', 'latin1']
    file_bytes = uploaded_file.getvalue()

    for sep in separators:
        for enc in encodings:
            try:
                df_raw = pd.read_csv(io.BytesIO(file_bytes), encoding=enc, sep=sep, header=None)
                if df_raw.shape[1] >= 2 and df_raw.shape[0] > 0:
                    header_row = find_header_row(df_raw)
                    df = pd.read_csv(io.BytesIO(file_bytes), encoding=enc, sep=sep, header=header_row)
                    return df
            except Exception:
                continue

    try:
        return pd.read_csv(io.BytesIO(file_bytes), encoding='utf-8', sep=None, engine='python', on_bad_lines='skip')
    except Exception:
        return pd.read_csv(io.BytesIO(file_bytes), encoding='utf-8', encoding_errors='ignore', on_bad_lines='skip')

# --- HÀM TỰ ĐỘNG DÒ CỘT THÔNG MINH THEO TỪ KHÓA ---
def find_column_by_keywords(df, keywords, default_idx=None):
    """Trả về (tên_cột, đã_khớp_từ_khóa_hay_chưa).
    Nếu không khớp từ khóa nào và không có default_idx hợp lệ, trả về (None, False)
    thay vì đoán bừa một cột (tránh lỗi index âm '-1' bị hiểu thành cột cuối)."""
    for col in df.columns:
        col_str = str(col).lower().strip()
        if any(k in col_str for k in keywords):
            return col, True
    if default_idx is not None and 0 <= default_idx < len(df.columns):
        return df.columns[default_idx], False
    return None, False

# --- NGUYÊN VẬT LIỆU LUÔN COI LÀ ĐỦ 100% (KHÔNG GIỚI HẠN THEO TỒN KHO) ---
UNLIMITED_STOCK_CODES = {'309084'}
UNLIMITED_STOCK_NAME_KEYWORDS = ['nước tinh khiết']

def is_unlimited_stock_material(nvl_id, ten_nvl_str):
    return nvl_id in UNLIMITED_STOCK_CODES or any(k in ten_nvl_str for k in UNLIMITED_STOCK_NAME_KEYWORDS)

# --- THUẬT TOÁN PHÂN BỔ TỒN KHO DÙNG CHUNG: TỐI ĐA SỐ SẢN PHẨM/LỆNH SẢN XUẤT ĐƯỢC ĐỦ 100% ---
def allocate_stock_maximize_completed_orders(
    df_demand, stock_pool, chia_ty_le_nvl_set=None, priority_col=None,
    uu_tien_pairs=None, khong_uu_tien_pairs=None
):
    """Phân bổ tồn kho (stock_pool: dict KEY_NVL -> số lượng khả dụng, bị trừ dần trong hàm này) cho các dòng
    nhu cầu df_demand (bắt buộc có cột 'KEY_NVL', 'KEY_SAN_PHAM', 'Tên Nguyên Vật Liệu', 'Tổng nhu cầu').
    Trả về df_demand kèm cột mới 'Tồn kho phân bổ'.

    Thuật toán THEO TỪNG LỆNH (order-centric), không phải theo từng vật tư độc lập như trước - vì phân bổ theo
    từng vật tư riêng lẻ có thể bỏ sót 1 lệnh chỉ còn thiếu ĐÚNG 1 vật tư (mà vật tư đó thật ra vẫn đủ tồn kho)
    chỉ vì lệnh đó không phải lệnh "nhỏ nhất" của riêng vật tư đó.
    Trong mỗi tầng ưu tiên (priority_col, bậc cao xử lý trước):
      Vòng 1: xét từng LỆNH theo thứ tự lệnh cần CÀNG ÍT LOẠI vật tư (không kể NVL không giới hạn/chia tỷ lệ)
              càng được xét trước. Nếu tồn kho hiện còn đủ cho TẤT CẢ vật tư lệnh đó cần thì cấp TRỌN 100% cho
              lệnh đó (trừ vào từng vật tư liên quan); lệnh không đủ tồn kho ở dù chỉ 1 vật tư thì để dành, xử ở Vòng 2.
      Vòng 2: với các lệnh chưa được cấp ở Vòng 1, cấp nốt phần tồn kho còn dư theo từng vật tư (nhu cầu nhỏ nhất
              trước, giống thuật toán cũ) để không lãng phí tồn kho, dù các lệnh này không đạt đủ 100%.
    NVL "luôn đủ 100%" (is_unlimited_stock_material) luôn được cấp đủ ngay từ đầu, không tính vào Vòng 1/2.
    NVL trong chia_ty_le_nvl_set được chia đều theo tỷ lệ nhu cầu (như cũ), tách riêng khỏi logic theo lệnh.

    uu_tien_pairs/khong_uu_tien_pairs: set các tuple (KEY_NVL, KEY_SAN_PHAM) được người dùng đánh dấu thủ công
    riêng cho ĐÚNG 1 cặp vật tư x lệnh đó (khác với priority_col vốn áp dụng chung cho CẢ LỆNH trên MỌI vật tư):
      - uu_tien_pairs: cấp NGAY từ đầu (Bước 0, trước cả Vòng 1) cho đúng cặp đó, không chờ đến lượt.
      - khong_uu_tien_pairs: cặp này KHÔNG được "thắng" ở Vòng 1 (dù tồn kho instant đủ) để nhường chỗ cho các
        lệnh khác cùng cần vật tư đó; ở Vòng 2 luôn xếp SAU CÙNG khi chia phần tồn kho còn dư của vật tư đó,
        để tối ưu NVL cho các sản phẩm/lệnh khác trước."""
    chia_ty_le_nvl_set = chia_ty_le_nvl_set or set()
    uu_tien_pairs = uu_tien_pairs or set()
    khong_uu_tien_pairs = khong_uu_tien_pairs or set()
    df_demand = df_demand.copy()
    df_demand['Tồn kho phân bổ'] = 0.0
    has_priority = priority_col is not None and priority_col in df_demand.columns

    # Dòng có Mã NVL không hợp lệ (NaN/'nan') không được xử lý (giữ 'Tồn kho phân bổ' = 0), tránh việc chúng bị
    # tính vào "số loại vật tư" của lệnh hay chặn lệnh hoàn thành 100% một cách sai lệch.
    is_valid_nvl = df_demand['KEY_NVL'].notna() & (df_demand['KEY_NVL'] != 'nan')

    is_unlimited_row = pd.Series(False, index=df_demand.index)
    is_unlimited_row[is_valid_nvl] = df_demand.loc[is_valid_nvl].apply(
        lambda r: is_unlimited_stock_material(r['KEY_NVL'], str(r['Tên Nguyên Vật Liệu']).lower()), axis=1
    )
    is_chia_ty_le_row = is_valid_nvl & df_demand['KEY_NVL'].isin(chia_ty_le_nvl_set)

    # --- NVL luôn đủ 100% ---
    df_demand.loc[is_unlimited_row, 'Tồn kho phân bổ'] = df_demand.loc[is_unlimited_row, 'Tổng nhu cầu']

    # --- BƯỚC 0: cặp vật tư x lệnh được đánh dấu "Ưu tiên" riêng -> cấp trước tất cả (kể cả trước Vòng 1) ---
    is_uu_tien_row = pd.Series(False, index=df_demand.index)
    if uu_tien_pairs:
        eligible = is_valid_nvl & ~is_unlimited_row & ~is_chia_ty_le_row
        is_uu_tien_row[eligible] = df_demand.loc[eligible].apply(
            lambda r: (r['KEY_NVL'], r['KEY_SAN_PHAM']) in uu_tien_pairs, axis=1
        )
        for idx, row in df_demand[is_uu_tien_row].sort_values('Tổng nhu cầu').iterrows():
            nvl = row['KEY_NVL']
            nhu_cau = row['Tổng nhu cầu']
            remaining = stock_pool.get(nvl, 0)
            cap = min(nhu_cau, remaining) if nhu_cau > 0 else 0
            df_demand.loc[idx, 'Tồn kho phân bổ'] = cap
            stock_pool[nvl] = remaining - cap

    # --- NVL chia theo tỷ lệ: xử lý riêng theo từng vật tư (không theo lệnh) ---
    df_chia_ty_le = df_demand[is_chia_ty_le_row & ~is_unlimited_row]
    for nvl_id, group in df_chia_ty_le.groupby('KEY_NVL', sort=False):
        remaining_stock = stock_pool.get(nvl_id, 0)
        levels = sorted(group[priority_col].unique(), reverse=True) if has_priority else [None]
        for level in levels:
            sub = group[group[priority_col] == level] if has_priority else group
            sub = sub[sub['Tổng nhu cầu'] > 0]
            if sub.empty:
                continue
            sub_demand_total = sub['Tổng nhu cầu'].sum()
            if sub_demand_total <= remaining_stock:
                df_demand.loc[sub.index, 'Tồn kho phân bổ'] = sub['Tổng nhu cầu']
                remaining_stock -= sub_demand_total
            else:
                ratio = (remaining_stock / sub_demand_total) if sub_demand_total > 0 else 0
                df_demand.loc[sub.index, 'Tồn kho phân bổ'] = sub['Tổng nhu cầu'] * ratio
                remaining_stock = 0
        stock_pool[nvl_id] = remaining_stock

    # --- Phần còn lại: phân bổ THEO TỪNG LỆNH để tối đa số lệnh đủ 100% ---
    df_normal = df_demand[is_valid_nvl & ~is_unlimited_row & ~is_chia_ty_le_row & ~is_uu_tien_row]
    levels = sorted(df_normal[priority_col].unique(), reverse=True) if has_priority else [None]

    for level in levels:
        sub_tier = df_normal[df_normal[priority_col] == level] if has_priority else df_normal
        sub_tier = sub_tier[sub_tier['Tổng nhu cầu'] > 0]
        if sub_tier.empty:
            continue

        groups_by_lenh = dict(list(sub_tier.groupby('KEY_SAN_PHAM', sort=False)))
        so_vat_tu_theo_lenh = sub_tier.groupby('KEY_SAN_PHAM')['KEY_NVL'].nunique().sort_values()

        chua_xong_lenh = []
        for lenh in so_vat_tu_theo_lenh.index:
            rows = groups_by_lenh[lenh]
            # Cặp (vật tư, lệnh) bị đánh dấu "Không ưu tiên" không được thắng ở Vòng 1 dù tồn kho hiện đủ,
            # để nhường cho các lệnh khác cùng cần vật tư đó - toàn bộ lệnh này bị đẩy xuống Vòng 2.
            du_ton_kho = all(
                (nvl, lenh) not in khong_uu_tien_pairs and stock_pool.get(nvl, 0) >= nhu_cau - 1e-9
                for nvl, nhu_cau in zip(rows['KEY_NVL'], rows['Tổng nhu cầu'])
            )
            if du_ton_kho:
                for idx, nvl, nhu_cau in zip(rows.index, rows['KEY_NVL'], rows['Tổng nhu cầu']):
                    df_demand.loc[idx, 'Tồn kho phân bổ'] = nhu_cau
                    stock_pool[nvl] = stock_pool.get(nvl, 0) - nhu_cau
            else:
                chua_xong_lenh.append(lenh)

        # Vòng 2: cấp nốt phần tồn kho còn dư cho các lệnh chưa đủ 100% ở Vòng 1, theo từng vật tư (nhu cầu nhỏ nhất
        # trước; riêng cặp bị đánh dấu "Không ưu tiên" luôn xếp SAU CÙNG bất kể nhu cầu lớn/nhỏ, để tối ưu NVL cho
        # các lệnh/sản phẩm khác trước).
        rows_con_lai = sub_tier[sub_tier['KEY_SAN_PHAM'].isin(chua_xong_lenh)]
        for nvl_id, group in rows_con_lai.groupby('KEY_NVL', sort=False):
            remaining_stock = stock_pool.get(nvl_id, 0)
            if remaining_stock <= 0:
                continue
            group = group.copy()
            group['_khong_uu_tien'] = group['KEY_SAN_PHAM'].apply(lambda lenh: (nvl_id, lenh) in khong_uu_tien_pairs)
            group_sorted = group.sort_values(['_khong_uu_tien', 'Tổng nhu cầu'])
            for idx, row in group_sorted.iterrows():
                d = row['Tổng nhu cầu']
                if d <= remaining_stock:
                    df_demand.loc[idx, 'Tồn kho phân bổ'] = d
                    remaining_stock -= d
                else:
                    df_demand.loc[idx, 'Tồn kho phân bổ'] = remaining_stock
                    remaining_stock = 0
            stock_pool[nvl_id] = remaining_stock

    return df_demand

# --- HIỂN THỊ BẢNG VỚI BỘ LỌC TỪNG CỘT KIỂU EXCEL (AgGrid) - DÙNG CHUNG CHO TẤT CẢ SHEET/TAB ---
_AGGRID_NUMBER_FORMATTER = JsCode("""
function(params) {
    if (params.value === null || params.value === undefined || params.value === '') { return ''; }
    var n = Number(params.value);
    if (isNaN(n)) { return params.value; }
    return n.toLocaleString('vi-VN', {maximumFractionDigits: 2});
}
""")

# --- CÁC MẪU TÔ NỀN CẢ DÒNG (getRowStyle) THAY CHO CÁC HÀM highlight_*_row CŨ ---
ROW_STYLE_HOT_JS = JsCode("""
function(params) {
    if (params.data && Number(params.data['Ưu Tiên HOT']) === 1) {
        return {backgroundColor: '#ffe6e6'};
    }
    return null;
}
""")

ROW_STYLE_PRIORITY1_CD_JS = JsCode("""
function(params) {
    if (params.data && String(params.data['Nhóm ưu tiên']).indexOf('1') === 0) {
        return {backgroundColor: '#ffe6e6'};
    }
    return null;
}
""")

ROW_STYLE_PRIORITY1_PARENT_CD_JS = JsCode("""
function(params) {
    if (params.data && params.data['Lệnh sản xuất'] === '(Tổng tồn kho vật tư)') {
        return {backgroundColor: '#eef2f7', fontWeight: 'bold'};
    }
    if (params.data && String(params.data['Nhóm ưu tiên']).indexOf('1') === 0) {
        return {backgroundColor: '#ffe6e6'};
    }
    return null;
}
""")

# --- DỊCH TIẾNG VIỆT CHO GIAO DIỆN AgGrid (menu lọc, sắp xếp, cột...) - áp dụng chung cho mọi bảng ---
AGGRID_LOCALE_VI = {
    # Lọc văn bản/số/ngày
    'filterOoo': 'Lọc...',
    'equals': 'Bằng',
    'notEqual': 'Không bằng',
    'lessThan': 'Nhỏ hơn',
    'greaterThan': 'Lớn hơn',
    'lessThanOrEqual': 'Nhỏ hơn hoặc bằng',
    'greaterThanOrEqual': 'Lớn hơn hoặc bằng',
    'inRange': 'Trong khoảng',
    'inRangeStart': 'từ',
    'inRangeEnd': 'đến',
    'contains': 'Chứa',
    'notContains': 'Không chứa',
    'startsWith': 'Bắt đầu bằng',
    'endsWith': 'Kết thúc bằng',
    'blank': 'Trống',
    'notBlank': 'Không trống',
    'andCondition': 'VÀ',
    'orCondition': 'HOẶC',
    'applyFilter': 'Áp dụng',
    'resetFilter': 'Đặt lại',
    'clearFilter': 'Xóa lọc',
    'cancelFilter': 'Hủy',
    'textFilter': 'Lọc văn bản',
    'numberFilter': 'Lọc số',
    'dateFilter': 'Lọc ngày',
    'setFilter': 'Lọc danh sách',
    'selectAll': 'Chọn tất cả',
    'searchOoo': 'Tìm kiếm...',
    'blanks': '(Trống)',
    'noMatches': 'Không có kết quả',
    # Menu cột
    'pinColumn': 'Ghim cột',
    'pinLeft': 'Ghim trái',
    'pinRight': 'Ghim phải',
    'noPin': 'Bỏ ghim',
    'autosizeThisColumn': 'Tự co giãn cột này',
    'autosizeAllColumns': 'Tự co giãn tất cả cột',
    'groupBy': 'Nhóm theo',
    'ungroupBy': 'Bỏ nhóm theo',
    'resetColumns': 'Đặt lại cột',
    'expandAll': 'Mở rộng tất cả',
    'collapseAll': 'Thu gọn tất cả',
    'copy': 'Sao chép',
    'copyWithHeaders': 'Sao chép kèm tiêu đề',
    'paste': 'Dán',
    'export': 'Xuất dữ liệu',
    'csvExport': 'Xuất CSV',
    'excelExport': 'Xuất Excel',
    # Sắp xếp / tiêu đề cột
    'sortAscending': 'Sắp xếp tăng dần',
    'sortDescending': 'Sắp xếp giảm dần',
    'sortUnSort': 'Bỏ sắp xếp',
    # Trạng thái chung
    'loadingOoo': 'Đang tải...',
    'noRowsToShow': 'Không có dữ liệu',
    'page': 'Trang',
    'to': 'đến',
    'of': 'trong',
    'next': 'Tiếp',
    'last': 'Cuối',
    'first': 'Đầu',
    'previous': 'Trước',
    'pageSize': 'Cỡ trang',
}

# --- TÔ MÀU XANH ĐẬM CHO HÀNG TIÊU ĐỀ CỘT CỦA BẢNG - dùng custom_css của AgGrid (khác với <style> CSS thường của
# trang, vì bảng AgGrid render trong khung riêng, CSS trang ngoài không chắc chạm tới được) - áp dụng chung cho
# MỌI bảng trong toàn bộ app (tất cả các sheet) qua show_filterable_table. ---
AGGRID_CUSTOM_CSS = {
    ".ag-header": {"background-color": "#1d4ed8 !important", "border-bottom": "none !important"},
    ".ag-header-row": {"color": "#ffffff !important"},
    ".ag-header-cell": {
        "color": "#ffffff !important",
        "border-right": "1px solid rgba(255,255,255,0.25) !important",
    },
    ".ag-header-cell-label": {"color": "#ffffff !important"},
    ".ag-header-cell-text": {"color": "#ffffff !important", "font-weight": "700 !important"},
    ".ag-header-group-cell-label": {"color": "#ffffff !important", "font-weight": "700 !important"},
    ".ag-header-cell *": {"color": "#ffffff !important", "font-weight": "700 !important"},
    ".ag-icon": {"color": "#ffffff !important"},
    ".ag-sort-ascending-icon, .ag-sort-descending-icon, .ag-sort-none-icon": {"color": "#ffffff !important"},
    # Ngăn cách RÕ giữa các ô/hàng - viền mờ quanh từng ô dữ liệu.
    ".ag-cell": {"border-right": "1px solid #d8dee8 !important", "border-bottom": "1px solid #eef1f6 !important"},
    ".ag-row": {"border-bottom": "1px solid #e5e9f0 !important"},
}

def show_filterable_table(df, key, numeric_cols=None, negative_cols=None,
                           shortfall_target_col=None, shortfall_ref_col=None,
                           row_style_js=None, height=420, checklist_cols=None):
    """Hiển thị bảng bằng AgGrid với bộ lọc kiểu Excel trên TỪNG CỘT (ô lọc nổi ngay dưới tiêu đề + menu lọc
    khi bấm vào cột), thay cho st.dataframe(...style) thông thường - vẫn giữ định dạng số hàng nghìn và tô đỏ
    số âm/dòng đặc biệt tương đương các hàm highlight_* cũ, chỉ chuyển từ pandas Styler (CSS) sang AgGrid (JS).
    numeric_cols: cột số cần định dạng phân cách hàng nghìn.
    negative_cols: cột mà giá trị ÂM của CHÍNH NÓ sẽ tô đỏ đậm.
    shortfall_target_col/shortfall_ref_col: tô đỏ đậm cột shortfall_target_col khi cột shortfall_ref_col
        CÙNG DÒNG < 0 (vd tô 'Tồn kho phân bổ' đỏ khi 'Thiếu hụt đơn lẻ (Số âm)' của dòng đó < 0).
    row_style_js: chuỗi JsCode tùy chỉnh cho getRowStyle (tô nền cả dòng theo điều kiện riêng của bảng đó).
    checklist_cols: các cột "định danh" (Mã/Tên sản phẩm, Lệnh sản xuất, Mã/Tên NVL, NCC...) hiện 1 ô chọn nhanh
        (st.multiselect) NGAY TRÊN bảng - mặc định để TRỐNG (= chưa chọn gì = tự hiểu là xem tất cả, tránh hiện
        cả trăm thẻ (chip) đầy màn hình như khi mặc định chọn sẵn hết), gõ tìm rồi tích chọn khi cần chỉ xem
        đúng vài sản phẩm/NVL/lệnh cụ thể. Đơn giản hơn nhiều so với menu lọc Chứa/Bằng/... của AgGrid (theo yêu
        cầu người dùng: "chỉ để chọn tất cả hoặc chọn từng cái thôi") - AgGrid Community không có kiểu lọc
        checklist sẵn (đó là tính năng trả phí Enterprise) nên tự làm bằng multiselect của Streamlit rồi lọc df
        trước khi vẽ bảng."""
    df = df.copy()

    checklist_cols = [c for c in (checklist_cols or []) if c in df.columns]
    if checklist_cols:
        with st.container(key=f"{key}_filter_row"):
            filter_cols = st.columns(len(checklist_cols))
            for fc, col in zip(filter_cols, checklist_cols):
                options = sorted(df[col].dropna().astype(str).unique().tolist())
                with fc:
                    chosen = st.multiselect(
                        f"{col} (để trống = tất cả)", options=options, default=[], key=f"{key}_filter_{col}"
                    )
                if chosen:
                    df = df[df[col].astype(str).isin(chosen)]

    gb = GridOptionsBuilder.from_dataframe(df)
    # Bỏ hàng ô lọc nhỏ (floating filter) ngay dưới tiêu đề cột theo yêu cầu người dùng (gây rối mắt) - vẫn giữ
    # menu lọc đầy đủ khi bấm vào tiêu đề cột (biểu tượng phễu lọc) cho những cột không có ô chọn nhanh riêng.
    # wrapHeaderText/autoHeaderHeight: chữ tiêu đề cột tự xuống dòng thay vì cắt "...", xem được hết tên cột mà
    # không cần kéo dãn cột thủ công (theo yêu cầu người dùng).
    # wrapText/autoHeight: nội dung Ô dài (vd tên Lệnh sản xuất) tự xuống dòng trong ô thay vì bị cắt "..." -
    # đây là lưới an toàn để LUÔN đọc được hết nội dung dù autoSizeColumns bên dưới đo chưa chuẩn (AgGrid chỉ
    # đo được các dòng đang hiện trên màn hình, không đo hết được toàn bộ dữ liệu phía dưới chưa cuộn tới).
    gb.configure_default_column(
        filter=True, sortable=True, resizable=True, floatingFilter=False,
        wrapHeaderText=True, autoHeaderHeight=True, wrapText=True, autoHeight=True,
    )

    # Cột định danh (Mã/Tên sản phẩm, NVL, Lệnh sản xuất...) đã có ô chọn nhanh riêng ở trên rồi - tắt hẳn bộ lọc
    # mặc định của AgGrid trên CHÍNH cột đó để khỏi hiện nhầm menu so sánh số (Bằng/Lớn hơn...) cho cột mã/tên.
    for col in checklist_cols:
        gb.configure_column(col, filter=False, floatingFilter=False)

    for col in (numeric_cols or []):
        if col in df.columns:
            gb.configure_column(col, type=["numericColumn"], valueFormatter=_AGGRID_NUMBER_FORMATTER)

    for col in (negative_cols or []):
        if col in df.columns:
            gb.configure_column(col, cellStyle=JsCode("""
                function(params) {
                    if (params.value !== null && params.value !== undefined && Number(params.value) < 0) {
                        return {color: 'red', fontWeight: 'bold'};
                    }
                    return null;
                }
            """))

    if shortfall_target_col and shortfall_ref_col and shortfall_target_col in df.columns and shortfall_ref_col in df.columns:
        gb.configure_column(shortfall_target_col, cellStyle=JsCode(
            "function(params) {"
            f"  var ref = params.data ? params.data['{shortfall_ref_col}'] : null;"
            "   if (ref !== null && ref !== undefined && Number(ref) < 0) {"
            "       return {color: 'red', fontWeight: 'bold'};"
            "   }"
            "   return null;"
            "}"
        ))

    # Cột "Nhóm ưu tiên" lưu chuỗi gốc dài ("1 - Đơn hàng thật (không phải T-)"/"2 - T- (không dự trữ)"/
    # "3 - Dự trữ") để sort/tô màu dòng đỏ hoạt động đúng - CHỈ đổi CHỮ HIỂN THỊ cho gọn (rút thành "Đơn hàng"/
    # "Dự trữ" theo yêu cầu người dùng) qua valueFormatter, không đổi giá trị gốc trong dữ liệu.
    if 'Nhóm ưu tiên' in df.columns:
        gb.configure_column('Nhóm ưu tiên', valueFormatter=JsCode("""
            function(params) {
                if (params.value && params.value.indexOf('Dự trữ') !== -1) { return 'Dự trữ'; }
                if (params.value) { return 'Đơn hàng'; }
                return params.value;
            }
        """))

    grid_options = gb.build()
    if row_style_js is not None:
        grid_options['getRowStyle'] = row_style_js
    grid_options['localeText'] = AGGRID_LOCALE_VI
    # Tự co giãn độ rộng từng cột vừa khít nội dung (không quá rộng như mặc định) ngay khi bảng vừa hiện dữ liệu
    # - theo yêu cầu người dùng, thay vì để mỗi cột chiếm 1 khoảng cố định bất kể nội dung dài/ngắn.
    grid_options['onFirstDataRendered'] = JsCode("""
        function(params) {
            var allColumnIds = [];
            params.columnApi.getColumns().forEach(function(column) {
                allColumnIds.push(column.getId());
            });
            params.columnApi.autoSizeColumns(allColumnIds, false);
        }
    """)

    # Nút "Phóng to" - mở lại đúng bảng này trong 1 cửa sổ lớn (st.dialog), thay cho nút toàn màn hình có sẵn
    # của st.dataframe cũ đã mất khi chuyển sang AgGrid.
    _, btn_col = st.columns([9, 1])
    with btn_col:
        if st.button("⛶ Phóng to", key=f"{key}_fs_btn", use_container_width=True):
            _show_table_fullscreen(df, grid_options, f"{key}_fs_grid")

    AgGrid(
        df, gridOptions=grid_options, height=height, theme='alpine', key=key,
        allow_unsafe_jscode=True, fit_columns_on_grid_load=False,
        update_mode=GridUpdateMode.NO_UPDATE, custom_css=AGGRID_CUSTOM_CSS,
    )

@st.dialog("📄 Xem toàn màn hình", width="large")
def _show_table_fullscreen(df, grid_options, dialog_key):
    AgGrid(
        df, gridOptions=grid_options, height=720, theme='alpine', key=dialog_key,
        allow_unsafe_jscode=True, fit_columns_on_grid_load=False,
        update_mode=GridUpdateMode.NO_UPDATE, custom_css=AGGRID_CUSTOM_CSS,
    )

# --- PHÂN LOẠI NVL THEO ĐẦU MÃ (dùng chung: 2,3 = Nguyên liệu | 4 = Bao bì cấp 1 | 5 = Bao bì cấp 2) ---
NGAY_VE_COLS = ['Ngày về nguyên liệu', 'Ngày về bao bì cấp 1', 'Ngày về bao bì cấp 2']

# Vài mã đầu 5 thực ra là chai/can đựng trực tiếp sản phẩm (bao bì cấp 1 theo quy ước) chứ không phải bao bì
# cấp 2 - xếp ngoại lệ theo yêu cầu người dùng (vd "Can nhựa trắng 5L", "Chai PET nâu 500ml"...).
BBC1_EXCEPTION_CODES_DAU5 = {'501502', '501670', '501672', '501673'}

def classify_nvl_type(ma_nvl):
    ma = str(ma_nvl).strip()
    if not ma:
        return None
    if ma in BBC1_EXCEPTION_CODES_DAU5:
        return 'Ngày về bao bì cấp 1'
    first_char = ma[0]
    if first_char in ('2', '3'):
        return 'Ngày về nguyên liệu'
    if first_char == '4':
        return 'Ngày về bao bì cấp 1'
    if first_char == '5':
        return 'Ngày về bao bì cấp 2'
    return None

# --- SẮP XẾP DANH SÁCH MÃ VẬT TƯ THEO ĐÚNG NHÓM: NGUYÊN LIỆU TRƯỚC, RỒI BAO BÌ CẤP 1, RỒI BAO BÌ CẤP 2 ---
_NGAY_VE_CATEGORY_RANK = {'Ngày về nguyên liệu': 0, 'Ngày về bao bì cấp 1': 1, 'Ngày về bao bì cấp 2': 2}

def sort_codes_by_category(codes):
    return sorted(codes, key=lambda ma: (_NGAY_VE_CATEGORY_RANK.get(classify_nvl_type(ma), 3), str(ma)))

# --- DUNG SAI RIÊNG CHO BAO BÌ CẤP 2: hụt trong phạm vi 2% nhu cầu vẫn coi là ĐỦ (không tính thiếu) ---
# Theo yêu cầu người dùng: bao bì cấp 2 (mã đầu '5') sai số đóng gói nhỏ (<=2%) không nên chặn cả lệnh/sản phẩm.
BBC2_SHORTAGE_TOLERANCE = 0.02

def is_within_bbc2_tolerance(nvl_id, allocated, demand):
    """True nếu đây là vật tư Bao bì cấp 2 và phân bổ đạt tối thiểu (1 - dung sai) x nhu cầu -> coi là ĐỦ."""
    if demand is None or demand <= 0:
        return False
    return classify_nvl_type(str(nvl_id)) == 'Ngày về bao bì cấp 2' and allocated >= demand * (1 - BBC2_SHORTAGE_TOLERANCE)
    return None

def max_ngay_ve_neu_du(s):
    """Chỉ trả về ngày về khi ĐẦY ĐỦ tất cả các mã trong nhóm đã có ngày về; nếu còn mã nào chưa rõ ngày
    thì trả về rỗng (NaT) để không hiện sai ngày (mã còn thiếu thông tin mới thực sự là mã về muộn nhất)."""
    return pd.NaT if s.isna().any() else s.max()

def parse_ngay_ve_report_value(val):
    """Chuẩn hoá 1 ô cột 'Ngày về' đọc TRỰC TIẾP từ file báo cáo cân đối vật tư — cột này do người dùng tự ghi tay
    nên lẫn lộn nhiều kiểu: giờ mặc định 00:00:00 (Excel time, chưa có ngày về thật), ngày/giờ thật, hoặc ghi chú
    tự do (vd 'sẵn', 'đã về 230kg', 'm6/07'). Trả về (ngay_ve: Timestamp hoặc NaT, ghi_chu: chuỗi gốc nếu không
    phải ngày hợp lệ, ngược lại None)."""
    if pd.isna(val):
        return pd.NaT, None
    type_name = type(val).__name__
    if type_name == 'time':
        return pd.NaT, None
    if type_name in ('datetime', 'Timestamp', 'date'):
        try:
            return pd.Timestamp(val), None
        except Exception:
            return pd.NaT, str(val)
    s = str(val).strip()
    if s == '' or s.lower() == 'nan':
        return pd.NaT, None
    # Chỉ tin cậy parse thành ngày đầy đủ khi chuỗi gốc có ghi RÕ năm 4 chữ số (vd "01/07/2026").
    # Nếu chỉ ghi ngày/tháng (vd "8/07", "m6/07") thì pandas sẽ tự bịa năm 0001 -> sai lệch, nên giữ
    # nguyên làm ghi chú tự do để người dùng tự hiểu theo năm hiện tại thay vì hiện 1 ngày sai hoàn toàn.
    if re.search(r'\b(19|20)\d{2}\b', s):
        parsed = pd.to_datetime(s, dayfirst=True, errors='coerce')
        if pd.notna(parsed):
            return parsed, None
    return pd.NaT, s

def extract_day_month_from_note(note_text, year=None):
    """Trích ngày/tháng từ ghi chú viết tay dạng 'm6/07', '20-21/07', 'm9-10/07': số TRƯỚC dấu '/' là NGÀY (có
    thể là 1 khoảng vd '20-21', lấy ngày LỚN NHẤT trong khoảng vì cần mốc CHẬM NHẤT), số SAU dấu '/' là THÁNG.
    Giả định năm hiện tại (hoặc `year` truyền vào) vì ghi chú không ghi năm. Trả về Timestamp nếu khớp được,
    ngược lại None (ghi chú không phải dạng ngày/tháng, vd 'sẵn'/'đã về 230kg' -> theo yêu cầu người dùng,
    KHÔNG coi các ghi chú kiểu "đã có sẵn" này là thông tin ngày về hợp lệ để so sánh)."""
    if year is None:
        year = pd.Timestamp.now().year
    s = str(note_text).strip().lower()
    m = re.match(r'^[a-z]*\s*(\d+)(?:-(\d+))?\s*/\s*(\d+)$', s)
    if not m:
        return None
    day = max(int(m.group(1)), int(m.group(2)) if m.group(2) else int(m.group(1)))
    month = int(m.group(3))
    try:
        return pd.Timestamp(year=year, month=month, day=day)
    except ValueError:
        return None

def resolve_category_ngay_ve_group(g):
    """Tìm ngày về CHẬM NHẤT trong số TẤT CẢ vật tư cùng loại (NL/BBC1/BBC2) đang thiếu của 1 Lệnh sản xuất.
    g có 2 cột 'Ngày về' (Timestamp/NaT, ngày thật) và 'Ghi chú' (chuỗi tự do/None) cho từng vật tư trong nhóm.
    - Vật tư có ngày thật -> dùng thẳng.
    - Vật tư chỉ có ghi chú dạng ngày/tháng (vd 'm6/07', '20-21/07') -> suy ra ngày (giả định năm hiện tại) để
      so sánh chung với ngày thật.
    - Vật tư có ghi chú KHÔNG phải dạng ngày/tháng (vd 'sẵn', 'đã về 230kg') HOẶC không có ngày/ghi chú gì cả
      -> coi như CHƯA CÓ thông tin ngày về hợp lệ, cả nhóm trả None (hiện 'Chưa có ngày về')."""
    comparable_dates = []
    for d, n in zip(g['Ngày về'], g['Ghi chú']):
        if pd.notna(d):
            comparable_dates.append(d)
            continue
        inferred = extract_day_month_from_note(n) if pd.notna(n) else None
        if inferred is None:
            return None
        comparable_dates.append(inferred)
    if not comparable_dates:
        return None
    return max(comparable_dates).strftime('%d/%m/%Y')

def resolve_ngay_ve_display(ngay_ve_value, ghi_chu_value=None):
    """Định dạng 1 giá trị Ngày về (Timestamp/NaT) kèm ghi chú dự phòng thành chuỗi hiển thị dd/mm/yyyy;
    nếu không có ngày hợp lệ thì trả về ghi chú gốc (vd 'sẵn', 'm6/07'); nếu không có gì thì trả về '—'.
    Dùng pd.notna() thay vì so sánh 'not in (None, "")' vì None có thể bị pandas .agg() âm thầm đổi thành
    NaN thật (gặp lại đúng lỗi astype(str)-trên-NaN đã biết ở phiên bản pandas này)."""
    if pd.notna(ngay_ve_value):
        try:
            return pd.Timestamp(ngay_ve_value).strftime('%d/%m/%Y')
        except Exception:
            pass
    if pd.notna(ghi_chu_value) and str(ghi_chu_value).strip() != '':
        return ghi_chu_value
    return '—'

# --- XUẤT PO (ĐƠN ĐẶT HÀNG MUA) THEO TỪNG NHÀ CUNG CẤP, DÙNG ĐÚNG MẪU FILE NGƯỜI DÙNG TẢI LÊN ---
# Mẫu PO có cấu trúc cố định: dòng 5=Nhà cung cấp (giá trị ở F5, Ngày ở Q5), dòng 7=Điện thoại (giá trị F7,
# Số ở Q7), dòng 11=tiêu đề bảng, dòng 12=dòng dữ liệu đầu tiên (mẫu để nhân bản), các dòng ngay dưới đó là
# tổng tiền/chữ ký. Mỗi vùng cột 1 mặt hàng đã được merge sẵn theo PO_ITEM_COL_SPANS.
PO_FIRST_DATA_ROW = 12
PO_ITEM_COL_SPANS = [(1, 3), (4, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 17)]  # Stt,Mã hàng,Mặt hàng,Đvt,SL,Đơn giá,Thành tiền

def _insert_rows_and_shift_merges(ws, idx, amount):
    """ws.insert_rows() của openpyxl KHÔNG tự dịch các vùng merge có sẵn (giới hạn đã biết của thư viện) - nếu
    không tự xử lý, các merge của phần tổng tiền/chữ ký phía dưới sẽ bị lệch khỏi đúng nội dung của nó. Cách xử
    lý: tháo hết các merge từ dòng idx trở xuống, chèn dòng trống, rồi tạo lại đúng các merge đó ở vị trí đã dịch
    xuống `amount` dòng."""
    to_shift = [(m.min_row, m.min_col, m.max_row, m.max_col) for m in list(ws.merged_cells.ranges) if m.min_row >= idx]
    for (min_row, min_col, max_row, max_col) in to_shift:
        ws.unmerge_cells(start_row=min_row, start_column=min_col, end_row=max_row, end_column=max_col)
    ws.insert_rows(idx, amount=amount)
    for (min_row, min_col, max_row, max_col) in to_shift:
        ws.merge_cells(start_row=min_row + amount, start_column=min_col, end_row=max_row + amount, end_column=max_col)

_VN_DIGITS = ['không', 'một', 'hai', 'ba', 'bốn', 'năm', 'sáu', 'bảy', 'tám', 'chín']

def _read_three_digits_vn(n, force_full):
    """Đọc 1 nhóm 3 chữ số (0-999) ra chữ. force_full: True nếu nhóm này KHÔNG phải nhóm cao nhất (có nhóm phía
    trước) - khi đó dù hàng trăm = 0 vẫn phải đọc "không trăm" để nối tự nhiên giữa các nhóm nghìn/triệu/tỷ."""
    tram, du = divmod(n, 100)
    chuc, don_vi = divmod(du, 10)
    parts = []
    if tram > 0 or force_full:
        parts.append(f"{_VN_DIGITS[tram]} trăm")
    if chuc == 0:
        if don_vi > 0:
            if tram > 0 or force_full:
                parts.append("linh")
            parts.append(_VN_DIGITS[don_vi])
    elif chuc == 1:
        parts.append("mười")
        if don_vi == 1:
            parts.append("một")
        elif don_vi == 5:
            parts.append("lăm")
        elif don_vi > 0:
            parts.append(_VN_DIGITS[don_vi])
    else:
        parts.append(f"{_VN_DIGITS[chuc]} mươi")
        if don_vi == 1:
            parts.append("mốt")
        elif don_vi == 5:
            parts.append("lăm")
        elif don_vi > 0:
            parts.append(_VN_DIGITS[don_vi])
    return " ".join(parts)

def number_to_vietnamese_currency_words(amount):
    """Đọc 1 số tiền VND ra chữ đầy đủ, vd 1234567 -> 'Một triệu hai trăm ba mươi tư nghìn năm trăm sáu mươi
    bảy đồng chẵn'. Làm tròn về số nguyên đồng gần nhất trước khi đọc."""
    n = int(round(amount))
    if n == 0:
        return "Không đồng chẵn"
    am = n < 0
    n = abs(n)
    groups = []
    while n > 0:
        groups.append(n % 1000)
        n //= 1000
    unit_names = ['', 'nghìn', 'triệu', 'tỷ', 'nghìn tỷ', 'triệu tỷ']
    parts = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        force_full = any(groups[j] > 0 for j in range(i + 1, len(groups)))
        text = _read_three_digits_vn(g, force_full)
        unit = unit_names[i] if i < len(unit_names) else ''
        parts.append(f"{text} {unit}".strip())
    result = " ".join(parts)
    result = result[0].upper() + result[1:]
    if am:
        result = "Âm " + result[0].lower() + result[1:]
    return f"{result} đồng chẵn"

def fill_po_sheet(ws, ncc_ma, ncc_ten, items, ngay_po, mst='', dia_chi='', so_po=''):
    """Điền 1 sheet PO (nhân bản từ mẫu) cho đúng 1 nhà cung cấp.
    items: list[dict] mỗi dict có 'ma','ten','sl','don_gia'(hoặc None),'vat'(tỷ lệ 0-1 hoặc None),'leadtime'(số
    ngày hoặc None). ngay_po: pd.Timestamp ngày ra PO.
    Tự tính Thành tiền từng dòng (nếu có Đơn giá), Cộng tiền trước thuế/Tiền thuế GTGT/Tổng tiền thanh toán (VAT
    tính riêng theo TỪNG dòng rồi cộng lại - phòng trường hợp các vật tư của cùng NCC có % VAT khác nhau), Số
    tiền bằng chữ, và Thời gian giao hàng = ngày ra PO + leadtime LỚN NHẤT trong số các vật tư của PO (đảm bảo
    ngày giao là khi TẤT CẢ mặt hàng trong PO đã về đủ)."""
    from copy import copy
    ws['F5'] = f"{ncc_ma} - {ncc_ten}" if ncc_ma else ncc_ten
    ws['Q5'] = ngay_po.strftime('%d/%m/%Y')
    ws['Q7'] = so_po
    if mst:
        ws['F8'] = mst
    if dia_chi:
        ws['F6'] = dia_chi

    n = len(items)
    if n > 1:
        _insert_rows_and_shift_merges(ws, PO_FIRST_DATA_ROW + 1, n - 1)
        for i in range(1, n):
            new_row = PO_FIRST_DATA_ROW + i
            for (c1, c2) in PO_ITEM_COL_SPANS:
                ws.merge_cells(start_row=new_row, start_column=c1, end_row=new_row, end_column=c2)
            for c in range(1, 18):
                src_cell = ws.cell(row=PO_FIRST_DATA_ROW, column=c)
                dst_cell = ws.cell(row=new_row, column=c)
                dst_cell.font = copy(src_cell.font)
                dst_cell.border = copy(src_cell.border)
                dst_cell.fill = copy(src_cell.fill)
                dst_cell.alignment = copy(src_cell.alignment)
                dst_cell.number_format = src_cell.number_format

    shift = max(n - 1, 0)
    tong_truoc_thue = 0.0
    tong_vat = 0.0
    leadtimes = []
    for i, item in enumerate(items):
        r = PO_FIRST_DATA_ROW + i
        don_gia = item.get('don_gia')
        thanh_tien = item['sl'] * don_gia if don_gia is not None and pd.notna(don_gia) else None
        ws.cell(row=r, column=1, value=i + 1)
        ws.cell(row=r, column=4, value=item['ma'])
        ws.cell(row=r, column=7, value=item['ten'])
        ws.cell(row=r, column=11, value=item['sl'])
        if don_gia is not None and pd.notna(don_gia):
            ws.cell(row=r, column=13, value=don_gia)
        if thanh_tien is not None:
            ws.cell(row=r, column=15, value=thanh_tien)
            tong_truoc_thue += thanh_tien
            vat_rate = item.get('vat')
            if vat_rate is not None and pd.notna(vat_rate):
                tong_vat += thanh_tien * vat_rate
        lt = item.get('leadtime')
        if lt is not None and pd.notna(lt):
            leadtimes.append(lt)

    if tong_truoc_thue > 0 or tong_vat > 0:
        ws.cell(row=13 + shift, column=16, value=tong_truoc_thue)
        ws.cell(row=14 + shift, column=16, value=tong_vat)
        tong_thanh_toan = tong_truoc_thue + tong_vat
        ws.cell(row=15 + shift, column=16, value=tong_thanh_toan)
        ws.cell(row=18 + shift, column=8, value=number_to_vietnamese_currency_words(tong_thanh_toan))

    if leadtimes:
        ngay_giao = ngay_po + pd.Timedelta(days=max(leadtimes))
        ws.cell(row=20 + shift, column=8, value=f"Dự kiến {ngay_giao.strftime('%d/%m/%Y')} (leadtime tối đa {int(max(leadtimes))} ngày)")

def generate_po_workbook(template_bytes, df_thieu_ncc):
    """Tạo 1 workbook, mỗi sheet là 1 PO cho đúng 1 Nhà cung cấp (chỉ những mã đã ghép được Mã NCC), các vật tư
    thiếu của CÙNG 1 NCC được gom liền kề nhau trong CÙNG 1 sheet/PO đó. Trả về (buffer, số PO đã tạo)."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(template_bytes))
    template_sheet_name = wb.sheetnames[0]
    template_ws = wb[template_sheet_name]
    ngay_po = pd.Timestamp.now()

    used_titles = set()
    so_created = 0
    for ncc_ma, group in df_thieu_ncc.dropna(subset=['Mã NCC']).groupby('Mã NCC', sort=False):
        ncc_ten = group['Tên NCC'].iloc[0]
        mst = next((x for x in group['MST'] if pd.notna(x) and str(x).strip() != ''), '')
        dia_chi = next((x for x in group['Địa chỉ NCC'] if pd.notna(x) and str(x).strip() != ''), '')
        items = [
            {
                'ma': row['Mã NVL'], 'ten': row['Tên Nguyên Vật Liệu'], 'sl': row['Số lượng thiếu (đơn hàng thật)'],
                'don_gia': row['Đơn giá'], 'vat': row['VAT'], 'leadtime': row['Leadtime'],
            }
            for _, row in group.iterrows()
        ]
        ws = wb.copy_worksheet(template_ws)
        title = str(ncc_ma)[:31]
        base_title = title
        n = 2
        while title in used_titles:
            suffix = f"_{n}"
            title = base_title[:31 - len(suffix)] + suffix
            n += 1
        used_titles.add(title)
        ws.title = title
        fill_po_sheet(ws, ncc_ma, ncc_ten, items, ngay_po, mst=mst, dia_chi=dia_chi)
        so_created += 1

    del wb[template_sheet_name]
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer, so_created

# --- DÒ CỘT THEO NỘI DUNG DỮ LIỆU (dự phòng khi tiêu đề bị hỏng font/mất dấu) ---
NUMERIC_CONTENT_TYPES = {'code', 'decimal'}

def parse_vn_number(value):
    """Ép một giá trị số kiểu Việt Nam (dấu , là thập phân, dấu . là phân cách nghìn, vd '18.500,000' hay '137,00550')
    về float. pd.to_numeric mặc định không hiểu định dạng này nên sẽ trả NaN/0 sai — hàm này xử lý đúng.
    Trả về None nếu không parse được."""
    if pd.isna(value):
        return None
    s = str(value).strip().replace(' ', '')
    if s == '':
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None

def parse_vn_numeric_series(series):
    return series.apply(parse_vn_number)

def clean_key_series(series):
    """Chuẩn hoá một cột mã (KEY_NVL/KEY_SAN_PHAM) về chuỗi viết thường, cắt khoảng trắng, bỏ đuôi '.0'.
    Dùng .where(...).astype(str) thay vì chỉ .astype(str): ở một số phiên bản pandas (vd 3.x), gọi thẳng
    .astype(str) trên NaN thật KHÔNG chuyển nó thành chuỗi 'nan' mà giữ nguyên là float NaN, khiến các điều
    kiện lọc dạng chuỗi '!= nan' phía sau bị lọt (dòng cha/dòng trống lẫn vào dòng dữ liệu thật)."""
    s = series.where(series.notna(), '').astype(str).str.strip().str.lower()
    return s.str.replace(r'\.0$', '', regex=True)

def classify_column_content(series, sample_size=300):
    """Phân loại nội dung một cột: 'text' (chữ), 'code' (số nguyên/mã), 'decimal' (số thập phân kiểu VN vd 137,00550), 'empty'."""
    sample = series.dropna().astype(str).str.strip()
    sample = sample[sample != '']
    if len(sample) == 0:
        return 'empty'
    sample = sample.head(sample_size)

    numeric_flags = sample.apply(lambda s: parse_vn_number(s) is not None)
    numeric_ratio = numeric_flags.mean()
    if numeric_ratio < 0.8:
        return 'text'
    decimal_ratio = sample[numeric_flags].str.contains(',').mean()
    return 'decimal' if decimal_ratio > 0.3 else 'code'

def smart_detect_columns(df, role_specs, file_label, column_detection_log):
    """Dò cột cho một danh sách vai trò (role_specs), theo đúng thứ tự xuất hiện hợp lý trong file
    (vai trò 'cha' khai báo trước vai trò 'con', vd Mã sản phẩm -> Mã nguyên vật liệu).
    Bước 1: khớp từ khóa trong tên cột (đáng tin cậy nhất).
    Bước 2: với vai trò chưa khớp, chọn cột CHƯA DÙNG đầu tiên (theo đúng thứ tự cột trong file)
            có kiểu nội dung (chữ/số nguyên/số thập phân) phù hợp — không phụ thuộc tiêu đề bị hỏng dấu.
    Bước 3: chốt chặn cuối, dùng vị trí mặc định (default_idx) như cách cũ nếu vẫn chưa có.
    role_specs: list[{'label', 'keywords', 'expected_type', 'default_idx', 'hidden'(tùy chọn)}]
    """
    result = {}
    matched_by_keyword = {}
    claimed = set()
    pending = []

    for spec in role_specs:
        col, matched = find_column_by_keywords(df, spec['keywords'], None)
        if matched:
            result[spec['label']] = col
            matched_by_keyword[spec['label']] = True
            claimed.add(col)
        else:
            pending.append(spec)

    content_types = {c: classify_column_content(df[c]) for c in df.columns}
    for spec in pending:
        expected = spec.get('expected_type')
        chosen = None
        if expected:
            for c in df.columns:
                if c in claimed:
                    continue
                ctype = content_types.get(c)
                if ctype == expected or (expected in NUMERIC_CONTENT_TYPES and ctype in NUMERIC_CONTENT_TYPES):
                    chosen = c
                    break
        if chosen is None:
            default_idx = spec.get('default_idx')
            if default_idx is not None and 0 <= default_idx < len(df.columns):
                candidate = df.columns[default_idx]
                if candidate not in claimed:
                    chosen = candidate
        if chosen is not None:
            claimed.add(chosen)
        result[spec['label']] = chosen
        matched_by_keyword[spec['label']] = False

    for spec in role_specs:
        if spec.get('hidden'):
            continue
        col = result.get(spec['label'])
        if col is None:
            cach = '—'
        elif matched_by_keyword.get(spec['label']):
            cach = 'Khớp từ khóa'
        else:
            cach = 'Đoán theo nội dung cột'
        column_detection_log.append({
            'File': file_label,
            'Vai trò': spec['label'],
            'Cột nhận diện': col if col is not None else '⚠️ Không tìm thấy',
            'Cách nhận diện': cach
        })
    return result


# ----------------- 2 KHU VỰC CHÍNH: TÁCH RIÊNG "TẢI 3 FILE" VÀ "BÁO CÁO CÂN ĐỐI VẬT TƯ", ĐIỀU HƯỚNG QUA MENU
# DỌC BÊN TRÁI (sidebar, tô màu xanh) thay vì tab ngang - theo ảnh mẫu người dùng cung cấp -----------------
MAIN_SECTION_A = "📁 Dữ Liệu Đầu Vào (BOM / Đơn Hàng / Tồn Kho)"
MAIN_SECTION_B = "📊 Báo Cáo Cân Đối Vật Tư"
with st.sidebar:
    st.divider()
    main_section = st.radio(
        "Khu vực chính", [MAIN_SECTION_A, MAIN_SECTION_B], label_visibility="collapsed", key="main_section_nav"
    )

if main_section == MAIN_SECTION_A:
    # ----------------- GIAO DIỆN TẢI FILE ĐẦU VÀO (dạng thẻ: tiêu đề + khung tải + dòng trạng thái) -----------------
    # Bỏ tiêu đề "1. Tải dữ liệu đầu vào" to (đã có tên tab "📁 Tải 3 File Riêng..." rồi, lặp lại thừa).
    # Chỉ chủ tài khoản (role "admin" trong Secrets) mới được tải/đổi file - người được share (role "viewer") chỉ xem.
    if not IS_ADMIN:
        st.info("🔒 Tài khoản của bạn chỉ có quyền xem, không tải file được ở đây.")
        file_bom = file_don = file_ton = None
    else:
        col1, col2, col3 = st.columns(3)

        with col1:
            with st.container(border=True):
                st.markdown("**📋 Định mức (BOM)**")
                file_bom = st.file_uploader("Chọn file", type=['csv', 'xlsx'], key="bom", label_visibility="collapsed")
                st.caption(f"✅ Đang dùng: {file_bom.name}" if file_bom else "⬜ Chưa tải file")
        with col2:
            with st.container(border=True):
                st.markdown("**🧾 Số lượng Đơn đặt hàng**")
                file_don = st.file_uploader("Chọn file", type=['csv', 'xlsx'], key="don", label_visibility="collapsed")
                st.caption(f"✅ Đang dùng: {file_don.name}" if file_don else "⬜ Chưa tải file")
        with col3:
            with st.container(border=True):
                st.markdown("**📦 Tồn kho thực tế**")
                file_ton = st.file_uploader("Chọn file", type=['csv', 'xlsx'], key="ton", label_visibility="collapsed")
                st.caption(f"✅ Đang dùng: {file_ton.name}" if file_ton else "⬜ Chưa tải file")


# --- NẠP DANH SÁCH MÃ TỪ FILE (dùng chung cho file Ưu tiên HOT và file NVL cần chia theo tỷ lệ) ---
def load_code_list_from_file(uploaded_file, keywords):
    if uploaded_file is None:
        return set()
    df_raw = load_uploaded_file(uploaded_file)
    if df_raw is None:
        return set()
    df_raw = df_raw[[c for c in df_raw.columns if 'Unnamed' not in str(c)]]
    col_ma, _ = find_column_by_keywords(df_raw, keywords, 0)
    if col_ma is None:
        return set()
    codes = clean_key_series(df_raw[col_ma])
    codes = codes[codes != '']
    return set(codes.tolist())

# --- NẠP DỮ LIỆU NGÀY VỀ (Mã NVL -> Ngày về muộn nhất theo mã, tùy chọn, tải ở bước 3 sau khi có kết quả thiếu hụt) ---
def load_ngay_ve_map(uploaded_file):
    if uploaded_file is None:
        return {}
    df_raw = load_uploaded_file(uploaded_file)
    if df_raw is None:
        return {}
    df_raw = df_raw[[c for c in df_raw.columns if 'Unnamed' not in str(c)]]
    col_ma, _ = find_column_by_keywords(df_raw, ['mã nguyên vật liệu', 'mã nvl', 'mã vật tư', 'item code', 'code'], 0)
    col_ngay, _ = find_column_by_keywords(df_raw, ['ngày về', 'ngày nhập', 'ngày nhận', 'eta', 'arrival'], 1)
    if col_ma is None or col_ngay is None:
        return {}
    df_map = df_raw[[col_ma, col_ngay]].copy()
    df_map.columns = ['KEY_NVL', 'Ngày về']
    df_map['KEY_NVL'] = df_map['KEY_NVL'].astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True)
    df_map['Ngày về'] = pd.to_datetime(df_map['Ngày về'], dayfirst=True, errors='coerce')
    df_map = df_map.dropna(subset=['Ngày về']).drop_duplicates(subset=['KEY_NVL'], keep='last')
    return df_map.set_index('KEY_NVL')['Ngày về'].to_dict()

# --- MỨC ƯU TIÊN PHÂN BỔ THEO TÊN LỆNH SẢN XUẤT (dùng riêng cho luồng Báo cáo Cân đối Vật tư) ---
# Tầng 1 (mức 2, cao nhất): Lệnh KHÔNG bắt đầu bằng "T-" -> đơn hàng thật, phân bổ trước.
# Tầng 2 (mức 1): Lệnh bắt đầu bằng "T-" nhưng KHÔNG phải hàng dự trữ -> phân bổ đủ 100% sau khi Tầng 1 xong.
# Tầng 3 (mức 0, thấp nhất): Lệnh LÀ HÀNG DỰ TRỮ -> luôn xếp cuối cùng, bất kể có bắt đầu bằng "T-" hay không;
# chỉ nhận phần tồn kho còn lại SAU KHI đã phân bổ xong cho mọi lệnh khác (kiểm tra "dự trữ" trước để không bị
# lệnh không có "T-" nhưng lại là dự trữ lọt nhầm lên Tầng 1).
def classify_lsx_priority(lsx_text):
    s = str(lsx_text).strip()
    if 'dự trữ' in s.lower():
        return 0
    if not s.upper().startswith('T-'):
        return 2
    return 1

LSX_PRIORITY_LABELS = {
    2: '1 - Đơn hàng thật (không phải T-)',
    1: '2 - T- (không dự trữ)',
    0: '3 - Dự trữ',
}

# --- TRÍCH SỐ LƯỢNG ĐƠN HÀNG TỪ CHÍNH TÊN LỆNH SẢN XUẤT (báo cáo cân đối vật tư không có cột số lượng
# thành phẩm riêng - công ty ghi số lượng ngay trong tên Lệnh sản xuất, vd "T-tắm gội pipi 3000" -> 3000) ---
def extract_order_qty_from_lsx(lsx_text):
    s = str(lsx_text).strip()
    s_clean = re.sub(r'\s*dự trữ\s*$', '', s, flags=re.IGNORECASE).strip()

    # Tầng 0: có ghi rõ "số lượng <n>" -> tin cậy nhất
    m0 = re.search(r'số\s*lượng\s+(\d[\d\.]*)', s_clean, flags=re.IGNORECASE)
    if m0:
        return int(m0.group(1).replace('.', ''))

    # Tầng 1: số đứng ngay trước "lô" (mã lô), vd "...3000 lô 080626"
    m1 = re.search(r'(\d[\d\.]*)\s+l[oô]\b', s_clean, flags=re.IGNORECASE)
    if m1:
        return int(m1.group(1).replace('.', ''))

    # Số cuối cùng đứng ngay sau "lô"/"lsx" là NGÀY/MÃ LÔ chứ không phải số lượng -> không suy luận bừa
    if re.search(r'\bl[oô]\s+\d+\s*$', s_clean, flags=re.IGNORECASE) or re.search(r'\blsx\s+\d+\s*$', s_clean, flags=re.IGNORECASE):
        return None

    # Tầng 2: số cuối cùng đứng độc lập trong tên (thường là số lượng), vd "T-tắm gội pipi 3000"
    m2 = re.search(r'(\d[\d\.]*)\s*$', s_clean)
    if m2:
        return int(m2.group(1).replace('.', ''))
    return None

def replace_order_qty_in_lsx(lsx_text, new_qty):
    """Thay đúng con số Số lượng đơn hàng trong tên Lệnh sản xuất bằng new_qty, dùng CHÍNH XÁC cùng 3 tầng dò
    tìm như extract_order_qty_from_lsx (để đảm bảo thay đúng chỗ đã dò ra số lượng, không thay nhầm mã lô/ngày).
    Trả về tên gốc không đổi nếu không dò được vị trí số lượng an toàn để thay."""
    s = str(lsx_text).strip()
    m_du_tru = re.search(r'(\s*dự trữ\s*)$', s, flags=re.IGNORECASE)
    suffix = m_du_tru.group(1) if m_du_tru else ''
    s_clean = s[:len(s) - len(suffix)] if suffix else s
    new_qty_str = str(int(new_qty))

    m0 = re.search(r'(số\s*lượng\s+)(\d[\d\.]*)', s_clean, flags=re.IGNORECASE)
    if m0:
        return s_clean[:m0.start(2)] + new_qty_str + s_clean[m0.end(2):] + suffix

    m1 = re.search(r'(\d[\d\.]*)(\s+l[oô]\b)', s_clean, flags=re.IGNORECASE)
    if m1:
        return s_clean[:m1.start(1)] + new_qty_str + s_clean[m1.end(1):] + suffix

    if re.search(r'\bl[oô]\s+\d+\s*$', s_clean, flags=re.IGNORECASE) or re.search(r'\blsx\s+\d+\s*$', s_clean, flags=re.IGNORECASE):
        return s

    m2 = re.search(r'(\d[\d\.]*)\s*$', s_clean)
    if m2:
        return s_clean[:m2.start(1)] + new_qty_str + s_clean[m2.end(1):] + suffix
    return s

# ----------------- LƯU KẾT QUẢ PHÂN BỔ DÙNG CHUNG CHO NHIỀU NGƯỜI XEM (không cần mỗi người tự tải file lại) -----
# Lưu vào 1 file trên đĩa của server đang chạy app - khi nhiều người cùng đăng nhập vào CÙNG 1 app đã deploy (vd
# trên Streamlit Cloud), mọi người dùng chung 1 tiến trình server nên đọc/ghi file này là thấy kết quả của nhau
# ngay, không cần tự tải lại file. Lưu ý: file này sẽ mất nếu app khởi động lại (redeploy/ngủ do không ai dùng
# lâu) - khi đó cần ai đó tải file lên lại 1 lần.
CAN_DOI_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared_cache", "last_can_doi_result.pkl")

def save_can_doi_cache(payload):
    os.makedirs(os.path.dirname(CAN_DOI_CACHE_PATH), exist_ok=True)
    with open(CAN_DOI_CACHE_PATH, "wb") as f:
        pickle.dump(payload, f)

def load_can_doi_cache():
    if not os.path.exists(CAN_DOI_CACHE_PATH):
        return None
    try:
        with open(CAN_DOI_CACHE_PATH, "rb") as f:
            return pickle.load(f)
    except Exception:
        return None


def render_can_doi_results(df_cd_tong_hop, df_cd_display, df_san_xuat_cd, df_thieu_don_hang_ncc,
                            thieu_khong_co_ncc, has_ncc_file, so_du_du_cd):
    """Vẽ 5 tab kết quả + nút xuất Excel/PO - dùng chung cho cả luồng vừa tính xong và luồng xem lại kết quả đã lưu (cache)."""
    # ===== HIỂN THỊ 5 TAB (bôi màu qua AgGrid getRowStyle/cellStyle - xem show_filterable_table) =====
    # ===== TAB 4 - "Vật Tư -> Lệnh Sản Xuất" (giống Tab 2 nhưng gộp nhóm theo TỪNG VẬT TƯ trước, để
    # xem 1 vật tư đang được rót cho những lệnh nào, theo đúng thứ tự ưu tiên đã phân bổ) =====
    TAB4_COLS = [
        'Mã Nguyên Vật Liệu', 'Tên Nguyên Vật Liệu', 'Nhóm ưu tiên', 'Lệnh sản xuất',
        'Số lượng LSX', 'Đã xuất', 'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Tồn kho phân bổ',
        'Thiếu hụt đơn lẻ (Số âm)', 'Số lượng mua', 'Ngày về'
    ]
    df_cd_theo_vattu_chi_tiet = df_cd_display[TAB4_COLS].copy()
    df_cd_theo_vattu_chi_tiet = df_cd_theo_vattu_chi_tiet.sort_values(
        by=['Mã Nguyên Vật Liệu', 'Nhóm ưu tiên', 'Tổng nhu cầu']
    ).reset_index(drop=True)

    # Dòng "tổng tồn" - 1 dòng/vật tư, đặt phía trên các dòng chi tiết theo lệnh, giống cấu trúc file gốc
    # (mỗi vật tư có 1 dòng tổng rồi mới tới các dòng con theo từng Lệnh sản xuất). Số tồn kho tổng của
    # vật tư đặt ở cột "Tồn kho phân bổ" để nổi bật ngay khi nhìn vào, các cột chi tiết-theo-lệnh để trống.
    df_parent_rows = df_cd_tong_hop[['Mã NVL', 'Tên Nguyên Vật Liệu', 'Tổng Tồn Kho Gốc']].rename(
        columns={'Mã NVL': 'Mã Nguyên Vật Liệu', 'Tổng Tồn Kho Gốc': 'Tồn kho phân bổ'}
    ).set_index('Mã Nguyên Vật Liệu')
    for col in ['Số lượng LSX', 'Đã xuất', 'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Thiếu hụt đơn lẻ (Số âm)']:
        df_parent_rows[col] = ''
    df_parent_rows['Nhóm ưu tiên'] = ''
    df_parent_rows['Lệnh sản xuất'] = '(Tổng tồn kho vật tư)'
    # "Số lượng mua"/"Ngày về" là thông tin theo TỪNG VẬT TƯ (không đổi theo lệnh) nên hiện luôn ở dòng
    # tổng, không để trống như các cột chi tiết-theo-lệnh khác.
    df_parent_rows['Số lượng mua'] = df_cd_tong_hop.set_index('Mã NVL')['Số lượng mua']
    df_parent_rows['Ngày về'] = df_cd_tong_hop.set_index('Mã NVL')['Ngày về']

    frames = []
    for ma in df_cd_theo_vattu_chi_tiet['Mã Nguyên Vật Liệu'].unique():
        frames.append(df_parent_rows.loc[[ma]].reset_index()[TAB4_COLS])
        frames.append(df_cd_theo_vattu_chi_tiet[df_cd_theo_vattu_chi_tiet['Mã Nguyên Vật Liệu'] == ma])
    df_cd_theo_vattu = pd.concat(frames, ignore_index=True)

    CD_SHEET_OPTIONS = [
        "📊 Tổng Hợp Vật Tư", "📋 Phân Bổ Chi Tiết", "✅ Kế Hoạch Sản Xuất", "🧪 Vật Tư → Lệnh Sản Xuất",
        "🏭 Thiếu Hàng & NCC"
    ]
    with st.container(key="cd_sheet_pill_nav"):
        cd_sheet_selected = st.radio(
            "Chọn sheet kết quả", CD_SHEET_OPTIONS, horizontal=True,
            label_visibility="collapsed", key="cd_sheet_nav_radio"
        )

    if cd_sheet_selected == CD_SHEET_OPTIONS[0]:
        show_filterable_table(
            df_cd_tong_hop, key="grid_cd1",
            numeric_cols=['Tổng Tồn Kho Gốc', 'Tổng Nhu Cầu Sản Xuất', 'Cân đối kho (Thiếu hụt / Dự trữ)', 'Số lượng mua'],
            negative_cols=['Cân đối kho (Thiếu hụt / Dự trữ)'],
            checklist_cols=['Mã NVL', 'Tên Nguyên Vật Liệu'],
        )

    elif cd_sheet_selected == CD_SHEET_OPTIONS[1]:
        show_filterable_table(
            df_cd_display, key="grid_cd2",
            numeric_cols=['Số lượng LSX', 'Đã xuất', 'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Tồn kho phân bổ', 'Thiếu hụt đơn lẻ (Số âm)', 'Số lượng mua'],
            negative_cols=['Thiếu hụt đơn lẻ (Số âm)'],
            shortfall_target_col='Tồn kho phân bổ', shortfall_ref_col='Thiếu hụt đơn lẻ (Số âm)',
            row_style_js=ROW_STYLE_PRIORITY1_CD_JS,
            checklist_cols=['Lệnh sản xuất', 'Mã Nguyên Vật Liệu'],
        )

    elif cd_sheet_selected == CD_SHEET_OPTIONS[2]:
        show_filterable_table(
            df_san_xuat_cd, key="grid_cd3",
            numeric_cols=['Số lượng đơn hàng', 'Số lượng có thể làm được'],
            row_style_js=ROW_STYLE_PRIORITY1_CD_JS,
            checklist_cols=['Lệnh sản xuất'],
        )

    elif cd_sheet_selected == CD_SHEET_OPTIONS[3]:
        st.markdown("### 🧪 Vật Tư → Lệnh Sản Xuất")
        st.markdown("Cùng dữ liệu với sheet Phân Bổ Chi Tiết, chỉ gộp nhóm lại theo TỪNG VẬT TƯ trước. Mỗi vật tư có 1 dòng nền xám "
                     "**\"(Tổng tồn kho vật tư)\"** hiện tổng tồn kho ở cột Tồn kho phân bổ, sau đó là các dòng chi tiết theo từng Lệnh sản xuất "
                     "sắp xếp theo đúng thứ tự ưu tiên đã phân bổ (nền đỏ = Lệnh đơn hàng thật) để thấy vật tư đó cấp đủ cho lệnh nào, hết hàng từ lệnh nào trở đi.")
        show_filterable_table(
            df_cd_theo_vattu, key="grid_cd4",
            numeric_cols=['Số lượng LSX', 'Đã xuất', 'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Tồn kho phân bổ', 'Thiếu hụt đơn lẻ (Số âm)', 'Số lượng mua'],
            negative_cols=['Thiếu hụt đơn lẻ (Số âm)'],
            shortfall_target_col='Tồn kho phân bổ', shortfall_ref_col='Thiếu hụt đơn lẻ (Số âm)',
            row_style_js=ROW_STYLE_PRIORITY1_PARENT_CD_JS,
            checklist_cols=['Mã Nguyên Vật Liệu', 'Lệnh sản xuất'],
        )

    elif cd_sheet_selected == CD_SHEET_OPTIONS[4]:
        st.markdown("### 🏭 Vật Tư Thiếu Cho Đơn Hàng Thật (Kèm Nhà Cung Cấp)")
        st.markdown("Số lượng thiếu ở đây CHỈ cộng dồn trên các lệnh không phải dự trữ (đơn hàng thật đã được ưu tiên "
                     "cấp tồn kho trước dự trữ ở các bảng trên) - phần T- dự trữ dù thiếu cũng không tính vào đây.")
        if not has_ncc_file:
            st.info("💡 Chưa tải file Danh mục NVL - Nhà cung cấp ở mục trên nên cột Mã NCC/Tên NCC đang để trống.")
        elif thieu_khong_co_ncc:
            st.warning(f"⚠️ Còn {len(thieu_khong_co_ncc)} mã vật tư thiếu nhưng không tìm thấy trong danh mục NCC đã tải: "
                       f"{', '.join(thieu_khong_co_ncc[:20])}{' ...' if len(thieu_khong_co_ncc) > 20 else ''}")
        show_filterable_table(
            df_thieu_don_hang_ncc, key="grid_cd5",
            numeric_cols=['Số lượng thiếu (đơn hàng thật)', 'Thành tiền', 'Đơn giá', 'Leadtime'],
            checklist_cols=['Mã NVL', 'Mã NCC'],
        )

        st.divider()
        with st.container(border=True):
            st.markdown("#### 📄 Xuất PO Theo Nhà Cung Cấp")
            if not st.session_state.get('is_admin', False):
                st.info("🔒 Chỉ chủ tài khoản mới xuất được PO ở đây.")
                file_po_mau = None
            else:
                st.markdown("Tải file **mẫu PO** của công ty lên - hệ thống sẽ tạo 1 file Excel, **mỗi Nhà cung cấp 1 sheet** "
                             "đúng theo mẫu, các vật tư thiếu của CÙNG 1 NCC được liệt kê liền kề nhau ngay trong sheet/PO đó.")
                file_po_mau = st.file_uploader(
                    "Chọn file mẫu PO (.xlsx)", type=['xlsx'], key="po_mau_file"
                )
            df_co_ncc = df_thieu_don_hang_ncc.dropna(subset=['Mã NCC'])
            if file_po_mau is not None:
                if df_co_ncc.empty:
                    st.warning("Chưa có vật tư thiếu nào ghép được Nhà cung cấp để xuất PO - hãy tải file Danh mục NVL - NCC ở mục trên trước.")
                else:
                    po_buffer, so_po_created = generate_po_workbook(file_po_mau.getvalue(), df_co_ncc)
                    st.success(f"🎯 Đã tạo **{so_po_created}** PO (mỗi PO = 1 sheet = 1 Nhà cung cấp).")
                    st.download_button(
                        label="📥 Tải File PO Theo Nhà Cung Cấp (.xlsx)",
                        data=po_buffer.getvalue(),
                        file_name="PO_theo_Nha_Cung_Cap.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="download_po"
                    )

    # ===== XUẤT FILE EXCEL 5 SHEET =====
    buffer_cd = io.BytesIO()
    with pd.ExcelWriter(buffer_cd, engine="openpyxl") as writer:
        df_cd_tong_hop.to_excel(writer, sheet_name='Tong_Hop_Nhu_Cau_NVL', index=False)
        df_cd_display.to_excel(writer, sheet_name='Phan_bo_cuon_chieu', index=False)
        df_san_xuat_cd.to_excel(writer, sheet_name='Ke_Hoach_San_Xuat_Kha_Thi', index=False)
        df_cd_theo_vattu.to_excel(writer, sheet_name='Vat_Tu_Den_Lenh_San_Xuat', index=False)
        df_thieu_don_hang_ncc.to_excel(writer, sheet_name='Thieu_Don_Hang_That_NCC', index=False)

    st.download_button(
        label="📥 Tải Bảng Kết Quả 5 Sheet Về Excel",
        data=buffer_cd.getvalue(),
        file_name="Ket_qua_can_doi_vat_tu_LSX.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="download_can_doi"
    )




if main_section == MAIN_SECTION_B:
    # ----------------- 1B. HOẶC: TẢI BÁO CÁO CÂN ĐỐI VẬT TƯ CHO LỆNH SẢN XUẤT (1 FILE DUY NHẤT) -----------------
    # Bỏ tiêu đề "1B..." to (đã có tên tab "📊 Báo Cáo Cân Đối Vật Tư" rồi, lặp lại thừa) và gói phần mô tả dài
    # vào 1 expander đóng sẵn để trang gọn hơn, chuyên nghiệp hơn - chỉ hiện khu vực tải file ngay từ đầu.
    # Tách thành 2 tab con: "Upload" và "Kết Quả Phân Bổ" để phần cấu hình và phần kết quả không nằm chung 1
    # màn hình, đỡ rối mắt hơn. GIỮ Ở DẠNG st.tabs() (không đổi sang radio pill như khu vực chính/5 sheet kết
    # quả được, dù muốn tô màu đồng bộ) vì đã thử và phát hiện lỗi mất trạng thái widget (multiselect/số lượng
    # trong "Tùy Chọn Nâng Cao") khi qua lại giữa 2 tab bằng radio rẽ nhánh thật - st.tabs() luôn chạy đủ nội
    # dung mọi tab (chỉ ẩn/hiện bằng CSS nội bộ của Streamlit) nên không bị mất dữ liệu, ưu tiên AN TOÀN hơn
    # đồng bộ màu sắc ở đúng 2 tab này.
    SUB_SECTION_CONFIG = "📤 Upload"
    SUB_SECTION_RESULT = "📈 Kết Quả Phân Bổ"
    subtab_config, subtab_result = st.tabs([SUB_SECTION_CONFIG, SUB_SECTION_RESULT])

    with subtab_config:
        with st.expander("ℹ️ Cách hoạt động", expanded=False):
            st.markdown(
                "Dùng khi bạn đã có sẵn file **\"Báo cáo cân đối vật tư cho lệnh sản xuất\"** xuất từ phần mềm "
                "(mỗi vật tư có 1 dòng tổng và các dòng con theo từng Lệnh sản xuất/LSX). Không cần tải file BOM/Đơn hàng/Tồn kho riêng — "
                "hệ thống sẽ tự tính lại **cột phân bổ tồn kho cho Số lượng LSX** theo đúng thứ tự ưu tiên:\n\n"
                "1. Các lệnh không có chữ T- đứng đầu\n"
                "2. Các lệnh có T- nhưng không phải dự trữ\n"
                "3. Các lệnh T- dự trữ còn lại\n\n"
                "Trong mỗi tầng, ưu tiên cấp đủ 100% cho lệnh cần **ÍT vật tư** nhất trước để **tối đa số lệnh sản xuất được đủ hàng**."
            )

        # Chỉ chủ tài khoản (role "admin" trong Secrets) mới được tải/đổi file - người được share (role "viewer")
        # chỉ xem kết quả đã lưu chung (xem nhánh else của "if file_can_doi:" bên dưới).
        if not IS_ADMIN:
            st.info("🔒 Tài khoản của bạn chỉ có quyền xem. Kết quả mới nhất do chủ tài khoản tải lên sẽ hiện ở tab **📈 Kết Quả Phân Bổ**.")
            file_can_doi = None
        else:
            with st.container(border=True):
                file_can_doi = st.file_uploader(
                    "📊 Báo cáo Cân đối Vật tư (.xls/.xlsx/.csv)", type=['csv', 'xlsx', 'xls'], key="can_doi_vat_tu"
                )
                st.caption(f"✅ Đang dùng: {file_can_doi.name}" if file_can_doi else "⬜ Chưa tải file")


    if file_can_doi:
        try:
            df_cd_raw = load_uploaded_file(file_can_doi)
            if df_cd_raw is None:
                st.error("Không đọc được file. Vui lòng kiểm tra lại định dạng.")
            else:
                df_cd_raw = df_cd_raw[[c for c in df_cd_raw.columns if 'Unnamed' not in str(c)]]

                CAN_DOI_ROLE_SPECS = [
                    {'label': 'Mã vật tư', 'keywords': ['mã vật tư', 'mã nvl', 'mã hàng'], 'expected_type': 'code', 'default_idx': 0},
                    {'label': 'Tên vật tư', 'keywords': ['tên vật tư', 'tên nvl'], 'expected_type': 'text', 'default_idx': 1},
                    {'label': 'Lệnh sản xuất', 'keywords': ['lệnh sản xuất'], 'expected_type': 'text', 'default_idx': 2},
                    {'label': 'Số lượng LSX', 'keywords': ['số lượng lsx'], 'expected_type': 'decimal', 'default_idx': 3},
                    {'label': 'Tồn kho', 'keywords': ['tồn kho'], 'expected_type': 'decimal', 'default_idx': 6},
                ]
                cd_log = []
                cd_cols = smart_detect_columns(df_cd_raw, CAN_DOI_ROLE_SPECS, 'Báo cáo cân đối vật tư', cd_log)
                col_cd_ma = cd_cols['Mã vật tư']
                col_cd_ten = cd_cols['Tên vật tư']
                col_cd_lsx = cd_cols['Lệnh sản xuất']
                col_cd_sl = cd_cols['Số lượng LSX']
                col_cd_ton = cd_cols['Tồn kho']
                # Các cột tùy chọn sau chỉ nhận khi khớp đúng từ khóa, không đoán bừa theo vị trí/nội dung
                col_cd_da_xuat, _ = find_column_by_keywords(df_cd_raw, ['đã xuất'], None)
                col_cd_sl_mua, _ = find_column_by_keywords(df_cd_raw, ['số lượng mua', 'sl mua'], None)
                col_cd_ngay_ve_bc, _ = find_column_by_keywords(df_cd_raw, ['ngày về'], None)
                # Cột đánh dấu tay (vd 'x') riêng cho TỪNG CẶP vật tư x lệnh - khác priority_col (Mức ưu tiên LSX)
                # vốn áp dụng chung cho cả lệnh trên mọi vật tư. Dò thủ công (không dùng find_column_by_keywords) vì
                # 'Không ưu tiên' chứa sẵn cụm 'ưu tiên' nên so khớp từ khóa thường sẽ nhầm 2 cột này với nhau.
                col_cd_uu_tien = None
                col_cd_khong_uu_tien = None
                for _col in df_cd_raw.columns:
                    _col_str = str(_col).lower().strip()
                    if 'không ưu tiên' in _col_str:
                        col_cd_khong_uu_tien = _col
                    elif 'ưu tiên' in _col_str:
                        col_cd_uu_tien = _col

                df_cd_log = pd.DataFrame(cd_log)
                has_missing_cd = (df_cd_log['Cột nhận diện'] == '⚠️ Không tìm thấy').any()
                # (Hiển thị bảng nhận diện cột này ở thanh công cụ phía dưới, cùng hàng với các tùy chọn khác)

                if None in (col_cd_ma, col_cd_ten, col_cd_lsx, col_cd_sl, col_cd_ton):
                    st.error("Thiếu cột bắt buộc, không thể tính toán.")
                else:
                    df_cd = df_cd_raw.rename(columns={
                        col_cd_ma: 'KEY_NVL', col_cd_ten: 'Tên Nguyên Vật Liệu',
                        col_cd_lsx: 'KEY_SAN_PHAM', col_cd_sl: 'Tổng nhu cầu', col_cd_ton: 'Tổng tồn kho thực tế'
                    }).copy()

                    # Chỉ giữ lại DÒNG CON (có Lệnh sản xuất cụ thể) - dòng cha (tổng theo vật tư, Lệnh sản xuất để trống
                    # tức KEY_SAN_PHAM là NaN thật) bị loại bỏ TRƯỚC khi ép chuỗi (xem lý do ở clean_key_series phía trên),
                    # vì dòng con đã có sẵn đầy đủ Mã/Tên vật tư/Tồn kho lặp lại, không cần dòng cha để tổng hợp.
                    df_cd = df_cd[df_cd['KEY_SAN_PHAM'].notna()].copy()
                    df_cd['KEY_SAN_PHAM'] = df_cd['KEY_SAN_PHAM'].astype(str).str.strip()
                    df_cd = df_cd[df_cd['KEY_SAN_PHAM'] != ''].copy()

                    # Loại bỏ dòng chú thích/chữ ký ở cuối file (vd "(Ký, họ tên)" ở cột Mã vật tư, "tên sp" ở cột Lệnh
                    # sản xuất) - đây không phải dòng dữ liệu thật, các ô ở cột "Số lượng LSX"/"Tồn kho" của dòng này
                    # không rỗng (NaN) mà chứa CHỮ rác (vd "nl", "bbc1" lẫn từ 1 dòng chú thích khác cột), nên phải kiểm
                    # tra bằng cách thử parse ra số hợp lệ chứ không thể chỉ kiểm tra rỗng. Dòng dữ liệu thật luôn parse
                    # được số (kể cả 0) ở ít nhất 1 trong 2 cột này.
                    _co_so_luong_hop_le = df_cd['Tổng nhu cầu'].apply(lambda v: parse_vn_number(v) is not None)
                    _co_ton_kho_hop_le = df_cd['Tổng tồn kho thực tế'].apply(lambda v: parse_vn_number(v) is not None)
                    df_cd = df_cd[_co_so_luong_hop_le | _co_ton_kho_hop_le].copy()

                    df_cd['KEY_NVL'] = clean_key_series(df_cd['KEY_NVL'])
                    df_cd['Tổng nhu cầu'] = parse_vn_numeric_series(df_cd['Tổng nhu cầu']).fillna(0)
                    df_cd['Tổng tồn kho thực tế'] = parse_vn_numeric_series(df_cd['Tổng tồn kho thực tế']).fillna(0)

                    # Giữ lại giá trị GỐC của "Số lượng LSX" (trước khi bị trừ "Đã xuất") để hiển thị riêng cho người
                    # dùng đối chiếu - "Tổng nhu cầu" bên dưới sẽ trở thành phần CÒN LẠI cần phân bổ tồn kho.
                    df_cd['Số lượng LSX'] = df_cd['Tổng nhu cầu']

                    # Trừ phần "Đã xuất" khỏi nhu cầu: lệnh nào đã xuất đủ (hoặc vượt) Số lượng LSX rồi thì nhu cầu còn
                    # lại = 0 -> không phân bổ thêm tồn kho cho lệnh đó nữa (cột "Đã xuất" tùy chọn, không có thì bỏ qua).
                    if col_cd_da_xuat is not None:
                        df_cd['Đã xuất'] = parse_vn_numeric_series(df_cd_raw.loc[df_cd.index, col_cd_da_xuat]).fillna(0)
                        df_cd['Tổng nhu cầu'] = (df_cd['Tổng nhu cầu'] - df_cd['Đã xuất']).clip(lower=0)
                    else:
                        df_cd['Đã xuất'] = 0.0

                    # Lấy trực tiếp "Số lượng mua" và "Ngày về" đã có sẵn trong file báo cáo (thông tin công ty tự ghi
                    # tay khi đặt mua NVL đang thiếu) - chỉ hiển thị thông tin, không dùng để tính lại phân bổ.
                    if col_cd_sl_mua is not None:
                        df_cd['Số lượng mua'] = parse_vn_numeric_series(df_cd_raw.loc[df_cd.index, col_cd_sl_mua]).fillna(0)
                    else:
                        df_cd['Số lượng mua'] = 0.0

                    if col_cd_ngay_ve_bc is not None:
                        ngay_ve_parsed = df_cd_raw.loc[df_cd.index, col_cd_ngay_ve_bc].apply(parse_ngay_ve_report_value)
                        df_cd['Ngày về (báo cáo) - raw'] = ngay_ve_parsed.apply(lambda t: t[0])
                        df_cd['Ghi chú ngày về'] = ngay_ve_parsed.apply(lambda t: t[1])
                    else:
                        df_cd['Ngày về (báo cáo) - raw'] = pd.NaT
                        df_cd['Ghi chú ngày về'] = None

                    df_cd = df_cd[df_cd['KEY_NVL'] != '']

                    df_cd['Mức ưu tiên LSX'] = df_cd['KEY_SAN_PHAM'].apply(classify_lsx_priority)

                    # Đánh dấu tay 'x' riêng cho từng CẶP vật tư x lệnh (cột 'Ưu tiên'/'Không ưu tiên' trong file,
                    # tùy chọn) - đọc thẳng từ df_cd_raw theo đúng index còn lại của df_cd để khớp đúng dòng.
                    def _build_manual_pairs(col):
                        if col is None:
                            return set()
                        marks = df_cd_raw.loc[df_cd.index, col]
                        is_marked = marks.notna() & (marks.astype(str).str.strip() != '') & (marks.astype(str).str.strip() != '0')
                        return set(zip(df_cd.loc[is_marked, 'KEY_NVL'], df_cd.loc[is_marked, 'KEY_SAN_PHAM']))

                    uu_tien_pairs_cd = _build_manual_pairs(col_cd_uu_tien)
                    khong_uu_tien_pairs_cd = _build_manual_pairs(col_cd_khong_uu_tien)

                    with subtab_config:
                        # ===== THANH CÔNG CỤ: gộp vào 1 expander ngoài + tab con bên trong (Streamlit KHÔNG cho lồng
                        # expander trong expander, nên dùng tabs bên trong 1 expander duy nhất để "lồng vào nhau" gọn
                        # hơn thay vì 4 expander bày hàng ngang như trước). Dòng thông báo "Đã nhận cặp Ưu tiên..."
                        # cũng chuyển vào đây (ẩn mặc định), thay vì hiện thường trực ngoài trang. =====
                        with st.expander("⚙️ Tùy Chọn Nâng Cao (Cột nhận diện · Điều chỉnh SL · Ngày về · Nhà cung cấp)", expanded=False):
                            if uu_tien_pairs_cd or khong_uu_tien_pairs_cd:
                                st.caption(
                                    f"📌 Đã nhận {len(uu_tien_pairs_cd)} cặp vật tư×lệnh đánh dấu 'Ưu tiên' và "
                                    f"{len(khong_uu_tien_pairs_cd)} cặp đánh dấu 'Không ưu tiên' (cấp riêng cho đúng cặp đó, "
                                    "nhường phần tồn kho lại cho lệnh/sản phẩm khác nếu 'Không ưu tiên')."
                                )

                            sub_tab1, sub_tab2, sub_tab3, sub_tab4 = st.tabs([
                                "🔍 Cột Dữ Liệu Nhận Diện", "✏️ Điều Chỉnh Số Lượng", "📅 Ngày Về Vật Tư Thiếu", "🏭 Gắn Nhà Cung Cấp"
                            ])

                            with sub_tab1:
                                if has_missing_cd:
                                    st.error("Có vai trò dữ liệu KHÔNG tìm được cột phù hợp — kết quả sẽ không chính xác. Vui lòng kiểm tra lại file gốc.")
                                show_filterable_table(df_cd_log, key="grid_cd_log", height=200)

                            # ===== ĐIỀU CHỈNH SỐ LƯỢNG LỆNH SẢN XUẤT (tùy chọn) =====
                            # Cho phép sửa lại số lượng đơn hàng ngay trong tên Lệnh sản xuất (vd "T-xịt khử mùi 100ml 15000"
                            # -> đổi số lượng thành 13000): tự ĐỔI TÊN lệnh (để "Số lượng đơn hàng" ở Tab Kế Hoạch Sản Xuất
                            # và mọi nơi khác tự động khớp) và TÍNH LẠI TỶ LỆ nhu cầu từng vật tư của đúng lệnh đó theo tỷ lệ
                            # (số lượng mới / số lượng gốc), rồi mới đưa vào thuật toán phân bổ - không phải chỉnh tay từng
                            # dòng vật tư vì mỗi lệnh có hàng chục vật tư với định mức khác nhau. Chỉ CHỌN đúng lệnh cần đổi
                            # (không hiện cả danh sách hàng trăm lệnh) để gọn, theo đúng yêu cầu người dùng.
                            with sub_tab2:
                                st.markdown("Chọn Lệnh sản xuất cần đổi số lượng rồi nhập số lượng mới - hệ thống tự tính lại nhu cầu "
                                             "từng vật tư của lệnh đó theo đúng tỷ lệ và đổi luôn tên lệnh trước khi phân bổ lại.")
                                df_lsx_qty_goc = pd.DataFrame({'Lệnh sản xuất': sorted(df_cd['KEY_SAN_PHAM'].unique())})
                                df_lsx_qty_goc['qty'] = df_lsx_qty_goc['Lệnh sản xuất'].apply(extract_order_qty_from_lsx)
                                qty_map_goc = dict(zip(
                                    df_lsx_qty_goc.dropna(subset=['qty'])['Lệnh sản xuất'],
                                    df_lsx_qty_goc.dropna(subset=['qty'])['qty']
                                ))
                                lenh_can_doi_sl = st.multiselect(
                                    "Chọn Lệnh sản xuất cần đổi số lượng",
                                    options=sorted(qty_map_goc.keys()),
                                    key="lenh_can_doi_sl"
                                )
                                rename_map = {}
                                for lenh in lenh_can_doi_sl:
                                    qty_goc = qty_map_goc[lenh]
                                    qty_moi = st.number_input(
                                        f"Số lượng mới cho \"{lenh}\" (gốc: {int(qty_goc):,})",
                                        min_value=0, value=int(qty_goc), step=1, key=f"qty_moi_{lenh}"
                                    )
                                    if qty_moi != qty_goc and qty_goc > 0:
                                        ty_le = qty_moi / qty_goc
                                        lenh_moi = replace_order_qty_in_lsx(lenh, qty_moi)
                                        rename_map[lenh] = lenh_moi
                                        mask_lenh = df_cd['KEY_SAN_PHAM'] == lenh
                                        df_cd.loc[mask_lenh, 'Tổng nhu cầu'] = df_cd.loc[mask_lenh, 'Tổng nhu cầu'] * ty_le
                                        df_cd.loc[mask_lenh, 'Số lượng LSX'] = df_cd.loc[mask_lenh, 'Số lượng LSX'] * ty_le
                                        df_cd.loc[mask_lenh, 'KEY_SAN_PHAM'] = lenh_moi
                                if rename_map:
                                    df_cd['Mức ưu tiên LSX'] = df_cd['KEY_SAN_PHAM'].apply(classify_lsx_priority)
                                    uu_tien_pairs_cd = {(nvl, rename_map.get(lenh, lenh)) for (nvl, lenh) in uu_tien_pairs_cd}
                                    khong_uu_tien_pairs_cd = {(nvl, rename_map.get(lenh, lenh)) for (nvl, lenh) in khong_uu_tien_pairs_cd}
                                    st.success(f"🔄 Đã đổi {len(rename_map)} lệnh sản xuất theo số lượng mới.")

                            # ===== NGÀY VỀ VẬT TƯ THIẾU (tùy chọn) - chỉ là ô tải file, dùng ở bước ghép dữ liệu bên dưới =====
                            with sub_tab3:
                                st.markdown("Tải file Ngày về (gồm cột Mã vật tư và Ngày về) để bổ sung cột **Ngày về** vào bảng Phân Bổ Chi Tiết, "
                                             "và các cột Ngày về Nguyên liệu/Bao bì cấp 1/Bao bì cấp 2 vào bảng Kế Hoạch Sản Xuất Khả Thi bên dưới.")
                                file_ngay_ve_cd = st.file_uploader(
                                    "Chọn file Ngày về vật tư thiếu", type=['csv', 'xlsx', 'xls'], key="ngay_ve_cd"
                                )

                            # ===== GẮN NHÀ CUNG CẤP CHO VẬT TƯ ĐANG THIẾU CỦA ĐƠN HÀNG THẬT (tùy chọn) =====
                            with sub_tab4:
                                st.markdown("Tải file **Danh mục NVL - Nhà cung cấp** (gồm cột Mã NVL, Mã NCC, Tên NCC, và tùy chọn thêm "
                                             "Đơn giá/Leadtime/VAT/MST/Địa chỉ để PO tự tính tiền) để hệ thống tạo thêm sheet riêng: chỉ liệt "
                                             "kê vật tư còn THIẾU cho **đơn hàng thật** (không tính phần T- dự trữ), kèm sẵn nhà cung cấp để tiện đặt mua.")
                                file_ncc = st.file_uploader(
                                    "Chọn file Danh mục NVL - Nhà cung cấp", type=['csv', 'xlsx', 'xls'], key="ncc_file"
                                )
                                ncc_map = {}
                                if file_ncc is not None:
                                    df_ncc_raw = load_uploaded_file(file_ncc)
                                    if df_ncc_raw is not None:
                                        df_ncc_raw = df_ncc_raw[[c for c in df_ncc_raw.columns if 'Unnamed' not in str(c)]]
                                        col_ncc_ma, _ = find_column_by_keywords(df_ncc_raw, ['mã nguyên liệu', 'mã nvl', 'mã vật tư'], 0)
                                        col_ncc_ma_ncc, _ = find_column_by_keywords(df_ncc_raw, ['mã ncc', 'mã nhà cung cấp'], None)
                                        col_ncc_ten_ncc, _ = find_column_by_keywords(df_ncc_raw, ['tên ncc', 'tên nhà cung cấp'], None)
                                        # Các cột giá/leadtime/VAT/MST/địa chỉ - tùy chọn, dùng để PO tự tính Thành tiền/VAT/Ngày giao hàng
                                        col_ncc_don_gia, _ = find_column_by_keywords(df_ncc_raw, ['đơn giá'], None)
                                        col_ncc_leadtime, _ = find_column_by_keywords(df_ncc_raw, ['leadtime', 'lead time'], None)
                                        col_ncc_vat, _ = find_column_by_keywords(df_ncc_raw, ['vat'], None)
                                        col_ncc_mst, _ = find_column_by_keywords(df_ncc_raw, ['mã số thuế', 'mst'], None)
                                        col_ncc_dia_chi, _ = find_column_by_keywords(df_ncc_raw, ['địa chỉ'], None)
                                        if col_ncc_ma is not None and (col_ncc_ma_ncc is not None or col_ncc_ten_ncc is not None):
                                            df_ncc_clean = pd.DataFrame({'KEY_NVL': clean_key_series(df_ncc_raw[col_ncc_ma])})
                                            df_ncc_clean['Mã NCC'] = df_ncc_raw[col_ncc_ma_ncc] if col_ncc_ma_ncc is not None else None
                                            df_ncc_clean['Tên NCC'] = df_ncc_raw[col_ncc_ten_ncc] if col_ncc_ten_ncc is not None else None
                                            df_ncc_clean['Đơn giá'] = parse_vn_numeric_series(df_ncc_raw[col_ncc_don_gia]) if col_ncc_don_gia is not None else None
                                            df_ncc_clean['Leadtime'] = parse_vn_numeric_series(df_ncc_raw[col_ncc_leadtime]) if col_ncc_leadtime is not None else None
                                            df_ncc_clean['VAT'] = parse_vn_numeric_series(df_ncc_raw[col_ncc_vat]) if col_ncc_vat is not None else None
                                            df_ncc_clean['MST'] = df_ncc_raw[col_ncc_mst] if col_ncc_mst is not None else None
                                            df_ncc_clean['Địa chỉ NCC'] = df_ncc_raw[col_ncc_dia_chi] if col_ncc_dia_chi is not None else None
                                            df_ncc_clean = df_ncc_clean[df_ncc_clean['KEY_NVL'] != ''].drop_duplicates(subset=['KEY_NVL'], keep='first')
                                            ncc_map = df_ncc_clean.set_index('KEY_NVL')[[
                                                'Mã NCC', 'Tên NCC', 'Đơn giá', 'Leadtime', 'VAT', 'MST', 'Địa chỉ NCC'
                                            ]].to_dict('index')
                                        else:
                                            st.warning("Không tìm được cột Mã NVL hoặc cột Mã/Tên NCC trong file - vui lòng kiểm tra lại file gốc.")

                    ngay_ve_map_cd = load_ngay_ve_map(file_ngay_ve_cd)

                    # Tồn kho ưu tiên lấy theo DÒNG CHA (dòng tổng theo vật tư, Lệnh sản xuất để trống) vì công ty xác
                    # nhận đây mới là số tồn đúng - các dòng con đôi khi ghi tồn kho khác (cũ hơn/không cập nhật).
                    # Mã vật tư ở CHÍNH cột "Mã vật tư" của dòng cha có thể bị cắt cụt (đã phát hiện trước đây, vd
                    # "2060812" thay vì "20608125"), nên trích mã ĐÚNG từ chữ "MÃ - Tên đầy đủ" trong cột Tên vật tư
                    # của dòng cha thay vì tin thẳng cột Mã vật tư. Vật tư nào không có dòng cha hợp lệ thì mới rơi về
                    # dùng tồn kho lặp lại ở các dòng con (như trước đây) để không mất dữ liệu.
                    df_parent_only = df_cd_raw[df_cd_raw[col_cd_lsx].isna()].copy()
                    df_parent_only['KEY_NVL'] = df_parent_only[col_cd_ten].astype(str).str.extract(r'^\s*(\S+)\s*-\s*')[0].str.strip().str.lower()
                    df_parent_only['Tồn kho gốc (dòng cha)'] = parse_vn_numeric_series(df_parent_only[col_cd_ton])
                    stock_pool_from_parent = df_parent_only.dropna(subset=['KEY_NVL', 'Tồn kho gốc (dòng cha)']).drop_duplicates(
                        subset=['KEY_NVL'], keep='first'
                    ).set_index('KEY_NVL')['Tồn kho gốc (dòng cha)'].to_dict()

                    stock_pool_cd_tu_con = df_cd.groupby('KEY_NVL')['Tổng tồn kho thực tế'].max().to_dict()
                    stock_pool_cd = {
                        ma: stock_pool_from_parent.get(ma, stock_pool_cd_tu_con.get(ma, 0))
                        for ma in set(stock_pool_cd_tu_con) | set(stock_pool_from_parent)
                    }
                    # Giữ lại bản gốc (key viết thường) trước khi bị hàm phân bổ trừ dần, dùng cho bảng Tổng Hợp Vật Tư
                    stock_pool_cd_goc = dict(stock_pool_cd)

                    df_cd_result = allocate_stock_maximize_completed_orders(
                        df_cd, stock_pool_cd, priority_col='Mức ưu tiên LSX',
                        uu_tien_pairs=uu_tien_pairs_cd, khong_uu_tien_pairs=khong_uu_tien_pairs_cd
                    )

                    df_cd_result['Thiếu hụt đơn lẻ (Số âm)'] = df_cd_result['Tồn kho phân bổ'] - df_cd_result['Tổng nhu cầu']
                    _du_dung_sai_bbc2_cd = df_cd_result.apply(
                        lambda r: is_within_bbc2_tolerance(r['KEY_NVL'], r['Tồn kho phân bổ'], r['Tổng nhu cầu']), axis=1
                    )
                    df_cd_result.loc[_du_dung_sai_bbc2_cd, 'Thiếu hụt đơn lẻ (Số âm)'] = 0
                    df_cd_result['Thiếu hụt đơn lẻ (Số âm)'] = df_cd_result['Thiếu hụt đơn lẻ (Số âm)'].apply(lambda x: x if x < -1e-6 else 0)
                    df_cd_result['Nhóm ưu tiên'] = df_cd_result['Mức ưu tiên LSX'].map(LSX_PRIORITY_LABELS)

                    # ===== TAB 1 - "Tổng Hợp Vật Tư" (giống hệt cấu trúc bảng ở Phần 1) =====
                    df_cd_tong_hop = df_cd_result.groupby('KEY_NVL').agg(**{
                        'Tên Nguyên Vật Liệu': ('Tên Nguyên Vật Liệu', 'first'),
                        'Tổng Nhu Cầu Sản Xuất': ('Tổng nhu cầu', 'sum'),
                        'Số lượng mua': ('Số lượng mua', 'first'),
                    }).reset_index()
                    df_cd_tong_hop['Tổng Tồn Kho Gốc'] = df_cd_tong_hop['KEY_NVL'].map(stock_pool_cd_goc).fillna(0)
                    df_cd_tong_hop['Cân đối kho (Thiếu hụt / Dự trữ)'] = df_cd_tong_hop['Tổng Tồn Kho Gốc'] - df_cd_tong_hop['Tổng Nhu Cầu Sản Xuất']

                    # NVL "luôn coi là đủ 100%" (vd Nước tinh khiết) không bao giờ thực sự bị thiếu trong khi phân bổ,
                    # nên không hiển thị số âm gây hiểu lầm ở đây dù Tồn kho gốc trong file có thể ghi 0/thiếu dữ liệu.
                    # Giữ nguyên kiểu số (không đổi thành chuỗi) để không phá vỡ các phép so sánh số phía dưới - chỉ
                    # ép về 0 (không âm), không hiện số thiếu ảo, và cột 'Loại vật tư' đánh dấu rõ để người dùng biết lý do.
                    is_unlimited_mask_tonghop = df_cd_tong_hop.apply(
                        lambda r: is_unlimited_stock_material(str(r['KEY_NVL']).strip().lower(), str(r['Tên Nguyên Vật Liệu']).lower()),
                        axis=1
                    )
                    df_cd_tong_hop.loc[is_unlimited_mask_tonghop, 'Cân đối kho (Thiếu hụt / Dự trữ)'] = 0.0
                    df_cd_tong_hop['Loại vật tư'] = np.where(is_unlimited_mask_tonghop, 'Không giới hạn (luôn đủ)', '')

                    df_cd_tong_hop['KEY_NVL'] = df_cd_tong_hop['KEY_NVL'].str.upper()
                    df_cd_tong_hop = df_cd_tong_hop.rename(columns={'KEY_NVL': 'Mã NVL'})[[
                        'Mã NVL', 'Tên Nguyên Vật Liệu', 'Loại vật tư', 'Tổng Tồn Kho Gốc', 'Tổng Nhu Cầu Sản Xuất',
                        'Cân đối kho (Thiếu hụt / Dự trữ)', 'Số lượng mua'
                    ]]
                    df_cd_tong_hop = df_cd_tong_hop.sort_values(by=['Tổng Nhu Cầu Sản Xuất', 'Tổng Tồn Kho Gốc'], ascending=[False, False])

                    # Từ đây in hoa mã NVL trong bảng chi tiết để hiển thị (Tab 1 đã dùng bản riêng ở trên)
                    df_cd_result['KEY_NVL'] = df_cd_result['KEY_NVL'].str.upper()

                    # ===== TAB 2 - "Phân Bổ Chi Tiết" (giống hệt cấu trúc bảng ở Phần 1, đơn vị là Lệnh sản xuất) =====
                    # Sắp xếp để các vật tư CÙNG 1 Lệnh sản xuất nằm gần nhau, và các Lệnh dự trữ luôn xuống cuối cùng:
                    # 'Nhóm ưu tiên' bắt đầu bằng "1 -"/"2 -"/"3 - Dự trữ" nên sort tăng dần theo chuỗi này tự nhiên đưa
                    # Dự trữ xuống cuối; trong mỗi nhóm, sort theo Lệnh sản xuất để gom các dòng cùng lệnh lại với nhau.
                    # (Giá trị hiển thị trên bảng được rút gọn thành "Đơn hàng"/"Dự trữ" qua valueFormatter riêng ở
                    # show_filterable_table - KHÔNG đổi giá trị GỐC này, để sort/tô màu dòng vẫn đúng như cũ.)
                    df_cd_display = df_cd_result.rename(columns={
                        'KEY_NVL': 'Mã Nguyên Vật Liệu', 'KEY_SAN_PHAM': 'Lệnh sản xuất'
                    })[[
                        'Nhóm ưu tiên', 'Lệnh sản xuất', 'Mã Nguyên Vật Liệu', 'Tên Nguyên Vật Liệu',
                        'Số lượng LSX', 'Đã xuất', 'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Tồn kho phân bổ',
                        'Thiếu hụt đơn lẻ (Số âm)', 'Số lượng mua'
                    ]]
                    df_cd_display = df_cd_display.sort_values(
                        by=['Nhóm ưu tiên', 'Lệnh sản xuất', 'Mã Nguyên Vật Liệu']
                    ).reset_index(drop=True)

                    # ===== TAB 3 - "Lập Kế Hoạch Sản Xuất Khả Thi" (giống hệt cấu trúc bảng ở Phần 1, đơn vị là Lệnh sản xuất) =====
                    def _lsx_summary(g):
                        thieu_mask = g['Thiếu hụt đơn lẻ (Số âm)'] < -1e-6
                        # Vật tư đã có nhu cầu = 0 (vd đã "Đã xuất" đủ rồi) coi như đáp ứng 100% cho vật tư đó,
                        # tránh chia 0/0 ra NaN làm hỏng tỷ lệ đáp ứng chung của cả lệnh.
                        co_nhu_cau = g['Tổng nhu cầu'] > 0
                        ty_le_rows = pd.Series(1.0, index=g.index)
                        ty_le_rows[co_nhu_cau] = (g.loc[co_nhu_cau, 'Tồn kho phân bổ'] / g.loc[co_nhu_cau, 'Tổng nhu cầu']).clip(upper=1.0)
                        # Vật tư Bao bì cấp 2 hụt trong dung sai 2% được coi ĐỦ (thieu_mask=False) - ép tỷ lệ về 1.0
                        # để không kéo tụt tỷ lệ đáp ứng chung/"Số lượng có thể làm được" của cả lệnh vì lý do này.
                        ty_le_rows[~thieu_mask] = 1.0
                        ty_le_dap_ung = ty_le_rows.min()
                        # Số vật tư đang có đơn mua (Số lượng mua > 0) trong số vật tư lệnh này cần - không cộng dồn
                        # số lượng mua giữa các vật tư khác nhau vì đơn vị tính khác nhau (vd kg với ml), cộng sẽ vô nghĩa.
                        # Ngày về của các vật tư này đã được gộp vào cột "Ngày về" chung (Tab 1/2) và các cột
                        # Ngày về Nguyên liệu/Bao bì cấp 1/cấp 2 bên dưới, không lặp lại riêng ở đây.
                        dang_mua_mask = g['Số lượng mua'] > 0
                        return pd.Series({
                            'Nhóm ưu tiên': g['Nhóm ưu tiên'].iloc[0],
                            'Số vật tư cần': len(g),
                            'Số vật tư thiếu': int(thieu_mask.sum()),
                            'Vật tư thiếu': ', '.join(g.loc[thieu_mask, 'KEY_NVL'].tolist()),
                            'Tỷ lệ đáp ứng thấp nhất': ty_le_dap_ung,
                            'Số vật tư đang đặt mua': int(dang_mua_mask.sum()),
                        })

                    df_san_xuat_cd = df_cd_result.groupby('KEY_SAN_PHAM').apply(_lsx_summary).reset_index()
                    df_san_xuat_cd['Trạng thái'] = df_san_xuat_cd['Số vật tư thiếu'].apply(
                        lambda x: 'OK' if x == 0 else 'Thiếu'
                    )
                    so_du_du_cd = (df_san_xuat_cd['Trạng thái'] == 'OK').sum()

                    # Số lượng đơn hàng: trích từ chính tên Lệnh sản xuất (báo cáo này không có cột số lượng thành phẩm riêng).
                    # Số lượng có thể làm được = Số lượng đơn hàng x tỷ lệ đáp ứng của vật tư khan hiếm nhất (nút thắt cổ chai).
                    df_san_xuat_cd['Số lượng đơn hàng'] = df_san_xuat_cd['KEY_SAN_PHAM'].apply(extract_order_qty_from_lsx)
                    df_san_xuat_cd['Số lượng có thể làm được'] = df_san_xuat_cd.apply(
                        lambda r: int(r['Số lượng đơn hàng'] * r['Tỷ lệ đáp ứng thấp nhất'])
                        if pd.notna(r['Số lượng đơn hàng']) and pd.notna(r['Tỷ lệ đáp ứng thấp nhất']) else None,
                        axis=1
                    )

                    df_san_xuat_cd = df_san_xuat_cd.rename(columns={'KEY_SAN_PHAM': 'Lệnh sản xuất'})
                    # Sắp xếp: 'Nhóm ưu tiên' tăng dần ("1 -"/"2 -"/"3 - Dự trữ") để Dự trữ luôn xuống cuối cùng;
                    # trong mỗi nhóm, sort theo Lệnh sản xuất để dễ đối chiếu với sheet Phân Bổ Chi Tiết.
                    df_san_xuat_cd = df_san_xuat_cd.sort_values(
                        by=['Nhóm ưu tiên', 'Số vật tư thiếu', 'Lệnh sản xuất'], ascending=[True, True, True]
                    )[[
                        'Nhóm ưu tiên', 'Lệnh sản xuất', 'Số lượng đơn hàng', 'Số lượng có thể làm được'
                    ]]

                    # Vật tư còn THIẾU cho đơn hàng thật = tổng "Thiếu hụt đơn lẻ" (đã tính đúng theo phân bổ ưu tiên
                    # đơn hàng thật trước dự trữ ở trên), CHỈ cộng dồn trên các lệnh KHÔNG PHẢI dự trữ (Mức ưu tiên LSX
                    # != 0) - phần dự trữ dù có thiếu cũng không tính vào đây theo đúng yêu cầu.
                    df_thieu_don_hang_ncc = df_cd_result[df_cd_result['Mức ưu tiên LSX'] != 0].groupby('KEY_NVL').agg(**{
                        'Tên Nguyên Vật Liệu': ('Tên Nguyên Vật Liệu', 'first'),
                        'Số lượng thiếu (đơn hàng thật)': ('Thiếu hụt đơn lẻ (Số âm)', lambda s: -s.sum()),
                    }).reset_index()
                    df_thieu_don_hang_ncc = df_thieu_don_hang_ncc[df_thieu_don_hang_ncc['Số lượng thiếu (đơn hàng thật)'] > 1e-6].copy()
                    for _col_ncc in ['Mã NCC', 'Tên NCC', 'Đơn giá', 'Leadtime', 'VAT', 'MST', 'Địa chỉ NCC']:
                        df_thieu_don_hang_ncc[_col_ncc] = df_thieu_don_hang_ncc['KEY_NVL'].map(
                            lambda k, _c=_col_ncc: ncc_map.get(k, {}).get(_c)
                        )
                    df_thieu_don_hang_ncc['Thành tiền'] = df_thieu_don_hang_ncc['Số lượng thiếu (đơn hàng thật)'] * df_thieu_don_hang_ncc['Đơn giá']
                    df_thieu_don_hang_ncc['KEY_NVL'] = df_thieu_don_hang_ncc['KEY_NVL'].str.upper()
                    df_thieu_don_hang_ncc = df_thieu_don_hang_ncc.rename(columns={'KEY_NVL': 'Mã NVL'})[[
                        'Mã NVL', 'Tên Nguyên Vật Liệu', 'Số lượng thiếu (đơn hàng thật)', 'Mã NCC', 'Tên NCC',
                        'Đơn giá', 'Thành tiền', 'VAT', 'Leadtime', 'MST', 'Địa chỉ NCC'
                    ]].sort_values('Số lượng thiếu (đơn hàng thật)', ascending=False)
                    thieu_khong_co_ncc = sorted(df_thieu_don_hang_ncc.loc[df_thieu_don_hang_ncc['Mã NCC'].isna(), 'Mã NVL'].tolist())

                    # Gộp "Ngày về" đọc trực tiếp từ file báo cáo (đã parse ở trên) vào CHUNG 1 nguồn Ngày về với file
                    # tải lên: vật tư nào có ngày trong file tải lên thì ưu tiên dùng (đáng tin/cập nhật hơn), không thì
                    # lấy ngày (hoặc ghi chú tự do như "sẵn"/"m6/07") đã ghi sẵn ngay trong chính file báo cáo.
                    df_ngay_ve_bc_per_nvl = df_cd_result.groupby('KEY_NVL').agg(
                        ngay_ve_bc=('Ngày về (báo cáo) - raw', 'max'),
                        ghi_chu_bc=('Ghi chú ngày về', lambda s: next((x for x in s if x not in (None, '')), None)),
                    )
                    ngay_ve_map_report = df_ngay_ve_bc_per_nvl['ngay_ve_bc'].dropna().to_dict()
                    ghi_chu_map_report = df_ngay_ve_bc_per_nvl['ghi_chu_bc'].to_dict()
                    ngay_ve_map_combined = {**ngay_ve_map_report, **ngay_ve_map_cd}

                    # Cột Ngày về đơn giản (1 cột) cho bảng Phân Bổ Chi Tiết, giống Tab 2 ở Phần 1
                    df_cd_display['Ngày về'] = df_cd_display['Mã Nguyên Vật Liệu'].apply(
                        lambda ma: resolve_ngay_ve_display(ngay_ve_map_combined.get(ma), ghi_chu_map_report.get(ma))
                    )

                    # Cột Ngày về cho bảng Tổng Hợp Vật Tư, giống Tab 1 ở Phần 1
                    df_cd_tong_hop['Ngày về'] = df_cd_tong_hop['Mã NVL'].apply(
                        lambda ma: resolve_ngay_ve_display(ngay_ve_map_combined.get(ma), ghi_chu_map_report.get(ma))
                    )

                    # --- TÍNH NGÀY VỀ NGUYÊN LIỆU / BAO BÌ CẤP 1 / BAO BÌ CẤP 2 VÀO KHSX KHẢ THI ---
                    # Vật tư "cần theo dõi ngày về CHO LỆNH NÀY" = vật tư mà chính LỆNH ĐÓ bị thiếu (Thiếu hụt đơn lẻ < 0),
                    # KHÔNG dùng cân đối kho toàn hệ thống - vì 1 vật tư có thể globally thiếu (do lệnh KHÁC tranh chấp)
                    # trong khi lệnh này đã được cấp đủ 100% rồi, dùng tiêu chí toàn hệ thống sẽ báo sai "chưa có ngày về"
                    # cho những lệnh thực ra đã đủ hàng (NVL "luôn đủ 100%" như Nước tinh khiết tự động không lọt vào đây
                    # vì Thiếu hụt đơn lẻ của nó luôn = 0).
                    df_cd_nvl_lsx = df_cd_result[df_cd_result['Thiếu hụt đơn lẻ (Số âm)'] < -1e-6][['KEY_SAN_PHAM', 'KEY_NVL']].drop_duplicates().copy()
                    df_cd_nvl_lsx['Loại NVL'] = df_cd_nvl_lsx['KEY_NVL'].apply(classify_nvl_type)
                    df_cd_nvl_lsx = df_cd_nvl_lsx.dropna(subset=['Loại NVL'])
                    df_cd_nvl_lsx['Ngày về'] = df_cd_nvl_lsx['KEY_NVL'].map(ngay_ve_map_combined)
                    # Ghi chú tự do (vd "m6/07", "sẵn") CŨNG tính là "đã có thông tin ngày về" - nếu chỉ xét ngày thật
                    # như trước thì chỉ cần 1 vật tư ghi chú tay là cả nhóm bị báo sai "Chưa có ngày về" dù thực ra
                    # đã đủ thông tin (chỉ là chưa phải dạng ngày chuẩn).
                    df_cd_nvl_lsx['Ghi chú'] = df_cd_nvl_lsx['KEY_NVL'].map(ghi_chu_map_report)

                    if not df_cd_nvl_lsx.empty:
                        df_ngay_ve_pivot_cd = df_cd_nvl_lsx.groupby(['KEY_SAN_PHAM', 'Loại NVL']).apply(
                            resolve_category_ngay_ve_group
                        ).reset_index(name='Ngày về')
                        df_ngay_ve_wide_cd = df_ngay_ve_pivot_cd.pivot(index='KEY_SAN_PHAM', columns='Loại NVL', values='Ngày về').reset_index()
                    else:
                        df_ngay_ve_wide_cd = pd.DataFrame(columns=['KEY_SAN_PHAM'])
                    for c in NGAY_VE_COLS:
                        if c not in df_ngay_ve_wide_cd.columns:
                            df_ngay_ve_wide_cd[c] = None

                    df_san_xuat_cd = pd.merge(df_san_xuat_cd, df_ngay_ve_wide_cd, left_on='Lệnh sản xuất', right_on='KEY_SAN_PHAM', how='left')
                    df_san_xuat_cd = df_san_xuat_cd.drop(columns=['KEY_SAN_PHAM'], errors='ignore')

                    # Toàn bộ danh mục vật tư của lệnh (KHÔNG lọc theo thiếu) để phân biệt "có mã vật tư loại này
                    # và đã đủ hàng" (OK thật) với "báo cáo không hề có mã nào thuộc loại này cho lệnh này" (không rõ,
                    # theo yêu cầu người dùng phải mặc định 'Chưa có ngày về' thay vì 'OK', tránh hiểu nhầm là đã đủ
                    # bao bì trong khi thực ra dữ liệu chỉ đơn giản là không liệt kê mã nào).
                    df_cd_all_nvl_lsx = df_cd_result[['KEY_SAN_PHAM', 'KEY_NVL']].drop_duplicates().copy()
                    df_cd_all_nvl_lsx['Loại NVL'] = df_cd_all_nvl_lsx['KEY_NVL'].apply(classify_nvl_type)
                    df_cd_all_nvl_lsx = df_cd_all_nvl_lsx.dropna(subset=['Loại NVL'])
                    df_category_exists_cd = df_cd_all_nvl_lsx[['KEY_SAN_PHAM', 'Loại NVL']].drop_duplicates()

                    # Lệnh có mã NVL thiếu thuộc loại đó -> hiển thị chuỗi ngày về/ghi chú đã gộp ở trên, hoặc
                    # 'Chưa có ngày về' nếu vẫn thiếu thông tin thật sự. Lệnh KHÔNG thiếu mã nào nhưng CÓ mã thuộc
                    # loại đó trong báo cáo -> "OK". Lệnh KHÔNG CÓ mã nào thuộc loại đó trong báo cáo -> 'Chưa có ngày về'.
                    df_category_present_cd = df_cd_nvl_lsx[['KEY_SAN_PHAM', 'Loại NVL']].drop_duplicates()
                    for c in NGAY_VE_COLS:
                        present_set_c = set(df_category_present_cd.loc[df_category_present_cd['Loại NVL'] == c, 'KEY_SAN_PHAM'])
                        exists_set_c = set(df_category_exists_cd.loc[df_category_exists_cd['Loại NVL'] == c, 'KEY_SAN_PHAM'])
                        is_thieu = df_san_xuat_cd['Lệnh sản xuất'].isin(present_set_c)
                        has_any = df_san_xuat_cd['Lệnh sản xuất'].isin(exists_set_c)
                        df_san_xuat_cd[c] = np.select(
                            [is_thieu, has_any],
                            [df_san_xuat_cd[c].fillna('Chưa có ngày về'), 'OK'],
                            default='Chưa có ngày về'
                        )

                    # pivot() ở trên tự sắp cột theo thứ tự bảng chữ cái (bao bì cấp 1/2 đứng trước nguyên liệu) -> ép lại
                    # đúng thứ tự mong muốn: Ngày về nguyên liệu đứng trước Ngày về bao bì cấp 1/2.
                    other_cols = [c for c in df_san_xuat_cd.columns if c not in NGAY_VE_COLS]
                    df_san_xuat_cd = df_san_xuat_cd[other_cols + NGAY_VE_COLS]

                    save_can_doi_cache({
                        'df_cd_tong_hop': df_cd_tong_hop, 'df_cd_display': df_cd_display,
                        'df_san_xuat_cd': df_san_xuat_cd, 'df_thieu_don_hang_ncc': df_thieu_don_hang_ncc,
                        'thieu_khong_co_ncc': thieu_khong_co_ncc,
                        'has_ncc_file': file_ncc is not None, 'so_du_du_cd': so_du_du_cd,
                        'uploaded_by': st.session_state.get('name', 'Không rõ'),
                        'uploaded_at': datetime.now(), 'source_filename': file_can_doi.name,
                    })

                    with subtab_result:
                        render_can_doi_results(
                            df_cd_tong_hop, df_cd_display, df_san_xuat_cd, df_thieu_don_hang_ncc,
                            thieu_khong_co_ncc, file_ncc is not None, so_du_du_cd
                        )
        except Exception as e:
            st.error(f"Có lỗi xảy ra khi xử lý Báo cáo cân đối vật tư: {e}")
    else:
        # Chưa tải file ở PHIÊN NÀY - nếu trước đó đã có người khác tải lên và hệ thống lưu lại kết quả (cache dùng
        # chung), hiển thị luôn kết quả đó thay vì bắt mỗi người phải tự tải lại file mới xem được.
        _cached_cd = load_can_doi_cache()
        if _cached_cd is not None:
            with subtab_result:
                render_can_doi_results(
                    _cached_cd['df_cd_tong_hop'], _cached_cd['df_cd_display'], _cached_cd['df_san_xuat_cd'],
                    _cached_cd['df_thieu_don_hang_ncc'], _cached_cd['thieu_khong_co_ncc'],
                    _cached_cd['has_ncc_file'], _cached_cd['so_du_du_cd']
                )

    st.divider()


if main_section == MAIN_SECTION_A:
    # ----------------- TIÊN HÀNH TÍNH TOÁN (LUỒNG 3 FILE: BOM / ĐƠN HÀNG / TỒN KHO) -----------------
    if file_bom and file_don and file_ton:
        st.success("🎉 Đã nhận đủ 3 file dữ liệu! Đang tiến hành phân bổ tối ưu...")

        df_bom = load_uploaded_file(file_bom)
        df_don_hang = load_uploaded_file(file_don)
        df_ton_kho = load_uploaded_file(file_ton)

        if df_bom is not None and df_don_hang is not None and df_ton_kho is not None:
            try:
                # Loại bỏ các cột trống Unnamed không cần thiết
                df_don_hang = df_don_hang[[c for c in df_don_hang.columns if 'Unnamed' not in str(c)]]
                df_bom = df_bom[[c for c in df_bom.columns if 'Unnamed' not in str(c)]]
                df_ton_kho = df_ton_kho[[c for c in df_ton_kho.columns if 'Unnamed' not in str(c)]]

                # --- DÒ TÌM CỘT: ƯU TIÊN TỪ KHÓA, SAU ĐÓ ĐOÁN THEO NỘI DUNG CỘT NẾU TIÊU ĐỀ BỊ HỎNG DẤU ---
                column_detection_log = []

                DON_HANG_ROLE_SPECS = [
                    {'label': 'Mã sản phẩm', 'keywords': ['mã sản phẩm', 'mã sp', 'mã thành phẩm', 'mã tp', 'product code'], 'expected_type': 'code', 'default_idx': 0},
                    {'label': 'Tên sản phẩm', 'keywords': ['tên sản phẩm', 'tên sp', 'tên thành phẩm', 'product name'], 'expected_type': 'text', 'default_idx': 1},
                    {'label': 'Số lượng đặt hàng', 'keywords': ['số lượng', 'sl', 'quantity', 'đặt hàng'], 'expected_type': 'decimal', 'default_idx': 2},
                ]
                BOM_ROLE_SPECS = [
                    {'label': 'Mã sản phẩm', 'keywords': ['mã sản phẩm', 'mã sp', 'mã thành phẩm', 'mã tp', 'parent'], 'expected_type': 'code', 'default_idx': 0},
                    {'label': 'Tên sản phẩm (BOM)', 'keywords': ['tên sản phẩm', 'tên sp', 'tên thành phẩm', 'product name'], 'expected_type': 'text', 'default_idx': None, 'hidden': True},
                    {'label': 'Mã nguyên vật liệu', 'keywords': ['mã nguyên vật liệu', 'mã nvl', 'mã vật tư', 'mã linh kiện', 'component code', 'item code'], 'expected_type': 'code', 'default_idx': 1},
                    {'label': 'Tên nguyên vật liệu', 'keywords': ['tên nguyên vật liệu', 'tên nvl', 'tên vật tư', 'component name', 'item name'], 'expected_type': 'text', 'default_idx': 2},
                    {'label': 'Định mức (1 SP)', 'keywords': ['định mức', 'lượng', 'usage', 'quantity', 'đm'], 'expected_type': 'decimal', 'default_idx': 3},
                ]
                TON_ROLE_SPECS = [
                    {'label': 'Mã nguyên vật liệu', 'keywords': ['mã nguyên vật liệu', 'mã nvl', 'mã vật tư', 'mã hàng', 'item', 'code'], 'expected_type': 'code', 'default_idx': 0},
                    {'label': 'Tên nguyên vật liệu', 'keywords': ['tên nguyên vật liệu', 'tên nvl', 'tên vật tư', 'tên hàng', 'description'], 'expected_type': 'text', 'default_idx': 2},
                    {'label': 'Tồn kho thực tế', 'keywords': ['tồn', 'số lượng', 'sl', 'khả dụng', 'on hand', 'stock'], 'expected_type': 'decimal', 'default_idx': 1},
                ]

                don_hang_cols = smart_detect_columns(df_don_hang, DON_HANG_ROLE_SPECS, 'Đơn đặt hàng', column_detection_log)
                col_dh_ma = don_hang_cols['Mã sản phẩm']
                col_dh_ten = don_hang_cols['Tên sản phẩm']
                col_dh_sl = don_hang_cols['Số lượng đặt hàng']

                # Cột Ưu tiên HOT là tùy chọn: chỉ nhận khi khớp đúng từ khóa, không đoán theo nội dung/vị trí
                # (tránh gán nhầm một cột bất kỳ thành cột ưu tiên rồi biến mọi đơn hàng thành "HOT")
                col_dh_uu_tien, _ = find_column_by_keywords(df_don_hang, ['ưu tiên', 'hot', 'priority'], None)
                column_detection_log.append({
                    'File': 'Đơn đặt hàng', 'Vai trò': 'Ưu tiên HOT (tùy chọn)',
                    'Cột nhận diện': col_dh_uu_tien if col_dh_uu_tien is not None else '(không có → mặc định không ưu tiên)',
                    'Cách nhận diện': 'Khớp từ khóa' if col_dh_uu_tien is not None else '—'
                })

                bom_cols = smart_detect_columns(df_bom, BOM_ROLE_SPECS, 'BOM', column_detection_log)
                col_bom_ma = bom_cols['Mã sản phẩm']
                col_bom_ma_nvl = bom_cols['Mã nguyên vật liệu']
                col_bom_ten_nvl = bom_cols['Tên nguyên vật liệu']
                col_bom_dm = bom_cols['Định mức (1 SP)']

                ton_cols = smart_detect_columns(df_ton_kho, TON_ROLE_SPECS, 'Tồn kho', column_detection_log)
                col_ton_ma = ton_cols['Mã nguyên vật liệu']
                col_ton_sl = ton_cols['Tồn kho thực tế']
                col_ton_ten = ton_cols['Tên nguyên vật liệu']

                # --- HIỂN THỊ MINH BẠCH CỘT ĐÃ NHẬN DIỆN ĐỂ NGƯỜI DÙNG TỰ KIỂM TRA ---
                df_detection_log = pd.DataFrame(column_detection_log)
                has_guess = (df_detection_log['Cách nhận diện'] == 'Đoán theo nội dung cột').any()
                has_missing = (df_detection_log['Cột nhận diện'] == '⚠️ Không tìm thấy').any()
                with st.expander("🔍 Cột dữ liệu được hệ thống nhận diện (bấm để kiểm tra)", expanded=(has_guess or has_missing)):
                    if has_missing:
                        st.error("Có vai trò dữ liệu KHÔNG tìm được cột phù hợp — kết quả liên quan sẽ không chính xác. Vui lòng kiểm tra lại file gốc.")
                    elif has_guess:
                        st.warning("Một số cột không khớp được từ khóa tiêu đề (thường do file bị lỗi font/mất dấu tiếng Việt) nên hệ thống đã tự đoán theo NỘI DUNG dữ liệu trong cột (số/chữ) thay vì đoán mù theo vị trí. Vui lòng đối chiếu với file gốc trước khi tin kết quả bên dưới.")
                    show_filterable_table(df_detection_log, key="grid_detection_log", height=200)

                # Đồng bộ cấu trúc dữ liệu tạm thời
                df_dh_clean = df_don_hang.copy().rename(columns={col_dh_ma: 'KEY_SAN_PHAM', col_dh_ten: 'Tên Sản Phẩm', col_dh_sl: 'Số lượng đơn đặt hàng'})

                # Xử lý cột ưu tiên HOT
                if col_dh_uu_tien is None or col_dh_uu_tien not in df_dh_clean.columns:
                    df_dh_clean['Ưu Tiên HOT'] = 0
                else:
                    df_dh_clean = df_dh_clean.rename(columns={col_dh_uu_tien: 'temp_priority'})
                    df_dh_clean['Ưu Tiên HOT'] = df_dh_clean['temp_priority'].apply(lambda x: 1 if pd.notna(x) and str(x).strip() != '' and str(x).strip() != '0' else 0)
                    df_dh_clean = df_dh_clean.drop(columns=['temp_priority'])

                df_bom_clean = df_bom.copy().rename(columns={col_bom_ma: 'KEY_SAN_PHAM', col_bom_ma_nvl: 'KEY_NVL', col_bom_ten_nvl: 'Tên Nguyên Vật Liệu', col_bom_dm: 'Định mức (1 SP)'})

                # Tạo bản sao sạch cho file Tồn Kho kèm Tên để dự phòng bổ sung chữ
                df_ton_clean = df_ton_kho.copy().rename(columns={col_ton_ma: 'KEY_NVL', col_ton_sl: 'Tổng tồn kho thực tế'})
                if col_ton_ten in df_ton_kho.columns and col_ton_ten != col_ton_ma:
                    df_ton_clean = df_ton_clean.rename(columns={col_ton_ten: 'Tên NVL Kho'})
                else:
                    df_ton_clean['Tên NVL Kho'] = ""

                # Chuẩn hóa văn bản mã sạch viết thường để khớp nối chính xác
                for df_target, col_target in [(df_dh_clean, 'KEY_SAN_PHAM'), (df_bom_clean, 'KEY_SAN_PHAM'), (df_bom_clean, 'KEY_NVL'), (df_ton_clean, 'KEY_NVL')]:
                    df_target[col_target] = clean_key_series(df_target[col_target])

                # Ép kiểu dữ liệu số an toàn
                df_dh_clean['Số lượng đơn đặt hàng'] = parse_vn_numeric_series(df_dh_clean['Số lượng đơn đặt hàng']).fillna(0)
                df_bom_clean['Định mức (1 SP)'] = parse_vn_numeric_series(df_bom_clean['Định mức (1 SP)']).fillna(0)
                df_ton_clean['Tổng tồn kho thực tế'] = parse_vn_numeric_series(df_ton_clean['Tổng tồn kho thực tế']).fillna(0)

                # --- 🔥 ĐÁNH DẤU THÊM ĐƠN ƯU TIÊN NGAY TRONG APP (dùng khi đơn hàng mới chưa biết trước hàng nào gấp) ---
                st.markdown("#### 🔥 Đánh dấu Sản phẩm Ưu tiên (tùy chọn)")
                col_hot_a, col_hot_b = st.columns(2)
                with col_hot_a:
                    danh_sach_sp = sorted(df_dh_clean['KEY_SAN_PHAM'].str.upper().unique().tolist())
                    extra_hot_products = st.multiselect(
                        "Chọn nhanh Mã Sản Phẩm cần ưu tiên",
                        options=danh_sach_sp,
                        key="extra_hot_products"
                    )
                with col_hot_b:
                    file_hot_products = st.file_uploader(
                        "Hoặc tải file danh sách Mã Sản Phẩm cần ưu tiên",
                        type=['csv', 'xlsx'], key="hot_products_file"
                    )
                extra_hot_set = {x.strip().lower() for x in extra_hot_products}
                extra_hot_set |= load_code_list_from_file(
                    file_hot_products, ['mã sản phẩm', 'mã sp', 'mã thành phẩm', 'mã tp', 'product code']
                )
                if extra_hot_set:
                    df_dh_clean.loc[df_dh_clean['KEY_SAN_PHAM'].isin(extra_hot_set), 'Ưu Tiên HOT'] = 1

                # --- TRÍCH XUẤT DANH MỤC TOÀN BỘ NVL TỪ BOM GỐC ---
                df_all_nvl_from_bom = df_bom_clean[['KEY_NVL', 'Tên Nguyên Vật Liệu']].dropna(subset=['KEY_NVL']).drop_duplicates(subset=['KEY_NVL'])
                df_all_nvl_from_bom = df_all_nvl_from_bom[df_all_nvl_from_bom['KEY_NVL'] != '']

                # --- 🔀 CHỌN NVL CẦN CHIA THEO TỶ LỆ CHO NHIỀU SẢN PHẨM (vd Ginasul 68G) ---
                st.markdown("#### 🔀 NVL Chia Theo Tỷ lệ (tùy chọn)")
                st.markdown("Mặc định hệ thống phân bổ NVL để **tối đa SỐ LƯỢNG sản phẩm được đủ 100%** theo BOM. Riêng với các NVL bạn chọn/tải lên dưới đây, hệ thống sẽ **chia theo tỷ lệ nhu cầu** cho tất cả sản phẩm đang cần dùng, để nhiều sản phẩm cùng có một phần nguyên liệu để sản xuất (mỗi sản phẩm được bao nhiêu tùy theo nhu cầu và tồn kho).")
                df_nvl_options = df_all_nvl_from_bom.copy()
                df_nvl_options['label'] = df_nvl_options['KEY_NVL'].str.upper() + ' - ' + df_nvl_options['Tên Nguyên Vật Liệu'].astype(str)
                col_ctl_a, col_ctl_b = st.columns(2)
                with col_ctl_a:
                    chia_ty_le_labels = st.multiselect(
                        "Chọn nhanh Mã NVL cần chia theo tỷ lệ",
                        options=sorted(df_nvl_options['label'].tolist()),
                        key="chia_ty_le_nvl"
                    )
                with col_ctl_b:
                    file_chia_ty_le = st.file_uploader(
                        "Hoặc tải file danh sách Mã NVL cần chia theo tỷ lệ",
                        type=['csv', 'xlsx'], key="chia_ty_le_nvl_file"
                    )
                chia_ty_le_nvl_set = set(df_nvl_options.loc[df_nvl_options['label'].isin(chia_ty_le_labels), 'KEY_NVL'])
                chia_ty_le_nvl_set |= load_code_list_from_file(
                    file_chia_ty_le, ['mã nguyên vật liệu', 'mã nvl', 'mã vật tư', 'item code', 'code']
                )

                # --- SẮP XẾP THEO THỨ TỰ ƯU TIÊN HOT ORDER ---
                df_bom_weight = df_bom_clean.groupby('KEY_SAN_PHAM')['Định mức (1 SP)'].sum().reset_index().rename(columns={'Định mức (1 SP)': 'BOM_WEIGHT'})
                df_dh_priority = pd.merge(df_dh_clean, df_bom_weight, on='KEY_SAN_PHAM', how='left').fillna(9999)
                df_dh_priority = df_dh_priority.sort_values(by=['Ưu Tiên HOT', 'BOM_WEIGHT', 'Số lượng đơn đặt hàng'], ascending=[False, True, True]).drop(columns=['BOM_WEIGHT'])

                # --- KẾT NỐI DỮ LIỆU ĐA CHIỀU ---
                df_merge = pd.merge(df_dh_priority, df_bom_clean, on='KEY_SAN_PHAM', how='left')
                df_merge['Tổng nhu cầu'] = df_merge['Số lượng đơn đặt hàng'] * df_merge['Định mức (1 SP)']

                # Tạo bản lưu từ điển tồn kho khả dụng theo từng mã NVL
                stock_pool = df_ton_clean.set_index('KEY_NVL')['Tổng tồn kho thực tế'].to_dict()

                # --- PHÂN BỔ TỒN KHO: TỐI ĐA SỐ SẢN PHẨM ĐƯỢC ĐỦ 100% ---
                # Tầng 1 (Ưu Tiên HOT = 1) được cấp đủ 100% nhu cầu trước, Tầng 2 (đơn thường) dùng phần tồn kho còn lại.
                # Dùng hàm dùng chung allocate_stock_maximize_completed_orders (xem định nghĩa phía trên).
                df_merge = allocate_stock_maximize_completed_orders(
                    df_merge, stock_pool, chia_ty_le_nvl_set=chia_ty_le_nvl_set, priority_col='Ưu Tiên HOT'
                )

                # Ép giá trị thiếu hụt thành SỐ ÂM (Phân bổ - Nhu cầu) để báo cáo chi tiết đơn
                df_merge['Thiếu hụt đơn lẻ (Số âm)'] = df_merge['Tồn kho phân bổ'] - df_merge['Tổng nhu cầu']
                _du_dung_sai_bbc2 = df_merge.apply(
                    lambda r: is_within_bbc2_tolerance(r['KEY_NVL'], r['Tồn kho phân bổ'], r['Tổng nhu cầu']), axis=1
                )
                df_merge.loc[_du_dung_sai_bbc2, 'Thiếu hụt đơn lẻ (Số âm)'] = 0
                df_merge['Thiếu hụt đơn lẻ (Số âm)'] = df_merge['Thiếu hụt đơn lẻ (Số âm)'].apply(lambda x: x if x < 0 else 0)

                # Thêm cột tổng tồn kho thực tế gốc ban đầu vào bảng chi tiết
                df_final_merge = pd.merge(df_merge, df_ton_clean, on='KEY_NVL', how='left')
                df_final_merge['Tổng tồn kho thực tế'] = df_final_merge['Tổng tồn kho thực tế'].fillna(0)

                # --- 🚀 THUẬT TOÁN TÍNH TOÁN SẢN XUẤT KHẢ THI (BỎ QUA NƯỚC TINH KHIẾT) ---
                def calc_max_buildable(r):
                    dm = r['Định mức (1 SP)']
                    allocated = r['Tồn kho phân bổ']
                    order_qty = r['Số lượng đơn đặt hàng']
                    nvl_id = str(r['KEY_NVL'])
                    ten_nvl_str = str(r['Tên Nguyên Vật Liệu']).lower()

                    if is_unlimited_stock_material(nvl_id, ten_nvl_str) or dm <= 0:
                        return order_qty

                    nhu_cau = r['Tổng nhu cầu']
                    if nhu_cau > 0 and (allocated >= nhu_cau or is_within_bbc2_tolerance(nvl_id, allocated, nhu_cau)):
                        return order_qty

                    return allocated / dm

                df_final_merge['Max_Buildable_Line'] = df_final_merge.apply(calc_max_buildable, axis=1)

                # Tìm nút thắt cổ chai nhỏ nhất (chỉ xét những dòng có Mã NVL hợp lệ)
                df_valid_lines = df_final_merge[df_final_merge['KEY_NVL'].notna() & (df_final_merge['KEY_NVL'] != '')].copy()

                if not df_valid_lines.empty:
                    df_line_min = df_valid_lines.groupby('KEY_SAN_PHAM')['Max_Buildable_Line'].min().reset_index()
                else:
                    df_line_min = pd.DataFrame(columns=['KEY_SAN_PHAM', 'Max_Buildable_Line'])

                df_line_min['KEY_SAN_PHAM'] = df_line_min['KEY_SAN_PHAM'].astype(str)

                # Khớp lại với danh sách đơn hàng gốc để đảm bảo KHÔNG mất bất kỳ sản phẩm nào
                df_dh_priority['KEY_SAN_PHAM'] = df_dh_priority['KEY_SAN_PHAM'].astype(str)
                df_build_check = pd.merge(df_dh_priority, df_line_min, on='KEY_SAN_PHAM', how='left')

                df_build_check['Max_Buildable_Line'] = df_build_check['Max_Buildable_Line'].fillna(df_build_check['Số lượng đơn đặt hàng'])

                # Lấy phần nguyên an toàn cho xưởng sản xuất
                df_build_check['Số lượng có thể sản xuất ngay'] = df_build_check['Max_Buildable_Line'].apply(lambda x: int(np.floor(x)) if (pd.notna(x) and x != 9999) else 0)
                df_build_check['Số lượng có thể sản xuất ngay'] = df_build_check.apply(lambda r: min(max(0, r['Số lượng có thể sản xuất ngay']), r['Số lượng đơn đặt hàng']), axis=1)

                # Trạng thái OK/Thiếu
                def get_status_text(r):
                    if r['Số lượng đơn đặt hàng'] <= 0:
                        return "OK"
                    if r['Số lượng có thể sản xuất ngay'] >= r['Số lượng đơn đặt hàng']:
                        return "OK"
                    return "Thiếu"

                df_build_check['Trạng thái'] = df_build_check.apply(get_status_text, axis=1)

                df_san_pham_du = df_build_check.sort_values(by=['Ưu Tiên HOT', 'Số lượng có thể sản xuất ngay'], ascending=[False, False]).copy()
                df_san_pham_du['KEY_SAN_PHAM'] = df_san_pham_du['KEY_SAN_PHAM'].str.upper()
                df_san_pham_du = df_san_pham_du[['Ưu Tiên HOT', 'KEY_SAN_PHAM', 'Tên Sản Phẩm', 'Số lượng đơn đặt hàng', 'Số lượng có thể sản xuất ngay', 'Trạng thái']]
                df_san_pham_du.columns = ['Ưu Tiên HOT', 'Mã Sản Phẩm', 'Tên Sản Phẩm', 'Số lượng đơn đặt hàng', 'Số lượng có thể sản xuất ngay', 'Trạng thái']

                # Chuẩn hóa viết hoa mã hàng cho bảng chi tiết Tab 2
                df_final_merge['KEY_SAN_PHAM'] = df_final_merge['KEY_SAN_PHAM'].str.upper()
                df_final_merge['KEY_NVL'] = df_final_merge['KEY_NVL'].str.upper()

                df_final = df_final_merge.rename(columns={'KEY_SAN_PHAM': 'Mã Sản Phẩm', 'KEY_NVL': 'Mã Nguyên Vật Liệu'})
                df_final = df_final[df_final['Mã Nguyên Vật Liệu'].notna() & (df_final['Mã Nguyên Vật Liệu'] != 'NAN')]
                df_final['Ngày về'] = pd.NaT  # sẽ được điền ở mục 3 sau khi tải file Ngày về (nếu có)

                display_cols = [
                    'Ưu Tiên HOT', 'Mã Sản Phẩm', 'Tên Sản Phẩm', 'Số lượng đơn đặt hàng',
                    'Mã Nguyên Vật Liệu', 'Tên Nguyên Vật Liệu', 'Định mức (1 SP)',
                    'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Tồn kho phân bổ', 'Thiếu hụt đơn lẻ (Số âm)', 'Ngày về'
                ]
                df_final = df_final[display_cols]

                # Nếu hoàn toàn không còn tồn kho để phân bổ (Tồn kho phân bổ = 0) trong khi vẫn cần dùng,
                # hiển thị Tồn kho phân bổ dưới dạng SỐ ÂM (bằng đúng số lượng còn thiếu) để cảnh báo rõ ràng,
                # thay vì hiện 0 gây hiểu nhầm là dòng này không cần NVL. Chỉ áp dụng cho bảng hiển thị/Excel,
                # không ảnh hưởng tới tính toán Kế hoạch sản xuất khả thi (đã tính xong ở df_final_merge phía trên).
                het_hang_mask = (df_final['Tồn kho phân bổ'] == 0) & (df_final['Tổng nhu cầu'] > 0)
                df_final.loc[het_hang_mask, 'Tồn kho phân bổ'] = -df_final.loc[het_hang_mask, 'Tổng nhu cầu']

                # --- 🔥 THAY ĐỔI CHIẾN LƯỢC: SỬ DỤNG OUTER JOIN ĐỂ HIỂN THỊ 100% KHÔNG BỎ SÓT TỒN KHO ---
                df_calc_demand = df_final.groupby('Mã Nguyên Vật Liệu')['Tổng nhu cầu'].sum().reset_index()
                df_all_nvl_from_bom['KEY_NVL'] = df_all_nvl_from_bom['KEY_NVL'].str.upper()

                # Bước 1: Gộp danh mục BOM với Tổng nhu cầu phát sinh
                df_bom_with_demand = pd.merge(df_all_nvl_from_bom, df_calc_demand, left_on='KEY_NVL', right_on='Mã Nguyên Vật Liệu', how='left').drop(columns=['Mã Nguyên Vật Liệu'])

                # Bước 2: Dùng OUTER JOIN kết nối với File Tồn Kho Thực Tế để ôm trọn vẹn cả những mã có trong Kho nhưng không có trong BOM
                df_ton_clean['KEY_NVL'] = df_ton_clean['KEY_NVL'].str.upper()
                df_tong_hop_nvl = pd.merge(df_bom_with_demand, df_ton_clean, on='KEY_NVL', how='outer')

                # Điền giá trị trống mặc định bằng 0 để tránh lỗi giao diện hiển thị
                df_tong_hop_nvl['Tổng nhu cầu'] = df_tong_hop_nvl['Tổng nhu cầu'].fillna(0)
                df_tong_hop_nvl['Tổng tồn kho thực tế'] = df_tong_hop_nvl['Tổng tồn kho thực tế'].fillna(0)

                # Đồng bộ cột tên Nguyên Vật Liệu (nếu rỗng trong BOM thì lấy tên từ file kho)
                df_tong_hop_nvl['Tên Nguyên Vật Liệu'] = df_tong_hop_nvl['Tên Nguyên Vật Liệu'].fillna(df_tong_hop_nvl['Tên NVL Kho'])
                df_tong_hop_nvl['Tên Nguyên Vật Liệu'] = df_tong_hop_nvl['Tên Nguyên Vật Liệu'].apply(lambda x: "Chưa xác định tên" if (pd.isna(x) or str(x).strip() == "") else x)

                # Tính toán Cân đối kho (Tồn kho - Nhu cầu)
                df_tong_hop_nvl['Cân đối kho (Thiếu hụt / Dự trữ)'] = df_tong_hop_nvl['Tổng tồn kho thực tế'] - df_tong_hop_nvl['Tổng nhu cầu']

                # Chọn lọc các cột hiển thị và sắp xếp thông minh
                df_tong_hop_nvl = df_tong_hop_nvl[['KEY_NVL', 'Tên Nguyên Vật Liệu', 'Tổng tồn kho thực tế', 'Tổng nhu cầu', 'Cân đối kho (Thiếu hụt / Dự trữ)']]
                df_tong_hop_nvl.columns = ['Mã NVL', 'Tên Nguyên Vật Liệu', 'Tổng Tồn Kho Gốc', 'Tổng Nhu Cầu Sản Xuất', 'Cân đối kho (Thiếu hụt / Dự trữ)']
                df_tong_hop_nvl = df_tong_hop_nvl.sort_values(by=['Tổng Nhu Cầu Sản Xuất', 'Tổng Tồn Kho Gốc'], ascending=[False, False])

                # ----------------- GIAO DIỆN HIỂN THỊ KẾT QUẢ THEO CÁC TAB (bôi màu qua AgGrid, xem show_filterable_table) -----------------
                st.header("2. Kết quả Phân bổ")

                tab1, tab2, tab3 = st.tabs(["📊 Tổng Hợp Vật Tư", "📋 Phân Bổ Chi Tiết", "✅ Kế Hoạch Sản Xuất"])

                # --- 3. BƯỚC TIẾP THEO: BỔ SUNG NGÀY VỀ CHO CÁC NVL ĐANG THIẾU (SAU KHI ĐÃ CÓ KẾT QUẢ THIẾU HỤT Ở TRÊN) ---
                st.header("3. Ngày về NVL Thiếu (tùy chọn)")
                st.markdown("Dựa trên danh sách NVL đang **thiếu** ở bảng 'Tổng Hợp Vật Tư' phía trên, tải lên file Ngày về (gồm cột Mã NVL và Ngày về) để hệ thống tự động tính lại và cập nhật các cột ngày về vào các bảng bên dưới, không cần tải lại 3 file ban đầu.")
                file_ngay_ve = st.file_uploader("Chọn file Ngày về NVL thiếu", type=['csv', 'xlsx'], key="ngay_ve")
                ngay_ve_map = load_ngay_ve_map(file_ngay_ve)

                # --- BỔ SUNG CỘT NGÀY VỀ VÀO BẢNG TỔNG HỢP VẬT TƯ (theo từng mã NVL, có ngày nào hiện ngày đó) ---
                df_tong_hop_nvl['Ngày về'] = df_tong_hop_nvl['Mã NVL'].map(ngay_ve_map)
                df_tong_hop_nvl['Ngày về'] = pd.to_datetime(df_tong_hop_nvl['Ngày về'], errors='coerce').dt.strftime('%d/%m/%Y').fillna('—')

                with tab1:
                    st.markdown("### 📊 Tổng hợp Nhu cầu Vật tư")
                    st.info("💡 **Cập nhật:** Bảng hiện tại đã hiển thị toàn vẹn 100% tất cả các mã vật tư từ file Kho và file BOM của bạn. Kể cả các mã hàng đang nằm yên ở trong kho và không có nhu cầu sử dụng ở đợt này thì số lượng tồn thực tế của chúng vẫn được hiển thị đầy đủ. Cột **Ngày về** lấy theo file đã tải ở mục 3 bên dưới (nếu có).")
                    show_filterable_table(
                        df_tong_hop_nvl, key="grid_tong_hop",
                        numeric_cols=['Tổng Tồn Kho Gốc', 'Tổng Nhu Cầu Sản Xuất', 'Cân đối kho (Thiếu hụt / Dự trữ)'],
                        negative_cols=['Cân đối kho (Thiếu hụt / Dự trữ)'],
                        checklist_cols=['Mã NVL', 'Tên Nguyên Vật Liệu'],
                    )

                # --- BỔ SUNG CỘT NGÀY VỀ VÀO BẢNG PHÂN BỔ CHI TIẾT (theo từng mã NVL của từng dòng) ---
                df_final['Ngày về'] = df_final['Mã Nguyên Vật Liệu'].map(ngay_ve_map)
                df_final['Ngày về'] = pd.to_datetime(df_final['Ngày về'], errors='coerce').dt.strftime('%d/%m/%Y').fillna('—')

                with tab2:
                    st.markdown("### 📋 Phân bổ Chi tiết Đơn hàng")
                    st.markdown("Nền đỏ = đơn hàng Ưu Tiên HOT. Cột **Ngày về** lấy theo file đã tải ở mục 3 bên trên (nếu có), theo từng mã NVL của dòng đó.")
                    show_filterable_table(
                        df_final, key="grid_chi_tiet",
                        numeric_cols=['Số lượng đơn đặt hàng', 'Định mức (1 SP)', 'Tổng nhu cầu', 'Tổng tồn kho thực tế', 'Tồn kho phân bổ', 'Thiếu hụt đơn lẻ (Số âm)'],
                        negative_cols=['Thiếu hụt đơn lẻ (Số âm)'],
                        shortfall_target_col='Tồn kho phân bổ', shortfall_ref_col='Thiếu hụt đơn lẻ (Số âm)',
                        row_style_js=ROW_STYLE_HOT_JS,
                        checklist_cols=['Mã Sản Phẩm', 'Mã Nguyên Vật Liệu'],
                    )

                # --- 📅 TÍNH NGÀY VỀ NGUYÊN LIỆU / BAO BÌ CẤP 1 / BAO BÌ CẤP 2 VÀO KHSX KHẢ THI ---
                # (classify_nvl_type/NGAY_VE_COLS/max_ngay_ve_neu_du dùng chung đã định nghĩa ở đầu file)
                # NVL "thiếu" = cân đối kho toàn hệ thống âm (từ bảng Tổng Hợp Vật Tư), trừ các NVL luôn coi là đủ 100% (vd Nước tinh khiết)
                is_unlimited_mask = df_tong_hop_nvl.apply(
                    lambda r: is_unlimited_stock_material(str(r['Mã NVL']).strip().lower(), str(r['Tên Nguyên Vật Liệu']).lower()),
                    axis=1
                )
                _bbc2_du_dung_sai_tonghop = df_tong_hop_nvl.apply(
                    lambda r: is_within_bbc2_tolerance(r['Mã NVL'], r['Tổng Tồn Kho Gốc'], r['Tổng Nhu Cầu Sản Xuất']), axis=1
                )
                thieu_nvl_set = set(df_tong_hop_nvl.loc[
                    (df_tong_hop_nvl['Cân đối kho (Thiếu hụt / Dự trữ)'] < 0) & (~is_unlimited_mask) & (~_bbc2_du_dung_sai_tonghop),
                    'Mã NVL'
                ])

                df_bom_thieu = df_bom_clean[['KEY_SAN_PHAM', 'KEY_NVL']].drop_duplicates().copy()
                df_bom_thieu['KEY_SAN_PHAM'] = df_bom_thieu['KEY_SAN_PHAM'].str.upper()
                df_bom_thieu['KEY_NVL'] = df_bom_thieu['KEY_NVL'].str.upper()
                df_bom_thieu = df_bom_thieu[df_bom_thieu['KEY_NVL'].isin(thieu_nvl_set)].copy()
                df_bom_thieu['Loại NVL'] = df_bom_thieu['KEY_NVL'].apply(classify_nvl_type)
                df_bom_thieu = df_bom_thieu.dropna(subset=['Loại NVL'])
                df_bom_thieu['Ngày về'] = df_bom_thieu['KEY_NVL'].map(ngay_ve_map)

                if not df_bom_thieu.empty:
                    df_ngay_ve_pivot = df_bom_thieu.groupby(['KEY_SAN_PHAM', 'Loại NVL'])['Ngày về'].agg(max_ngay_ve_neu_du).reset_index()
                    df_ngay_ve_wide = df_ngay_ve_pivot.pivot(index='KEY_SAN_PHAM', columns='Loại NVL', values='Ngày về').reset_index()
                else:
                    df_ngay_ve_wide = pd.DataFrame(columns=['KEY_SAN_PHAM'])
                for c in NGAY_VE_COLS:
                    if c not in df_ngay_ve_wide.columns:
                        df_ngay_ve_wide[c] = pd.NaT

                df_san_pham_du = pd.merge(df_san_pham_du, df_ngay_ve_wide, left_on='Mã Sản Phẩm', right_on='KEY_SAN_PHAM', how='left')
                df_san_pham_du = df_san_pham_du.drop(columns=['KEY_SAN_PHAM'], errors='ignore')

                # Toàn bộ danh mục NVL trong BOM của sản phẩm (KHÔNG lọc theo thiếu) để phân biệt "có NVL loại này
                # và đã đủ hàng" (OK thật) với "BOM không hề có mã nào thuộc loại này cho sản phẩm này" (không rõ,
                # theo yêu cầu người dùng phải mặc định 'Chưa có ngày về' thay vì 'OK').
                df_bom_all_categories = df_bom_clean[['KEY_SAN_PHAM', 'KEY_NVL']].drop_duplicates().copy()
                df_bom_all_categories['KEY_SAN_PHAM'] = df_bom_all_categories['KEY_SAN_PHAM'].str.upper()
                df_bom_all_categories['KEY_NVL'] = df_bom_all_categories['KEY_NVL'].str.upper()
                df_bom_all_categories['Loại NVL'] = df_bom_all_categories['KEY_NVL'].apply(classify_nvl_type)
                df_bom_all_categories = df_bom_all_categories.dropna(subset=['Loại NVL'])
                df_category_exists = df_bom_all_categories[['KEY_SAN_PHAM', 'Loại NVL']].drop_duplicates()

                # Sản phẩm có mã NVL thiếu thuộc loại đó -> hiển thị ngày về muộn nhất, hoặc 'Chưa có ngày về' nếu
                # vẫn thiếu nhưng chưa rõ ngày về. Sản phẩm KHÔNG thiếu mã nào nhưng CÓ mã thuộc loại đó trong BOM
                # -> "OK". Sản phẩm KHÔNG CÓ mã nào thuộc loại đó trong BOM -> 'Chưa có ngày về'.
                df_category_present = df_bom_thieu[['KEY_SAN_PHAM', 'Loại NVL']].drop_duplicates()
                for c in NGAY_VE_COLS:
                    present_set_c = set(df_category_present.loc[df_category_present['Loại NVL'] == c, 'KEY_SAN_PHAM'])
                    exists_set_c = set(df_category_exists.loc[df_category_exists['Loại NVL'] == c, 'KEY_SAN_PHAM'])
                    date_str = pd.to_datetime(df_san_pham_du[c], errors='coerce').dt.strftime('%d/%m/%Y')
                    is_thieu = df_san_pham_du['Mã Sản Phẩm'].isin(present_set_c)
                    has_any = df_san_pham_du['Mã Sản Phẩm'].isin(exists_set_c)
                    df_san_pham_du[c] = np.select(
                        [is_thieu, has_any],
                        [date_str.fillna('Chưa có ngày về'), 'OK'],
                        default='Chưa có ngày về'
                    )

                # Cảnh báo các mã NVL đang thiếu nhưng chưa có ngày về trong file đã tải lên
                missing_ngay_ve_codes = sort_codes_by_category(set(df_bom_thieu['KEY_NVL']) - set(ngay_ve_map.keys()))

                with tab3:
                    st.markdown("### ✅ Kế hoạch Sản xuất Khả thi")
                    st.markdown("Các cột **Ngày về** lấy theo ngày về **muộn nhất** trong số các NVL đang thiếu (theo BOM) của từng loại: Nguyên liệu (mã đầu 2,3), Bao bì cấp 1 (mã đầu 4), Bao bì cấp 2 (mã đầu 5). Tải file ở mục 3 phía trên để cập nhật các cột này.")
                    if file_ngay_ve is None:
                        st.info("💡 Chưa tải file Ngày về NVL thiếu (mục 3 phía trên) nên các cột ngày về đang hiển thị '—'.")
                    elif missing_ngay_ve_codes:
                        st.warning(f"⚠️ Còn {len(missing_ngay_ve_codes)} mã NVL đang thiếu nhưng chưa có ngày về trong file đã tải: {', '.join(missing_ngay_ve_codes[:20])}{' ...' if len(missing_ngay_ve_codes) > 20 else ''}")
                    show_filterable_table(
                        df_san_pham_du, key="grid_sp_du",
                        numeric_cols=['Số lượng đơn đặt hàng', 'Số lượng có thể sản xuất ngay'],
                        row_style_js=ROW_STYLE_HOT_JS,
                        checklist_cols=['Mã Sản Phẩm'],
                    )

                # --- XUẤT FILE EXCEL ĐA SHEET CHUẨN XỊN ---
                buffer = io.BytesIO()
                with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
                    df_tong_hop_nvl.to_excel(writer, sheet_name='Tong_Hop_Nhu_Cau_NVL', index=False)
                    df_final.to_excel(writer, sheet_name='Phan_bo_cuon_chieu', index=False)
                    df_san_pham_du.to_excel(writer, sheet_name='Ke_Hoach_San_Xuat_Kha_Thi', index=False)

                st.download_button(
                    label="📥 Tải Bảng Kết Quả Đa Sheet Về Excel",
                    data=buffer.getvalue(),
                    file_name="Ket_qua_vattu_va_ke_hoach_san_xuat.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

            except Exception as e:
                st.error(f"Có lỗi xảy ra trong quá trình tính toán phân bổ: {e}")
    else:
        st.info("💡 Hãy tải đầy đủ cả 3 file dữ liệu lên phía trên để hệ thống tự động xử lý nhé!")