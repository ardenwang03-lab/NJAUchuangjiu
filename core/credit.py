import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

SUMMARY_TITLE = "食品院二课堂活动总结"
APPLICATION_TITLE = "食品院二课堂活动申请表"

APPLICATION_FIELDS = [
    ("category", "活动分类"),
    ("name", "活动名称"),
    ("intro_short", "活动简介"),
    ("organizer", "承办组织"),
    ("audience", "报名对象"),
    ("sign_out", "是否签退"),
    ("allow_other", "同一时间是否允许参与其他活动"),
    ("signup_time", "报名起止"),
    ("activity_time", "活动时间"),
    ("contact", "联系人"),
    ("phone", "联系方式"),
    ("location", "地点"),
    ("people", "人数"),
    ("credit", "学时"),
    ("signup_method", "报名方式"),
    ("signup_review", "报名审核"),
]


def _new_doc():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.17)
    section.right_margin = Cm(3.17)
    return doc


def _set_font(run, east="宋体", ascii_font="Calibri", size=12, bold=None, color=None):
    run.font.name = ascii_font
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    fonts.set(qn("w:ascii"), ascii_font)
    fonts.set(qn("w:hAnsi"), ascii_font)
    fonts.set(qn("w:eastAsia"), east)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


_BULLET_PREFIX = re.compile(r"^\s*(?:[•●○◦▪▫◆◇■□·＊*]|[-–—](?=\s))\s*")
_SECTION_PREFIX = re.compile(r"^[一二三]、\s*(?:活动简介|活动收获|活动照片)[：:]?\s*")


def _paragraphs(text):
    lines = []
    for line in (text or "").splitlines():
        cleaned = _BULLET_PREFIX.sub("", line.strip()).strip()
        cleaned = _SECTION_PREFIX.sub("", cleaned).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _value(data, key):
    return str(data.get(key) or "").strip()


def _save(doc):
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def build_summary_docx(data):
    doc = _new_doc()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(10)
    title.paragraph_format.space_after = Pt(12)
    title.paragraph_format.line_spacing = 1.0
    _set_font(title.add_run(SUMMARY_TITLE), east="黑体", ascii_font="黑体", size=22, bold=True)

    name_line = doc.add_paragraph()
    name_line.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    name_line.paragraph_format.space_before = Pt(6)
    name_line.paragraph_format.space_after = Pt(6)
    name_line.paragraph_format.line_spacing = 1.0
    _set_font(name_line.add_run("活动名称："), size=12, bold=True)
    _set_font(name_line.add_run(_value(data, "name")), size=12, bold=True)

    for label, key in (("一、活动简介", "intro_long"), ("二、活动收获", "gains")):
        heading = doc.add_paragraph()
        heading.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        heading.paragraph_format.space_before = Pt(6)
        heading.paragraph_format.space_after = Pt(6)
        heading.paragraph_format.line_spacing = 1.0
        _set_font(heading.add_run(label), size=12, bold=True)

        for text in _paragraphs(_value(data, key)):
            body = doc.add_paragraph()
            body.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            body.paragraph_format.first_line_indent = Pt(21)
            body.paragraph_format.line_spacing = 1.0
            body.paragraph_format.space_after = Pt(0)
            _set_font(body.add_run(text), size=10.5)

    photo_heading = doc.add_paragraph()
    photo_heading.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    photo_heading.paragraph_format.space_before = Pt(6)
    photo_heading.paragraph_format.space_after = Pt(6)
    photo_heading.paragraph_format.line_spacing = 1.0
    _set_font(photo_heading.add_run("活动照片"), size=12, bold=True)

    note = doc.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(
        note.add_run("（请在此处插入活动照片）"),
        size=9,
        color=RGBColor(0x80, 0x80, 0x80),
    )

    return _save(doc)


def build_application_docx(data):
    doc = _new_doc()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(12)
    _set_font(title.add_run(APPLICATION_TITLE), east="黑体", ascii_font="黑体", size=18, bold=True)

    for key, label in APPLICATION_FIELDS:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.space_after = Pt(4)
        _set_font(paragraph.add_run(f"【{label}】"), size=12)
        value = _value(data, key)
        if value:
            _set_font(paragraph.add_run(value), size=12)

    return _save(doc)
