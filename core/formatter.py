import io
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.table import Table
from docx.text.paragraph import Paragraph

BASE = Path(__file__).resolve().parent.parent
TEMPLATES = BASE / "templates"


def load_template(channel):
    if channel not in {"就业食讯", "食光榜样"}:
        raise ValueError(f"不支持的栏目：{channel}")
    filename = "employment.json" if channel == "就业食讯" else "role_model.json"
    with (TEMPLATES / filename).open("r", encoding="utf-8") as file:
        return json.load(file)


def iter_paragraphs(container):
    """按文档顺序遍历正文及表格单元格中的段落。"""
    if hasattr(container, "element") and hasattr(container.element, "body"):
        parent = container.element.body
    elif hasattr(container, "_tc"):
        parent = container._tc
    else:
        parent = container

    for child in parent.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, container)
        elif child.tag == qn("w:tbl"):
            table = Table(child, container)
            for row in table.rows:
                for cell in row.cells:
                    yield from iter_paragraphs(cell)


def _has_highlight(run):
    rpr = run._element.get_or_add_rPr()
    return rpr.find(qn("w:highlight")) is not None


def set_run_font(run, font_name=None, size=None, bold=None, underline=None):
    # 高亮文字按原样保留，不覆盖其字体属性。
    if _has_highlight(run):
        return

    rpr = run._element.get_or_add_rPr()
    if font_name:
        run.font.name = font_name
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.insert(0, rfonts)
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            rfonts.set(qn(f"w:{attr}"), font_name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if underline is not None:
        run.underline = underline


def apply_para(paragraph, spec):
    if not spec:
        return

    paragraph_format = paragraph.paragraph_format
    alignments = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }
    if spec.get("alignment") in alignments:
        paragraph.alignment = alignments[spec["alignment"]]
    if "line_spacing" in spec:
        paragraph_format.line_spacing = spec["line_spacing"]
    if "space_before_pt" in spec:
        paragraph_format.space_before = Pt(spec["space_before_pt"])
    if "space_after_pt" in spec:
        paragraph_format.space_after = Pt(spec["space_after_pt"])
    if "first_line_indent_pt" in spec:
        paragraph_format.first_line_indent = Pt(spec["first_line_indent_pt"])
    if "keep_with_next" in spec:
        paragraph_format.keep_with_next = spec["keep_with_next"]

    for run in paragraph.runs:
        set_run_font(
            run,
            font_name=spec.get("font"),
            size=spec.get("size_pt"),
            bold=spec.get("bold"),
            underline=spec.get("underline"),
        )


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip())


COMPANY_SUFFIXES = ("有限公司", "有限责任公司", "股份有限公司", "集团公司", "集团", "公司", "银行", "研究院", "研究所")
EMPLOYMENT_SECTIONS = {
    "公司简介", "招聘岗位", "岗位简介", "岗位介绍", "岗位职责",
    "任职要求", "岗位要求", "简历投递",
}
SECTION_KEYWORDS = "公司简介|招聘岗位|岗位简介|岗位介绍|岗位职责|任职要求|岗位要求|简历投递"


def employment_kind(text, first_nonempty=False):
    value = norm(text)
    if not value:
        return "empty"
    if value in EMPLOYMENT_SECTIONS:
        return "section"
    if re.match(rf"^\d+[、.．]\s*({SECTION_KEYWORDS})", value):
        return "section"
    if re.match(rf"^[一二三四五六七八九十百]+[、.．]\s*({SECTION_KEYWORDS})", value):
        return "section"
    if re.match(r"^[（(]\s*[1-9]\d*\s*[）)]", value):
        return "list"
    if re.match(r"^(https?://|www\.)", value, re.I):
        return "link"
    if value.startswith(("岗位职责：", "岗位要求：", "岗位薪资", "工作地点")):
        return "label"
    if value.startswith(("扫描二维码", "扫描下方")):
        return "instruction"
    if value.startswith(("文字：", "编辑：", "责任编辑：", "校对：", "审核：")):
        return "credit"

    cn_numbered = re.match(r"^[一二三四五六七八九十百]+[、．.]\s*(.+)$", value)
    candidate = cn_numbered.group(1).strip() if cn_numbered else value
    if len(candidate) <= 40 and any(candidate.endswith(suffix) for suffix in COMPANY_SUFFIXES):
        return "company"
    if first_nonempty:
        return "company"
    if cn_numbered and len(value) <= 60:
        return "company"
    return "body"


def role_model_kind(text, first_nonempty=False, is_subtitle=False):
    value = norm(text)
    if not value:
        return "empty"
    if first_nonempty:
        return "title"
    if is_subtitle:
        return "subtitle"
    if re.match(r"^[一二三四五六七八九十百]+、", value):
        return "h1"
    if re.match(r"^\d+[.、．]", value) and len(value) < 70:
        return "h2"
    if value.startswith(("问：", "答：")):
        return "qa"
    if re.match(r"^20\d{2}年[：:]?$", value):
        return "year"
    if value.startswith(("* ", "• ")):
        return "bullet"
    return "body"


def clear_hyperlink_underline(paragraph):
    """去除超链接 run 的下划线，不删除链接关系或显示文字。"""
    for node in paragraph._p.iter():
        if node.tag == qn("w:r"):
            rpr = node.find(qn("w:rPr"))
            if rpr is not None:
                underline = rpr.find(qn("w:u"))
                if underline is not None:
                    underline.set(qn("w:val"), "none")


def format_images(doc, channel, template, enabled, report):
    if not enabled:
        report.append("图片处理：按设置跳过，原图尺寸保留。")
        return

    max_cm = template.get("images", {}).get("max_width_cm")
    if not max_cm:
        report.append("图片处理：模板未指定最大宽度，原图尺寸保留。")
        return

    max_width = Cm(max_cm)
    changed = 0
    if channel == "就业食讯":
        report.append("图片处理：就业食讯图片及二维码均保持原尺寸，避免二维码失真。")
        return

    for shape in doc.inline_shapes:
        if shape.width > max_width:
            ratio = max_width / shape.width
            shape.height = int(shape.height * ratio)
            shape.width = max_width
            changed += 1
    report.append(f"图片处理：等比例缩小 {changed} 张超出模板宽度的内嵌图片；不放大图片。")


def _apply_page_settings(doc, template):
    page = template.get("page", {})
    if not page:
        return
    for section in doc.sections:
        if page.get("size") == "A4":
            section.page_width = Cm(21)
            section.page_height = Cm(29.7)
        for side in ("top", "bottom", "left", "right"):
            if side in page:
                setattr(section, f"{side}_margin", Cm(page[side]))


def format_docx(data, channel, process_images=True, auto_detect=True):
    template = load_template(channel)
    doc = Document(io.BytesIO(data))
    report = []
    paragraphs = list(iter_paragraphs(doc))
    nonempty = [paragraph for paragraph in paragraphs if norm(paragraph.text)]
    first_nonempty = nonempty[0] if nonempty else None
    second_nonempty = nonempty[1] if len(nonempty) > 1 else None

    _apply_page_settings(doc, template)

    if channel == "就业食讯":
        company_count = 0
        skip_rest = False
        for paragraph in paragraphs:
            text = norm(paragraph.text)
            if not text or skip_rest:
                continue
            if text.startswith("填写说明"):
                skip_rest = True
                continue
            kind = employment_kind(text, paragraph is first_nonempty) if auto_detect else "body"
            if kind == "company":
                company_count += 1
                paragraph.paragraph_format.page_break_before = company_count > 1
            style = template["styles"].get(kind, template["styles"]["body"])
            apply_para(paragraph, style)
            if kind == "link":
                clear_hyperlink_underline(paragraph)

        report.append(f"就业食讯：识别到 {company_count} 个企业标题；从第二家公司起设置新页开始。")
        report.append("企业标题与板块标题为四号宋体加粗；正文小四宋体、首行缩进2字符、单倍行距。")
        report.append("黄色高亮内容尽量保留原格式；二维码及图片不缩放。")
        report.append("公司简介字数/行数、分号句号及必要栏目仍需人工复核。")
    else:
        skip_rest = False
        for paragraph in paragraphs:
            text = norm(paragraph.text)
            if not text or skip_rest:
                continue
            if text.startswith("填写说明"):
                skip_rest = True
                continue
            kind = (
                role_model_kind(
                    text,
                    first_nonempty=paragraph is first_nonempty,
                    is_subtitle=paragraph is second_nonempty,
                )
                if auto_detect else "body"
            )
            style = template["styles"].get(kind, template["styles"]["body"])
            apply_para(paragraph, style)

        report.append("食光榜样：按样例识别主标题、导语、一级/二级标题、问答、年份及荣誉列表。")
        report.append("问答整段加粗；长回答的后续段落保持常规字重，与杨柳样例一致。")
        report.append("该栏目暂无独立书面规范，字体字号等规则均为样例提取，建议编辑复核。")

    format_images(doc, channel, template, process_images, report)

    output = io.BytesIO()
    doc.save(output)
    report.append("原文文字与段落顺序未主动改写；请用 Microsoft Word 检查分页、图片和字体替换。")
    return output.getvalue(), report
