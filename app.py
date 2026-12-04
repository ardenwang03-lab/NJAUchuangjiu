import hashlib
import io
import os
import re

import streamlit as st
from docx import Document

from core.batch import format_batch
from core.credit import build_application_docx, build_summary_docx
from core.employment import build_final_docx as build_employment_docx
from core.employment import iter_blocks as employment_blocks
from core.interview import build_final_docx as build_interview_docx
from core.interview import iter_blocks as interview_blocks
from core.llm import (
    DEFAULT_MODEL,
    extract_activity_fields,
    organize_activity,
    organize_employment,
    organize_interview,
)
from core.template_builder import build_template_docx

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

st.set_page_config(
    page_title="食光排版助手",
    page_icon="📝",
    layout="centered",
)

st.markdown(
    """
    <style>
    :root {
        --sg-blue: #2563EB;
        --sg-green: #16A34A;
        --sg-yellow: #CA8A04;
        --sg-orange: #EA580C;
        --sg-red: #DC2626;
    }

    .stApp { background-color: #FFFFFF; }

    /* 主标题下的五色点缀条 */
    .stApp h1::after {
        content: "";
        display: block;
        width: 76px;
        height: 4px;
        margin-top: 10px;
        border-radius: 2px;
        background: linear-gradient(
            90deg,
            var(--sg-blue) 0%,
            var(--sg-green) 25%,
            #EAB308 50%,
            var(--sg-orange) 75%,
            var(--sg-red) 100%
        );
    }

    /* 标签页：蓝色选中 */
    div[data-testid="stTabs"] button[role="tab"] { color: #4B5563; }
    div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { color: var(--sg-blue); }
    div[data-testid="stTabs"] div[data-baseweb="tab-highlight"] { background-color: var(--sg-blue); }
    div[data-testid="stTabs"] div[data-baseweb="tab-border"] { background-color: #E5E7EB; }

    /* 主按钮：蓝色 */
    .stButton > button[kind="primary"] {
        background-color: var(--sg-blue);
        border: 1px solid var(--sg-blue);
    }
    .stButton > button[kind="primary"]:hover {
        background-color: #1D4ED8;
        border-color: #1D4ED8;
    }

    /* 下载按钮：橙色 */
    [data-testid="stDownloadButton"] > button {
        background-color: #FFF7ED;
        color: #C2410C;
        border: 1px solid #FDBA74;
        border-radius: 8px;
        font-weight: 600;
    }
    [data-testid="stDownloadButton"] > button:hover {
        background-color: #FFEDD5;
        color: #9A3412;
        border-color: #FB923C;
    }

    /* 上传区 */
    [data-testid="stFileUploaderDropzone"] {
        background-color: #F8FAFC;
        border: 1.5px dashed #93C5FD;
        border-radius: 10px;
    }

    /* 提示框与卡片 */
    [data-testid="stAlert"] { border-radius: 8px; }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 12px;
        border-color: #E5E7EB;
    }

    /* 侧边栏 */
    [data-testid="stSidebar"] > div:first-child { background-color: #F7F9FC; }

    /* 输入框聚焦 */
    .stTextInput input:focus,
    .stTextArea textarea:focus {
        border-color: var(--sg-blue) !important;
        box-shadow: 0 0 0 1px var(--sg-blue) !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def secret(name, default=""):
    try:
        return st.secrets.get(name, default) or default
    except Exception:
        return default


def check_password():
    password = str(secret("APP_PASSWORD", "")).strip()
    if not password or st.session_state.get("authed"):
        return
    st.title("食光排版助手")
    st.caption("部门内部工具，请输入访问口令")
    entered = st.text_input("访问口令", type="password")
    if st.button("进入", type="primary"):
        if entered == password:
            st.session_state["authed"] = True
            st.rerun()
        else:
            st.error("口令不正确。")
    st.stop()


def get_api_key():
    key = str(secret("ZHIPU_API_KEY", "")).strip() or os.environ.get("ZHIPU_API_KEY", "").strip()
    if key:
        return key
    with st.sidebar:
        st.subheader("智谱 API Key")
        st.caption("本机测试时临时填写；正式部署后在 secrets 中配置。")
        return st.text_input("粘贴 API Key（仅本次会话）", type="password", key="temp_api_key").strip()


def safe_filename(name, fallback):
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", name or "").strip(" ._")
    return (cleaned or fallback)[:40]


def read_uploaded_text(uploaded):
    if uploaded.name.lower().endswith(".docx"):
        doc = Document(io.BytesIO(uploaded.getvalue()))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    return uploaded.getvalue().decode("utf-8", errors="ignore")


def render_blocks(blocks):
    for kind, text in blocks:
        if kind in ("title", "company"):
            st.markdown(f"### {text}")
        elif kind in ("h1", "h2", "section", "qa", "label"):
            st.markdown(f"**{text}**")
        elif kind == "bullet":
            st.write(re.sub(r"^[\s*•●○◦▪▫·\-–—]+", "", text))
        elif kind in ("instruction", "credit"):
            st.caption(text)
        else:
            st.write(text)


check_password()


@st.dialog("食光排版助手 · 快速上手")
def show_guide():
    st.markdown(
        """
        **五个栏目，按稿件类型选择：**

        - **排版导出**：已有 Word 稿件，统一字体、行距和分页，支持批量下载。
        - **智能整理**：粘贴采访稿或招聘信息，AI 整理后直接排版。
        - **学时申请**：生成活动总结和学时申请表；参与名单需另行准备。
        - **模板下载**：下载空白模板，新人照着填即可。
        - **使用说明**：API Key、隐私说明和排版注意事项。

        第一次使用建议先看「使用说明」。AI 整理结果请逐句核对事实。
        """
    )
    if st.button("我知道了", type="primary", use_container_width=True):
        st.rerun()


st.title("食光排版助手")
st.caption("就业食讯 · 食光榜样｜排版、智能整理、学时申请与模板下载")

if not st.session_state.get("guide_seen"):
    st.session_state["guide_seen"] = True
    show_guide()

api_key = get_api_key()

tab_format, tab_smart, tab_credit, tab_template, tab_help = st.tabs(
    ["排版导出", "智能整理", "学时申请", "模板下载", "使用说明"]
)

def upload_size(upload):
    return getattr(upload, "size", None) or len(upload.getvalue())


with tab_format:
    st.caption("已有 Word 稿件：统一字体、行距和分页，可一次处理多个文件并打包下载。")
    with st.expander("本栏目怎么用"):
        st.markdown(
            """
            1. 上传一个或多个 .docx 稿件。
            2. 选择栏目（就业食讯 / 食光榜样），按需保留默认的排版选项。
            3. 点击「开始排版」，完成后逐个下载，或打包下载全部。
            """
        )
    uploads = st.file_uploader(
        "上传 Word 文档（.docx，可多选）",
        type=["docx"],
        accept_multiple_files=True,
        help="可一次选择多个文件；请上传未加密的 .docx，暂不支持 .doc 或 .docm。",
        key="format_upload",
    )

    col1, col2 = st.columns(2)
    with col1:
        channel = st.radio(
            "选择栏目",
            ["就业食讯", "食光榜样"],
            help="请根据稿件实际栏目选择对应模板。",
            key="format_channel",
        )
    with col2:
        st.markdown("**处理原则**")
        st.caption("格式要求优先；样例仅用于补充未明确规定的格式。")

    st.divider()
    st.subheader("排版选项")
    st.checkbox(
        "保留原文内容与段落顺序",
        value=True,
        disabled=True,
        help="工具只处理格式，不主动改写、补写或删减正文。",
    )
    resize_images = st.checkbox("按模板规则处理图片", value=True, key="resize_images")
    auto_detect = st.checkbox("自动识别标题和段落结构", value=True, key="auto_detect")
    st.caption("黄色高亮内容尽量保留原格式；就业食讯中的二维码默认不缩放。")

    if uploads:
        st.success(f"已选择 {len(uploads)} 个文件，排版完成后可逐个下载。")
    else:
        st.info("请先上传 .docx 文件（可多选），再选择栏目并开始排版。")

    signature = "|".join(
        [channel, str(resize_images), str(auto_detect)]
        + [f"{upload.name}:{upload_size(upload)}" for upload in uploads]
    )

    if uploads and st.button(
        f"开始排版（{len(uploads)} 个文件）" if len(uploads) > 1 else "开始排版",
        type="primary",
        use_container_width=True,
        key="format_run",
    ):
        try:
            with st.spinner(f"正在排版 {len(uploads)} 个文件，请稍候……"):
                batch = format_batch(
                    [(upload.name, upload.getvalue()) for upload in uploads],
                    channel,
                    process_images=resize_images,
                    auto_detect=auto_detect,
                )
            st.session_state["format_batch"] = {"signature": signature, **batch}
        except Exception as exc:
            st.error(f"处理失败：{exc}")
            st.info("请确认文件是未加密的 .docx，而不是 .doc 或 .docm。")

    stored = st.session_state.get("format_batch")
    if stored and stored["signature"] != signature:
        st.session_state.pop("format_batch", None)
        stored = None

    if stored:
        st.divider()
        st.subheader("排版结果")
        results = stored["results"]
        errors = stored["errors"]

        if results:
            st.success(f"已完成 {len(results)} 个文件，点击「下载」保存。")
        if errors:
            st.error(f"有 {len(errors)} 个文件处理失败：")
            for item in errors:
                st.write(f"• {item['name']}：{item['error']}")

        token = hashlib.md5(stored["signature"].encode("utf-8")).hexdigest()[:8]
        for index, item in enumerate(results):
            with st.container(border=True):
                left, right = st.columns([3, 1])
                with left:
                    st.markdown(f"**{item['filename']}**")
                    st.caption(f"来源：{item['source']}")
                with right:
                    st.download_button(
                        "下载",
                        data=item["data"],
                        file_name=item["filename"],
                        mime=DOCX_MIME,
                        use_container_width=True,
                        key=f"fmt_dl_{token}_{index}",
                    )
                with st.expander("处理报告"):
                    for line in item["report"]:
                        st.write(f"• {line}")

        if len(results) > 1 and stored.get("zip"):
            st.download_button(
                f"打包下载全部（{len(results)} 个文件）",
                data=stored["zip"],
                file_name=f"{channel}_批量排版_{len(results)}个文件.zip",
                mime="application/zip",
                use_container_width=True,
                key=f"fmt_zip_{token}",
            )

with tab_smart:
    st.subheader("原始稿 → 自动整理并排版")
    st.caption("采访稿整理成《食光榜样》，招聘信息整理成《就业食讯》，再自动套用部门排版。")
    with st.expander("本栏目怎么用"):
        st.markdown(
            """
            1. 先选整理栏目（食光榜样 / 就业食讯）。
            2. 粘贴原文，或上传 .docx / .txt；可填写补充要求。
            3. 点击「开始智能整理」，核对预览后再下载 Word。
            """
        )

    mode = st.radio(
        "整理栏目",
        ["食光榜样（采访稿）", "就业食讯（招聘信息）"],
        horizontal=True,
        key="smart_mode",
    )
    is_interview = mode.startswith("食光")
    mode_key = "role" if is_interview else "job"

    source = st.radio(
        "稿件来源",
        ["粘贴文字", "上传文件"],
        horizontal=True,
        key=f"smart_source_{mode_key}",
    )

    raw_text = ""
    if source == "粘贴文字":
        raw_text = st.text_area(
            "采访原始稿" if is_interview else "招聘信息原文",
            height=260,
            placeholder=(
                "把采访录音转写稿整段粘贴到这里……"
                if is_interview
                else "把招聘网站上的职位信息整段粘贴到这里，可以一次粘贴多家公司……"
            ),
            key=f"smart_raw_{mode_key}",
        )
    else:
        upload = st.file_uploader(
            "上传 .docx 或 .txt",
            type=["docx", "txt"],
            key=f"smart_upload_{mode_key}",
        )
        if upload is not None:
            try:
                raw_text = read_uploaded_text(upload)
                st.success(f"已读取：{upload.name}（约 {len(raw_text)} 字）")
            except Exception as exc:
                st.error(f"文件读取失败：{exc}")

    extra_notes = st.text_input(
        "补充要求（可选）",
        placeholder=(
            "例如：重点突出保研经验；控制在 3000 字以内"
            if is_interview
            else "例如：只要研发类岗位；薪资写具体范围"
        ),
        key=f"smart_extra_{mode_key}",
    )

    if st.button("开始智能整理", type="primary", use_container_width=True, key="smart_run"):
        if len(raw_text.strip()) < 20:
            st.warning("内容太短，请至少粘贴 20 个字，或上传文件。")
        elif not api_key:
            st.error("还没有配置智谱 API Key。本机可在下方「使用说明」查看获取方法。")
        else:
            try:
                with st.spinner("正在整理，通常需要 20~60 秒……"):
                    model = str(secret("ZHIPU_MODEL", DEFAULT_MODEL))
                    if is_interview:
                        data = organize_interview(raw_text, api_key, model=model, extra_notes=extra_notes)
                        final_docx, report = build_interview_docx(data)
                        title = data.get("title") or "食光榜样"
                        blocks = list(interview_blocks(data))
                    else:
                        data = organize_employment(raw_text, api_key, model=model, extra_notes=extra_notes)
                        final_docx, report = build_employment_docx(data)
                        first = (data.get("companies") or [{}])[0]
                        title = first.get("name") or "招聘信息"
                        blocks = list(employment_blocks(data))
                st.session_state[f"smart_{mode_key}"] = {
                    "docx": final_docx,
                    "report": report,
                    "title": title,
                    "blocks": blocks,
                    "is_interview": is_interview,
                }
            except Exception as exc:
                st.error(f"整理失败：{exc}")

    stored = st.session_state.get(f"smart_{mode_key}")
    if stored:
        st.divider()
        st.subheader("整理结果预览")
        if stored["is_interview"]:
            st.warning("请逐句核对事实：大模型可能改错细节，年份、院校、奖项必须人工确认。")
            file_name = f"食光榜样_{safe_filename(stored['title'], '整理稿')}.docx"
        else:
            st.warning("请核对公司名称、薪资、工作地点和投递方式：大模型可能提取错误。")
            file_name = f"就业食讯_{safe_filename(stored['title'], '招聘信息')}.docx"

        render_blocks(stored["blocks"])
        st.download_button(
            "下载整理并排版后的 Word",
            data=stored["docx"],
            file_name=file_name,
            mime=DOCX_MIME,
            use_container_width=True,
            key=f"smart_download_{mode_key}",
        )
        with st.expander("排版处理信息"):
            for item in stored.get("report", []):
                st.write(f"• {item}")

with tab_credit:
    pending_fields = st.session_state.pop("credit_pending_fields", None)
    if pending_fields:
        for field, value in pending_fields.items():
            widget_key = "credit_hours" if field == "credit" else f"credit_{field}"
            st.session_state[widget_key] = value
    if st.session_state.pop("credit_extract_done", False):
        st.success("已根据通知填入能识别的字段，请核对补全后再生成。")

    st.subheader("活动总结 + 学时申请单")
    st.caption("根据一次活动生成「活动总结」和「学时申请单」两份 Word；参与名单本工具不生成，需要另行准备。")
    with st.expander("本栏目怎么用"):
        st.markdown(
            """
            1. 群里的活动通知可以粘贴到「从活动通知自动填表」，自动预填申请表信息。
            2. 填写或核对活动名称和学时申请表信息。
            3. 总结正文可以选「AI 根据材料生成」，粘贴活动策划或新闻稿；也可以自己写。
            4. 点击生成后，分别下载活动总结和学时申请单。
            5. 参与名单请用签到表或报名记录自行整理，随材料一起提交。
            """
        )
    st.info("提醒：参与名单不由本工具生成，请承办组织自行准备并核对。")

    activity_name = st.text_input(
        "活动名称",
        key="credit_name",
        placeholder="例如：食品安全科普进社区志愿活动",
    )

    with st.expander("从活动通知自动填表（可选）"):
        st.caption("把群里的活动通知整段粘贴进来，能识别的字段会自动填到下方表单；没有的字段留空，请人工补全。")
        notice = st.text_area(
            "活动通知",
            height=180,
            placeholder="例如：时间、地点、对象、招募人数、报名方式、学时……",
            key="credit_notice",
        )
        if st.button("提取并填入表单", key="credit_extract"):
            if len(notice.strip()) < 20:
                st.warning("通知内容太短，请至少粘贴 20 个字。")
            elif not api_key:
                st.error("还没有配置智谱 API Key。")
            else:
                try:
                    with st.spinner("正在提取申请表信息……"):
                        fields = extract_activity_fields(
                            notice,
                            api_key,
                            model=str(secret("ZHIPU_MODEL", DEFAULT_MODEL)),
                        )
                    filled = {key: value for key, value in fields.items() if value}
                    if not filled:
                        st.warning("没有提取到可用字段，请检查通知内容，或直接手动填写。")
                    else:
                        st.session_state["credit_pending_fields"] = filled
                        st.session_state["credit_extract_done"] = True
                        st.rerun()
                except Exception as exc:
                    st.error(f"提取失败：{exc}")

    st.markdown("**总结正文**")
    write_mode = st.radio(
        "总结正文来源",
        ["AI 根据材料生成", "我自己写"],
        horizontal=True,
        key="credit_mode",
    )

    material, extra = "", ""
    intro_long, gains, intro_short = "", "", ""
    if write_mode.startswith("AI"):
        material = st.text_area(
            "活动材料",
            height=220,
            placeholder="把活动策划、流程安排、现场记录、新闻稿或签到数据整段粘贴到这里……",
            key="credit_material",
        )
        extra = st.text_input(
            "补充要求（可选）",
            placeholder="例如：突出志愿服务成效；不要写具体人名",
            key="credit_extra",
        )
    else:
        intro_long = st.text_area(
            "活动简介（活动总结用，200—350 字）",
            height=140,
            key="credit_intro_long",
        )
        gains = st.text_area(
            "活动收获（活动总结用，150—250 字）",
            height=120,
            key="credit_gains",
        )
        intro_short = st.text_area(
            "活动简介（申请表用，80—150 字）",
            height=100,
            key="credit_intro_short",
        )

    st.markdown("**学时申请表信息**")
    col_left, col_right = st.columns(2)
    with col_left:
        category = st.text_input("活动分类", key="credit_category", placeholder="例如：志愿公益")
        organizer = st.text_input("承办组织", key="credit_organizer", placeholder="例如：食品科技学院科协")
        audience = st.text_input("报名对象", key="credit_audience", placeholder="例如：全院本科生")
        sign_out = st.text_input("是否签退", key="credit_sign_out", placeholder="是 / 否")
        allow_other = st.text_input(
            "同一时间是否允许参与其他活动", key="credit_allow_other", placeholder="是 / 否"
        )
        signup_time = st.text_input("报名起止", key="credit_signup_time", placeholder="例如：11月1日—11月5日")
        activity_time = st.text_input("活动时间", key="credit_activity_time")
    with col_right:
        location = st.text_input("地点", key="credit_location")
        people = st.text_input("人数", key="credit_people", placeholder="例如：50")
        credit_hours = st.text_input("学时", key="credit_hours", placeholder="例如：2")
        contact = st.text_input("联系人", key="credit_contact")
        phone = st.text_input("联系方式", key="credit_phone")
        signup_method = st.text_input("报名方式", key="credit_signup_method", placeholder="例如：问卷星报名")
        signup_review = st.text_input("报名审核", key="credit_signup_review", placeholder="例如：无需审核")

    field_values = {
        "category": category.strip(),
        "organizer": organizer.strip(),
        "audience": audience.strip(),
        "sign_out": sign_out.strip(),
        "allow_other": allow_other.strip(),
        "signup_time": signup_time.strip(),
        "activity_time": activity_time.strip(),
        "contact": contact.strip(),
        "phone": phone.strip(),
        "location": location.strip(),
        "people": people.strip(),
        "credit": credit_hours.strip(),
        "signup_method": signup_method.strip(),
        "signup_review": signup_review.strip(),
    }
    signature = "|".join(
        [activity_name, write_mode, material, extra, intro_long, gains, intro_short]
        + list(field_values.values())
    )

    if st.button(
        "生成活动总结和学时申请单",
        type="primary",
        use_container_width=True,
        key="credit_run",
    ):
        if not activity_name.strip():
            st.warning("请先填写活动名称。")
        elif write_mode.startswith("AI") and len(material.strip()) < 20:
            st.warning("活动材料太短，请至少粘贴 20 个字，或改为「我自己写」。")
        elif write_mode.startswith("AI") and not api_key:
            st.error("还没有配置智谱 API Key。")
        elif not write_mode.startswith("AI") and not (intro_long.strip() or gains.strip()):
            st.warning("请至少填写活动简介或活动收获。")
        else:
            try:
                with st.spinner("正在生成活动总结和学时申请单，请稍候……"):
                    if write_mode.startswith("AI"):
                        summary = organize_activity(
                            material,
                            api_key,
                            model=str(secret("ZHIPU_MODEL", DEFAULT_MODEL)),
                            extra_notes=extra,
                        )
                    else:
                        summary = {
                            "intro_long": intro_long.strip(),
                            "gains": gains.strip(),
                            "intro_short": intro_short.strip(),
                        }
                    data = {
                        "name": activity_name.strip(),
                        "intro_long": summary["intro_long"],
                        "gains": summary["gains"],
                        "intro_short": summary["intro_short"] or summary["intro_long"],
                        **field_values,
                    }
                    st.session_state["credit_docs"] = {
                        "signature": signature,
                        "name": activity_name.strip(),
                        "summary": build_summary_docx(data),
                        "application": build_application_docx(data),
                    }
            except Exception as exc:
                st.error(f"生成失败：{exc}")

    stored = st.session_state.get("credit_docs")
    if stored and stored["signature"] != signature:
        st.session_state.pop("credit_docs", None)
        stored = None

    if stored:
        st.divider()
        st.subheader("下载文件")
        st.warning("请核对活动名称、时间、地点、人数和学时：AI 生成内容可能出错，提交前必须人工复核。")
        acknowledged = st.checkbox(
            "我已知晓：参与名单需自行准备，本工具不生成名单。",
            key="credit_ack",
        )
        stem = safe_filename(stored["name"], "活动")
        col_summary, col_application = st.columns(2)
        with col_summary:
            st.download_button(
                "下载活动总结",
                data=stored["summary"],
                file_name=f"{stem}_活动总结.docx",
                mime=DOCX_MIME,
                use_container_width=True,
                disabled=not acknowledged,
                key="credit_dl_summary",
            )
        with col_application:
            st.download_button(
                "下载学时申请单",
                data=stored["application"],
                file_name=f"{stem}_学时申请表.docx",
                mime=DOCX_MIME,
                use_container_width=True,
                disabled=not acknowledged,
                key="credit_dl_application",
            )
        if not acknowledged:
            st.caption("勾选上方说明后即可下载。")

with tab_template:
    st.subheader("新人模板下载")
    st.caption("只填写【】里的内容，字体、字号、行距不要改；提交前删除最后一页的填写说明。")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**就业食讯**")
        st.write("适用：企业招聘信息。含公司简介、招聘岗位、岗位简介、岗位职责、岗位薪资、工作地点、任职要求、简历投递和二维码说明。")
        st.download_button(
            "下载就业食讯模板",
            data=build_template_docx("就业食讯"),
            file_name="就业食讯_空白模板.docx",
            mime=DOCX_MIME,
            use_container_width=True,
            key="tpl_employment",
        )
    with col2:
        st.markdown("**食光榜样**")
        st.write("适用：人物访谈。含主标题、导语、个人简介、所获荣誉、采访过程、采访结语和问答。")
        st.download_button(
            "下载食光榜样模板",
            data=build_template_docx("食光榜样"),
            file_name="食光榜样_空白模板.docx",
            mime=DOCX_MIME,
            use_container_width=True,
            key="tpl_role_model",
        )

    st.divider()
    st.markdown(
        """
        - 模板本身就按部门格式排好，新人照着填即可，不需要自己调格式。
        - 填完可以直接在「排版导出」里过一遍，工具会统一字体、行距和分页。
        - 就业食讯有多家企业时，复制模板那一页，每家企业单独成页。
        - 二维码、照片保持原尺寸；食光榜样照片宽度不要超过 15 厘米。
        """
    )

with tab_help:
    st.subheader("功能导航")
    st.caption("第一次使用可以先看一遍五个栏目的分工。")
    if st.button("打开功能导航", key="guide_open"):
        show_guide()

    st.subheader("上手流程")
    st.markdown(
        """
        1. 已有稿件：到「排版导出」上传 Word，自动统一格式后下载。
        2. 采访稿、招聘信息：到「智能整理」粘贴原文，一键整理并排版。
        3. 活动材料：到「学时申请」生成活动总结和学时申请表（名单另行准备）。
        4. 新人写稿：到「模板下载」下载对应栏目的空白模板，按【】提示填写。
        """
    )

    st.subheader("智谱 API Key 怎么获取（免费）")
    st.markdown(
        """
        1. 打开 <https://open.bigmodel.cn>，用手机号注册并登录。
        2. 进入「控制台」→「API Keys」→ 新建并复制 Key。
        3. 本机测试：在页面左侧临时粘贴 Key 即可。
        4. 正式部署：把 Key 填到服务器的 secrets 里，同学不用自己配置。
        """
    )

    st.subheader("隐私说明")
    st.markdown(
        """
        - 「排版导出」完全在本机或本服务内处理，不发送给任何第三方。
        - 「智能整理」和「学时申请」的 AI 生成会把粘贴的文字发送给智谱模型，请勿放入身份证号、电话等敏感信息。
        - 上传的文件只在本次处理中使用，不会存入数据库。
        """
    )

    st.subheader("排版注意事项")
    st.markdown(
        """
        - 就业食讯以书面格式要求为准；食光榜样样式来自现有样例，建议编辑复核。
        - 工具只调整格式，不改写、补写或删减正文。
        - 复杂文本框、浮动图片、SmartArt、修订记录和批注不保证完整保留。
        - 导出后请用 Microsoft Word 检查分页、图片位置、二维码可扫描性和字体替换。
        """
    )
