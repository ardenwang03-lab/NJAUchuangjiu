import io
import re
import zipfile

from core.formatter import format_docx


def _safe_name(name, fallback):
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", name or "").strip(" ._")
    return (cleaned or fallback)[:40]


def format_batch(files, channel, process_images=True, auto_detect=True):
    """files 为 [(文件名, 字节内容)]，逐个排版并返回下载数据。"""
    results = []
    errors = []
    used = {}

    for index, (name, data) in enumerate(files, start=1):
        try:
            output, report = format_docx(
                data,
                channel=channel,
                process_images=process_images,
                auto_detect=auto_detect,
            )
        except Exception as exc:
            errors.append({"name": name, "error": str(exc)})
            continue

        stem = _safe_name(name.rsplit(".", 1)[0], f"稿件{index}")
        filename = f"{stem}_{channel}_排版.docx"
        if filename in used:
            used[filename] += 1
            filename = f"{stem}_{used[filename]}_{channel}_排版.docx"
        else:
            used[filename] = 1

        results.append(
            {
                "source": name,
                "filename": filename,
                "data": output,
                "report": report,
            }
        )

    zip_bytes = None
    if results:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in results:
                archive.writestr(item["filename"], item["data"])
        zip_bytes = buffer.getvalue()

    return {"results": results, "errors": errors, "zip": zip_bytes}
