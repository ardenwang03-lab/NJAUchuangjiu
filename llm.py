import json
import os
import re

import requests

API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
DEFAULT_MODEL = "glm-4-flash"

INTERVIEW_SYSTEM_PROMPT = (
    "你是高校食品学院学生会的推文编辑，负责把采访原始稿整理成《食光榜样》栏目推文。"
    "你只能使用原始稿里出现过的真实信息，绝不能编造人名、学校、专业、年份、公司、岗位、奖项或数字；"
    "原始稿没有的信息就不要写。"
)

INTERVIEW_PROMPT = """请把下面的采访原始稿整理成《食光榜样》推文，只输出一个 JSON 对象，不要输出解释，也不要输出 Markdown 代码块。

JSON 结构：
{{
  "title": "主标题，格式：食光榜样｜姓名：一句话主题，例如：食光榜样｜杨柳：但行好事，莫问前程",
  "lead": ["导语段落，2—3 段，概括人物经历与最大亮点"],
  "profile": {{
    "facts": ["姓名：xxx", "专业：xxx", "升学院校：xxx", "座右铭：xxx"],
    "intro": "个人简介正文，1 段"
  }},
  "honors": [
    {{"year": "2025年", "items": ["奖项或成果，一条一项"]}}
  ],
  "interview": [
    {{
      "heading": "关键词：一句话概括，例如：学业规划：夯实基础，稳步前行",
      "paragraphs": ["该话题的过渡或总结段落，没有就留空数组"],
      "qa": [{{"q": "采访问题", "a": "整理后的回答"}}]
    }}
  ],
  "closing": ["采访结语，1—3 段"]
}}

整理要求：
1. 只使用原始稿中出现的真实信息，绝不编造。
2. profile.facts 只写原文出现的信息，原文没有某条就省略该条。
3. honors 按年份分组，年份只写“2025年”这种格式；原文没有荣誉就给空数组。
4. interview 分成 2—5 个子话题，heading 不带数字编号。
5. q 和 a 都不要带“问：”“答：”前缀；口语转书面，保留第一人称叙述和全部事实。
6. 回答较长时按语义分段，段与段之间用 \\n 分隔；第一段是核心观点，控制在 2—3 句。
7. 原文没有的字段用空数组或空字符串，不要硬凑。
8. 不写原文没有的感悟和评价，不加小标题式的总结陈词。

{extra}

采访原始稿：
{raw}
"""

EMPLOYMENT_SYSTEM_PROMPT = (
    "你是高校食品学院学生会就业部编辑，负责把招聘网站复制的信息整理成《就业食讯》文字稿。"
    "你只能使用原文出现的信息，绝不能编造公司、岗位、薪资、地点或要求。"
)

EMPLOYMENT_PROMPT = """请把下面的招聘信息整理成《就业食讯》文字稿，只输出一个 JSON 对象，不要输出解释，也不要输出 Markdown 代码块。

JSON 结构：
{{
  "companies": [
    {{
      "name": "企业全称",
      "intro": ["公司简介，1 段，不超过 180 字"],
      "position": "岗位名称与人数",
      "duties": ["工作内容，一条一项"],
      "salary": "面议，或 7k-8k",
      "location": "某某省某某市",
      "requirements": ["任职要求，一条一项"],
      "apply_type": "link 或 qr 或 email 或 text",
      "apply_value": "投递链接、邮箱，或扫码说明"
    }}
  ],
  "credit": "文字：xxx　编辑：xxx　责任编辑：xxx"
}}

整理要求：
1. 只使用原文出现的信息，绝不编造。
2. 删除网站界面文字（收藏、分享、举报、职位描述、公司信息、查看更多等），只保留招聘内容。
3. 一家公司一个对象；粘贴了多家公司就输出多个对象。
4. intro 压缩到 180 字以内、不超过四行；原文没有公司简介就留空数组。
5. name 写企业全称，不要带“一、”“1、”这类编号。
6. duties 和 requirements 去掉原文编号（如 “1.”“（1）”），一条一项，保留原意。
7. salary 和 location 原样提取；没有就留空字符串。
8. 有投递链接用 link；有二维码或“扫码”用 qr；有邮箱用 email；否则用 text。
9. credit 只在原文出现“文字：/编辑：/责任编辑：/校对：/审核：”时提取，否则留空字符串。
10. 不写招聘信息以外的评价和推测。

{extra}

招聘信息原文：
{raw}
"""

ACTIVITY_SYSTEM_PROMPT = (
    "你是高校食品学院学生组织的文案编辑，负责根据活动材料撰写二课堂活动总结和学时申请材料。"
    "你只能使用材料中出现的真实信息，绝不能编造活动时间、地点、人数、嘉宾、成果或奖项。"
)

ACTIVITY_PROMPT = """请根据下面的活动材料，撰写活动总结内容，只输出一个 JSON 对象，不要输出解释，也不要输出 Markdown 代码块。

JSON 结构：
{{
  "intro_long": "活动简介，200—350 字，用于活动总结的“一、活动简介”",
  "gains": "活动收获，150—250 字，用于活动总结的“二、活动收获”",
  "intro_short": "活动简介，80—150 字，用于学时申请表的“【活动简介】”"
}}

写作要求：
1. 只使用材料中的真实信息，绝不编造人名、数字、时间、地点、奖项或成果。
2. 使用正式、客观的书面语，第三人称，不用“我们觉得”等口语。
3. 按“活动背景/目的—活动过程—活动内容—活动效果”的顺序组织，但不要写小标题。
4. 不要使用任何项目符号、编号、圆点、星号或 Markdown。
5. 不要堆砌“通过本次活动”“总结如下”这类套话，直接陈述事实与成效。
6. 每部分连贯成文，不要分点。

{extra}

活动材料：
{raw}
"""


ACTIVITY_EXTRACT_SYSTEM_PROMPT = (
    "你是高校二课堂学时申请材料整理助手，负责从活动通知或活动材料中提取申请表字段。"
    "只能使用原文出现的信息，绝不能编造；原文没有的字段一律留空字符串。"
)

ACTIVITY_EXTRACT_PROMPT = """请从下面的活动通知中提取《食品院二课堂活动申请表》所需信息，只输出一个 JSON 对象，不要输出解释，也不要输出 Markdown 代码块。

JSON 结构：
{{
  "name": "活动名称",
  "category": "活动分类，例如：讲座报告、志愿公益、文体活动；判断不了就留空",
  "organizer": "承办组织",
  "audience": "报名对象",
  "sign_out": "是否签退，只填 是 或 否；没写就留空",
  "allow_other": "同一时间是否允许参与其他活动，只填 是 或 否；没写就留空",
  "signup_time": "报名起止时间",
  "activity_time": "活动时间，保留日期和具体时段",
  "contact": "联系人姓名",
  "phone": "联系方式",
  "location": "活动地点",
  "people": "招募人数，只写数字",
  "credit": "学时分值，只写数字",
  "signup_method": "报名方式，保留问卷链接、群号等关键信息",
  "signup_review": "报名审核方式，例如：无需审核；没写就留空"
}}

提取要求：
1. 只使用通知中出现的信息，绝不编造。
2. 没有提到的字段必须输出空字符串 ""，不要猜测。
3. name 写完整活动名称，去掉【】、表情符号等装饰。
4. people 和 credit 只写阿拉伯数字，去掉“人”“个”“学时”等单位。
5. activity_time 和 signup_time 保留原文的日期、星期和时段。
6. signup_method 如果有报名链接或 QQ 群号，一并保留。
7. 不写通知以外的评价和推测。

活动通知：
{raw}
"""


def api_key_from_env():
    return os.environ.get("ZHIPU_API_KEY", "").strip()


def _friendly_error(status, payload):
    try:
        message = payload["error"]["message"]
    except Exception:
        message = str(payload)[:300]
    if status == 401:
        return "API Key 无效或已过期，请到智谱控制台重新复制。"
    if status == 429:
        return "调用太频繁或今日免费额度已用完，请稍后再试。"
    return f"智谱接口返回 {status}：{message}"


def _post(api_key, payload):
    response = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=180,
    )
    try:
        data = response.json()
    except ValueError:
        data = {"error": {"message": response.text[:300]}}
    return response.status_code, data


def _request_content(system_prompt, user_prompt, api_key, model):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 4096,
        "response_format": {"type": "json_object"},
    }

    status, data = _post(api_key, payload)
    if status == 400:
        retry_payload = dict(payload)
        retry_payload.pop("response_format", None)
        status, data = _post(api_key, retry_payload)
    if status != 200:
        raise RuntimeError(_friendly_error(status, data))

    try:
        choice = data["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("智谱接口返回内容异常，请稍后重试。")

    if choice.get("finish_reason") == "length":
        raise RuntimeError("内容太长，模型输出被截断。请精简原始稿，或分两次整理。")
    return content


def _check_input(raw_text, api_key, what):
    raw = (raw_text or "").strip()
    if len(raw) < 20:
        raise ValueError(f"{what}内容太短，请至少粘贴 20 个字。")
    if not (api_key or "").strip():
        raise ValueError("还没有配置智谱 API Key。")
    return raw


def organize_interview(raw_text, api_key, model=DEFAULT_MODEL, extra_notes=""):
    raw = _check_input(raw_text, api_key, "采访稿")
    prompt = INTERVIEW_PROMPT.format(
        extra=f"补充要求：{extra_notes.strip()}" if extra_notes.strip() else "",
        raw=raw,
    )
    content = _request_content(INTERVIEW_SYSTEM_PROMPT, prompt, api_key.strip(), model)
    return normalize(parse_json_content(content))


def organize_employment(raw_text, api_key, model=DEFAULT_MODEL, extra_notes=""):
    raw = _check_input(raw_text, api_key, "招聘信息")
    prompt = EMPLOYMENT_PROMPT.format(
        extra=f"补充要求：{extra_notes.strip()}" if extra_notes.strip() else "",
        raw=raw,
    )
    content = _request_content(EMPLOYMENT_SYSTEM_PROMPT, prompt, api_key.strip(), model)
    return normalize_employment(parse_json_content(content))


def organize_activity(raw_text, api_key, model=DEFAULT_MODEL, extra_notes=""):
    raw = _check_input(raw_text, api_key, "活动材料")
    prompt = ACTIVITY_PROMPT.format(
        extra=f"补充要求：{extra_notes.strip()}" if extra_notes.strip() else "",
        raw=raw,
    )
    content = _request_content(ACTIVITY_SYSTEM_PROMPT, prompt, api_key.strip(), model)
    return normalize_activity(parse_json_content(content))


def extract_activity_fields(raw_text, api_key, model=DEFAULT_MODEL):
    raw = _check_input(raw_text, api_key, "活动通知")
    content = _request_content(
        ACTIVITY_EXTRACT_SYSTEM_PROMPT,
        ACTIVITY_EXTRACT_PROMPT.format(raw=raw),
        api_key.strip(),
        model,
    )
    return normalize_activity_fields(parse_json_content(content))


def parse_json_content(content):
    text = (content or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise RuntimeError("模型没有返回 JSON，请重试一次。")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"模型返回的 JSON 无法解析（{exc.msg}），请重试一次。") from exc


_BULLET_PREFIX = re.compile(r"^\s*(?:[•●○◦▪▫◆◇■□·＊*]|[-–—](?=\s))\s*")


def _text(value):
    if not isinstance(value, str):
        return ""
    text = re.sub(r"[ \t]+", " ", value).strip()
    while True:
        cleaned = _BULLET_PREFIX.sub("", text).strip()
        if cleaned == text:
            break
        text = cleaned
    return text


def _text_list(value):
    if not isinstance(value, list):
        return []
    return [item for item in (_text(entry) for entry in value) if item]


def _list_or_single(value):
    if isinstance(value, list):
        return _text_list(value)
    text = _text(value)
    return [text] if text else []


def _strip_numbering(text):
    text = re.sub(r"^[一二三四五六七八九十百]+[、.．]\s*", "", text)
    return re.sub(r"^\d+[、.．]\s*", "", text)


def _heading(value):
    return _strip_numbering(_text(value))


def _qa_side(value, prefix):
    text = _text(value)
    text = re.sub(rf"^{prefix}[：:]\s*", "", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def normalize(data):
    if not isinstance(data, dict):
        raise RuntimeError("模型返回的数据格式不对，请重试一次。")

    raw_profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    profile = {
        "facts": _text_list(raw_profile.get("facts")),
        "intro": _text(raw_profile.get("intro")),
    }

    honors = []
    for item in data.get("honors") or []:
        if not isinstance(item, dict):
            continue
        year = re.sub(r"[：:]\s*$", "", _text(item.get("year")))
        items = _text_list(item.get("items"))
        if year or items:
            honors.append({"year": year, "items": items})

    interview = []
    for item in data.get("interview") or []:
        if not isinstance(item, dict):
            continue
        qa = []
        for pair in item.get("qa") or []:
            if not isinstance(pair, dict):
                continue
            question = _qa_side(pair.get("q"), "问")
            answer = _qa_side(pair.get("a"), "答")
            if question or answer:
                qa.append({"q": question, "a": answer})
        interview.append(
            {
                "heading": _heading(item.get("heading")),
                "paragraphs": _text_list(item.get("paragraphs")),
                "qa": qa,
            }
        )
    interview = [item for item in interview if item["heading"] or item["paragraphs"] or item["qa"]]

    result = {
        "title": _text(data.get("title")) or "食光榜样",
        "lead": _text_list(data.get("lead")),
        "profile": profile,
        "honors": honors,
        "interview": interview,
        "closing": _text_list(data.get("closing")),
    }

    has_content = (
        profile["facts"]
        or profile["intro"]
        or honors
        or interview
        or result["lead"]
    )
    if not has_content:
        raise RuntimeError("模型没有整理出正文内容，请检查采访稿或重试一次。")
    return result


APPLY_TYPES = {"link", "qr", "email", "text"}


def _apply_kind(kind, value):
    kind = (kind or "").strip().lower()
    if kind not in APPLY_TYPES and value:
        if re.match(r"^(https?://|www\.)", value, re.I):
            kind = "link"
        elif any(word in value for word in ("二维码", "扫码", "扫描")):
            kind = "qr"
        elif "@" in value:
            kind = "email"
        else:
            kind = "text"
    if kind == "link" and value and not re.match(r"^(https?://|www\.)", value, re.I):
        kind = "text"
    return kind


def normalize_employment(data):
    if not isinstance(data, dict):
        raise RuntimeError("模型返回的数据格式不对，请重试一次。")

    companies = []
    for item in data.get("companies") or []:
        if not isinstance(item, dict):
            continue
        apply_value = _text(item.get("apply_value"))
        company = {
            "name": _strip_numbering(_text(item.get("name"))),
            "intro": _list_or_single(item.get("intro")),
            "position": _text(item.get("position")),
            "duties": _list_or_single(item.get("duties")),
            "salary": _text(item.get("salary")),
            "location": _text(item.get("location")),
            "requirements": _list_or_single(item.get("requirements")),
            "apply_type": _apply_kind(item.get("apply_type"), apply_value),
            "apply_value": apply_value,
        }
        if any(company[key] for key in ("name", "intro", "position", "duties", "salary", "location", "requirements", "apply_value")):
            companies.append(company)

    if not companies:
        raise RuntimeError("模型没有整理出招聘信息，请检查原文或重试一次。")

    credit = data.get("credit")
    if isinstance(credit, list):
        credit = "　".join(_text_list(credit))
    else:
        credit = _text(credit)

    return {"companies": companies, "credit": credit}


def normalize_activity(data):
    if not isinstance(data, dict):
        raise RuntimeError("模型返回的数据格式不对，请重试一次。")

    result = {
        "intro_long": _text(data.get("intro_long")),
        "gains": _text(data.get("gains")),
        "intro_short": _text(data.get("intro_short")),
    }
    if not result["intro_long"] and not result["gains"]:
        raise RuntimeError("模型没有生成有效的总结内容，请重试一次。")
    return result


_ACTIVITY_FIELD_LABELS = {
    "name": "活动名称",
    "category": "活动分类",
    "organizer": "承办组织",
    "audience": "报名对象",
    "sign_out": "是否签退",
    "allow_other": "同一时间是否允许参与其他活动",
    "signup_time": "报名起止",
    "activity_time": "活动时间",
    "contact": "联系人",
    "phone": "联系方式",
    "location": "地点",
    "people": "人数",
    "credit": "学时",
    "signup_method": "报名方式",
    "signup_review": "报名审核",
}


def _yes_no(value):
    if value.startswith(("不", "否", "无")):
        return "否"
    if value.startswith(("是", "要", "需", "允许", "可以")):
        return "是"
    return value


def normalize_activity_fields(data):
    if not isinstance(data, dict):
        raise RuntimeError("模型返回的数据格式不对，请重试一次。")

    result = {}
    for key, label in _ACTIVITY_FIELD_LABELS.items():
        value = re.sub(rf"^{label}[：:]\s*", "", _text(data.get(key)))
        if key == "name":
            value = value.strip("【】[]「」《》 ")
        elif key in {"sign_out", "allow_other"}:
            value = _yes_no(value)
        elif key == "people":
            value = re.sub(r"^(\d+)\s*人?$", r"\1", value)
        elif key == "credit":
            value = re.sub(r"^(\d+(?:\.\d+)?)\s*个?\s*学时$", r"\1", value)
        result[key] = value
    return result
