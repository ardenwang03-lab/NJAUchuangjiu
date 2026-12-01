import io

from docx import Document
from docx.shared import Cm, Pt

from core.formatter import _apply_page_settings, apply_para, load_template, set_run_font


def _add_body(doc, text, kind, styles):
    paragraph = doc.add_paragraph(text)
    apply_para(paragraph, styles.get(kind, styles["body"]))
    return paragraph


def _add_instructions(doc, title, lines):
    doc.add_page_break()
    heading = doc.add_paragraph(title)
    heading.paragraph_format.line_spacing = 1.0
    heading.paragraph_format.space_after = Pt(8)
    for run in heading.runs:
        set_run_font(run, font_name="宋体", size=12, bold=True)

    for line in lines:
        paragraph = doc.add_paragraph(line)
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.space_after = Pt(3)
        for run in paragraph.runs:
            set_run_font(run, font_name="宋体", size=10.5)


EMPLOYMENT_LINES = [
    ("一、【企业名称，如：某某食品有限公司】", "company"),
    ("公司简介", "section"),
    ("【公司简介：100 字左右，不超过 180 字、四行，介绍企业性质、主营方向和规模】", "body"),
    ("招聘岗位", "section"),
    ("【岗位名称与人数，如：品控专员（2 人）】", "body"),
    ("岗位简介", "section"),
    ("岗位职责：", "label"),
    ("【分条写清主要工作内容，每条以分号结尾】", "body"),
    ("岗位薪资：", "label"),
    ("【面议，或填写具体薪资，如 7k-8k】", "body"),
    ("工作地点：", "label"),
    ("【某某省某某市】", "body"),
    ("任职要求", "section"),
    ("（1）【第一条要求，以分号结尾】", "list"),
    ("（2）【最后一条要求，以句号结尾】", "list"),
    ("简历投递", "section"),
    ("【投递邮箱、联系电话，或删除本行改用二维码】", "body"),
    ("扫描下方二维码投递简历（二维码图片请另起一行插入，保持原尺寸，不要缩放）", "instruction"),
    ("文字：xxx　编辑：xxx　责任编辑：xxx　校对：xxx　审核：xxx", "credit"),
]

EMPLOYMENT_NOTES = [
    "填写说明（提交或排版前请删除本页）",
    "一、只修改【】里的内容，字体、字号、行距和缩进都不要改动。",
    "二、板块标题只用：公司简介、招聘岗位、岗位简介、任职要求、简历投递。",
    "三、岗位职责、岗位薪资、工作地点是小标签，后面直接写内容。",
    "四、公司简介不超过四行、180 字；岗位介绍和任职要求每条以分号结尾，最后一条用句号。",
    "五、一家企业写一页；有多家企业时，复制本页内容，每家企业单独成页。",
    "六、企业二维码和图片保持原尺寸，不要缩放，否则可能扫不出来。",
    "七、模板里的黄色高亮只用于提醒，正式提交前请去掉。",
    "八、模板依据现有《“就业食讯”文字稿格式要求》整理，若书面要求更新，以书面要求为准。",
]

ROLE_MODEL_LINES = [
    ("食光榜样｜【姓名】：【一句话主题】", "title"),
    ("【导语第一段：概括人物经历与最大亮点】", "body"),
    ("【导语第二段，可删】", "body"),
    ("一、个人简介", "h1"),
    ("姓名：【】", "body"),
    ("专业：【】", "body"),
    ("升学院校：【】", "body"),
    ("座右铭：【】", "body"),
    ("【个人简介正文】", "body"),
    ("二、所获荣誉", "h1"),
    ("2025年", "year"),
    ("* 【奖项或成果】", "bullet"),
    ("* 【奖项或成果】", "bullet"),
    ("三、采访过程", "h1"),
    ("1. 【关键词：一句话概括】", "h2"),
    ("问：【采访问题】", "qa"),
    ("答：【回答第一段，2—3 句】", "qa"),
    ("【回答后续段落，可删】", "body"),
    ("四、采访结语", "h1"),
    ("【结语段落】", "body"),
]

ROLE_MODEL_NOTES = [
    "填写说明（提交或排版前请删除本页）",
    "一、只修改【】里的内容，字体、字号、行距和缩进都不要改动。",
    "二、主标题格式为“食光榜样｜姓名：一句话主题”，居中。",
    "三、一级标题用“一、二、三、”；二级标题用“1. 2. 3.”开头。",
    "四、问答用“问：”“答：”开头，整段加粗；长回答的后续段落正常字重。",
    "五、年份单独一行，如“2025年”；荣誉和奖项用“* ”开头，一条一项。",
    "六、人物照片宽度不要超过 15 厘米，超出时排版助手会自动等比缩小。",
    "七、本模板依据现有样例整理，尚无独立书面规范，最终以编辑复核为准。",
]


def build_template_docx(channel):
    template = load_template(channel)
    styles = template["styles"]
    doc = Document()
    if template.get("page"):
        _apply_page_settings(doc, template)
    else:
        # 食光榜样暂无页面规范，空白模板按 Word 默认 A4 版心。
        for section in doc.sections:
            section.page_width = Cm(21)
            section.page_height = Cm(29.7)
            section.top_margin = Cm(2.54)
            section.bottom_margin = Cm(2.54)
            section.left_margin = Cm(3.18)
            section.right_margin = Cm(3.18)

    if channel == "就业食讯":
        lines, notes = EMPLOYMENT_LINES, EMPLOYMENT_NOTES
    else:
        lines, notes = ROLE_MODEL_LINES, ROLE_MODEL_NOTES

    for text, kind in lines:
        _add_body(doc, text, kind, styles)

    _add_instructions(doc, notes[0], notes[1:])

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
