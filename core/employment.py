import io

from docx import Document

from core.formatter import apply_para, format_docx, load_template
from core.interview import cn_number


def _list_items(items, kind):
    for number, item in enumerate(items or [], start=1):
        yield kind, f"（{number}）{item}"


def iter_blocks(data):
    """按《就业食讯》格式要求生成 (样式类型, 文本) 序列。"""
    for index, company in enumerate(data.get("companies") or [], start=1):
        name = company.get("name") or "未识别企业（请补充）"
        yield "company", f"{cn_number(index)}、{name}"

        if company.get("intro"):
            yield "section", "公司简介"
            for paragraph in company["intro"]:
                yield "body", paragraph

        if company.get("position"):
            yield "section", "招聘岗位"
            yield "body", company["position"]

        has_detail = any(
            company.get(key)
            for key in ("duties", "salary", "location", "requirements")
        )
        if has_detail:
            yield "section", "岗位简介"

        if company.get("duties"):
            yield "label", "岗位职责："
            yield from _list_items(company["duties"], "list")

        if company.get("salary"):
            yield "label", "岗位薪资："
            yield "body", company["salary"]

        if company.get("location"):
            yield "label", "工作地点："
            yield "body", company["location"]

        if company.get("requirements"):
            yield "section", "任职要求"
            yield from _list_items(company["requirements"], "list")

        apply_type = company.get("apply_type") or ""
        apply_value = company.get("apply_value") or ""
        if apply_type == "qr" or apply_value:
            yield "section", "简历投递"
            if apply_type == "link":
                yield "link", apply_value
            elif apply_type == "qr":
                if apply_value.startswith(("扫描二维码", "扫描下方")):
                    yield "instruction", apply_value
                else:
                    yield "instruction", "扫描下方二维码投递简历。"
            elif apply_type == "email":
                if apply_value.startswith(("投递", "简历", "邮箱")):
                    yield "body", apply_value
                else:
                    yield "body", f"投递邮箱：{apply_value}"
            else:
                yield "body", apply_value

    if data.get("credit"):
        yield "credit", data["credit"]


def structured_to_docx(data):
    styles = load_template("就业食讯")["styles"]
    doc = Document()
    for kind, text in iter_blocks(data):
        paragraph = doc.add_paragraph(text)
        apply_para(paragraph, styles.get(kind, styles["body"]))

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def build_final_docx(data):
    """先生成结构稿，再走硬编码排版，保证和手动排版结果一致。"""
    draft = structured_to_docx(data)
    return format_docx(draft, channel="就业食讯", process_images=False, auto_detect=True)
