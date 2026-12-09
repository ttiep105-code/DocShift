"""
FastAPI backend cho ứng dụng chuyển đổi PDF <-> Word.
"""

from __future__ import annotations

import asyncio
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from typing import List
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from converter import (
    convert_pdf_to_docx,
    convert_word_to_pdf,
    get_available_engines,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

MAX_FILE_SIZE_MB = 50
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_FILES_PER_BATCH = 20

app = FastAPI(
    title="DocShift - Chuyển đổi PDF & Word",
    description="Website chuyển đổi PDF sang Word và Word sang PDF nhanh chóng, bảo mật.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Conversion-Engine", "X-Conversion-Time"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _sanitize_stem(filename: str) -> str:
    """Làm sạch tên tệp, giữ lại ký tự Unicode (tiếng Việt) nhưng loại bỏ ký tự nguy hiểm."""
    stem = Path(filename).stem.strip()
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem)
    stem = re.sub(r"\s+", " ", stem).strip(". ")
    return stem or "document"


def _make_content_disposition(filename: str) -> str:
    """Tạo header Content-Disposition tương thích UTF-8 cho tên tệp tiếng Việt."""
    ascii_fallback = re.sub(r"[^\x20-\x7E]", "_", filename).replace('"', "")
    if not ascii_fallback.strip("_."):
        ascii_fallback = "converted_file" + Path(filename).suffix
    utf8_encoded = quote(filename)
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_encoded}'


def _unique_output_name(used: set[str], desired: str) -> str:
    """Đảm bảo không trùng tên tệp khi chuyển đổi hàng loạt."""
    if desired not in used:
        used.add(desired)
        return desired
    p = Path(desired)
    idx = 2
    while True:
        candidate = f"{p.stem} ({idx}){p.suffix}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        idx += 1


@app.get("/")
async def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(
            {"error": "Không tìm thấy giao diện static/index.html"}, status_code=404
        )
    return FileResponse(str(index_file))


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "max_file_size_mb": MAX_FILE_SIZE_MB,
        "max_files_per_batch": MAX_FILES_PER_BATCH,
        "engines": get_available_engines(),
    }


@app.post("/api/convert")
async def convert_files(
    mode: str = Form(...),
    files: List[UploadFile] = File(...),
):
    if mode not in ("pdf-to-word", "word-to-pdf"):
        raise HTTPException(
            status_code=400,
            detail="Chế độ chuyển đổi không hợp lệ. Chỉ hỗ trợ 'pdf-to-word' hoặc 'word-to-pdf'.",
        )

    if not files:
        raise HTTPException(status_code=400, detail="Vui lòng chọn ít nhất một tệp.")

    if len(files) > MAX_FILES_PER_BATCH:
        raise HTTPException(
            status_code=400,
            detail=f"Tối đa {MAX_FILES_PER_BATCH} tệp trong một lần chuyển đổi.",
        )

    allowed_exts = {".pdf"} if mode == "pdf-to-word" else {".docx", ".doc"}
    target_ext = ".docx" if mode == "pdf-to-word" else ".pdf"

    tmp_dir = Path(tempfile.mkdtemp(prefix="docshift_"))
    input_dir = tmp_dir / "in"
    output_dir = tmp_dir / "out"
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    started_at = time.perf_counter()
    engines_used: list[str] = []
    converted_paths: list[Path] = []
    used_names: set[str] = set()

    try:
        for idx, upload in enumerate(files):
            orig_name = upload.filename or f"file_{idx + 1}"
            ext = Path(orig_name).suffix.lower()
            if ext not in allowed_exts:
                allowed_str = ", ".join(sorted(allowed_exts))
                raise HTTPException(
                    status_code=400,
                    detail=f"Tệp '{orig_name}' không đúng định dạng ({allowed_str}).",
                )

            content = await upload.read()
            if not content:
                raise HTTPException(
                    status_code=400,
                    detail=f"Tệp '{orig_name}' bị rỗng.",
                )
            if len(content) > MAX_FILE_SIZE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"Tệp '{orig_name}' vượt quá giới hạn {MAX_FILE_SIZE_MB} MB.",
                )

            in_path = input_dir / f"input_{idx}{ext}"
            in_path.write_bytes(content)

            safe_stem = _sanitize_stem(orig_name)
            out_filename = _unique_output_name(used_names, f"{safe_stem}{target_ext}")
            out_path = output_dir / out_filename

            if mode == "pdf-to-word":
                engine = await asyncio.to_thread(convert_pdf_to_docx, in_path, out_path)
            else:
                engine = await asyncio.to_thread(convert_word_to_pdf, in_path, out_path)

            if engine not in engines_used:
                engines_used.append(engine)
            converted_paths.append(out_path)

        elapsed = round(time.perf_counter() - started_at, 2)
        engine_header = ", ".join(engines_used)
        cleanup = BackgroundTask(shutil.rmtree, tmp_dir, ignore_errors=True)

        if len(converted_paths) == 1:
            result_file = converted_paths[0]
            media_type = (
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                if target_ext == ".docx"
                else "application/pdf"
            )
            return FileResponse(
                path=str(result_file),
                media_type=media_type,
                headers={
                    "Content-Disposition": _make_content_disposition(result_file.name),
                    "X-Conversion-Engine": engine_header,
                    "X-Conversion-Time": str(elapsed),
                },
                background=cleanup,
            )

        # Nhiều tệp -> nén thành ZIP
        zip_name = (
            "DocShift_PDF_sang_Word.zip"
            if mode == "pdf-to-word"
            else "DocShift_Word_sang_PDF.zip"
        )
        zip_path = tmp_dir / zip_name
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in converted_paths:
                zf.write(item, arcname=item.name)

        return FileResponse(
            path=str(zip_path),
            media_type="application/zip",
            headers={
                "Content-Disposition": _make_content_disposition(zip_name),
                "X-Conversion-Engine": engine_header,
                "X-Conversion-Time": str(elapsed),
            },
            background=cleanup,
        )

    except HTTPException:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
