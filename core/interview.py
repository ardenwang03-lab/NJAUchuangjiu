import io

from docx import Document

from core.formatter import apply_para, format_docx, load_template

CN_DIGITS = "一二三四五六七八九"


def cn_number(index):
    """1 -> 一，10 -> 十，11 -> 十一，21 -> 二十一。"""
    if index <= 0:
        return str(index)
    if index < 10:
        return CN_DIGITS[index - 1]
    if index == 10:
        return "十"
    if index < 20:
        return "十" + CN_DIGITS[index - 11]
    tens, ones = divmod(index, 10)
    return CN_DIGITS[tens - 1] + "十" + (CN_DIGITS[ones - 1] if ones else "")


def iter_blocks(data):
    """按《食光榜样》样例结构生成 (样式类型, 文本) 序列。"""
    yield "title", data.get("title") or "食光榜样"

    for paragraph in data.get("lead") or []:
        yield "body", paragraph

    section = 0
    profile = data.get("profile") or {}
    facts = profile.get("facts") or []
    intro = profile.get("intro") or ""
    if facts or intro:
        section += 1
        yield "h1", f"{cn_number(section)}、个人简介"
        for fact in facts:
            yield "body", fact
        if intro:
            yield "body", intro

    if data.get("honors"):
        section += 1
        yield "h1", f"{cn_number(section)}、所获荣誉"
        for group in data["honors"]:
            if group.get("year"):
                yield "year", group["year"]
            for item in group.get("items") or []:
                yield "bullet", f"* {item}"

    if data.get("interview"):
        section += 1
        yield "h1", f"{cn_number(section)}、采访过程"
        for number, item in enumerate(data["interview"], start=1):
            if item.get("heading"):
                yield "h2", f"{number}. {item['heading']}"
            for paragraph in item.get("paragraphs") or []:
                yield "body", paragraph
            for pair in item.get("qa") or []:
                if pair.get("q"):
                    yield "qa", f"问：{pair['q']}"
                lines = [line.strip() for line in (pair.get("a") or "").splitlines() if line.strip()]
                if lines:
                    yield "qa", f"答：{lines[0]}"
                    for line in lines[1:]:
                        yield "body", line

    if data.get("closing"):
        section += 1
        yield "h1", f"{cn_number(section)}、采访结语"
        for paragraph in data["closing"]:
            yield "body", paragraph


def structured_to_docx(data):
    styles = load_template("食光榜样")["styles"]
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
    return format_docx(draft, channel="食光榜样", process_images=False, auto_detect=True)
