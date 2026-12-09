"""
Module xử lý chuyển đổi giữa PDF và Word (.docx/.doc).
Hỗ trợ nhiều engine với cơ chế fallback tự động:
- PDF -> Word: pdf2docx
- Word -> PDF: Microsoft Word (docx2pdf) -> LibreOffice (soffice) -> ReportLab (fallback thuần Python)
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Optional


def _find_libreoffice() -> Optional[str]:
    """Tìm đường dẫn thực thi của LibreOffice (soffice)."""
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found

    if platform.system() == "Windows":
        candidates = [
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ]
        for path in candidates:
            if path.exists():
                return str(path)
    elif platform.system() == "Darwin":
        mac_path = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if mac_path.exists():
            return str(mac_path)

    return None


def _has_ms_word() -> bool:
    """Kiểm tra nhanh xem Microsoft Word có khả dụng trên Windows/macOS không."""
    system = platform.system()
    if system == "Windows":
        candidates = [
            Path(r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"),
            Path(r"C:\Program Files (x86)\Microsoft Office\root\Office16\WINWORD.EXE"),
            Path(r"C:\Program Files\Microsoft Office\Office16\WINWORD.EXE"),
            Path(r"C:\Program Files (x86)\Microsoft Office\Office16\WINWORD.EXE"),
            Path(r"C:\Program Files\Microsoft Office\Office15\WINWORD.EXE"),
        ]
        return any(p.exists() for p in candidates)
    if system == "Darwin":
        return Path("/Applications/Microsoft Word.app").exists()
    return False


def _module_available(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except ImportError:
        return False


def get_available_engines() -> Dict[str, object]:
    """Trả về thông tin các engine chuyển đổi hiện có trên máy."""
    has_pdf2docx = _module_available("pdf2docx")
    has_docx2pdf = _module_available("docx2pdf") and _has_ms_word()
    libreoffice_path = _find_libreoffice()
    has_reportlab = _module_available("reportlab") and _module_available("docx")

    word_to_pdf_engines = []
    if has_docx2pdf:
        word_to_pdf_engines.append("Microsoft Word (docx2pdf)")
    if libreoffice_path:
        word_to_pdf_engines.append("LibreOffice")
    if has_reportlab:
        word_to_pdf_engines.append("ReportLab (Fallback)")

    return {
        "pdf_to_word": ["pdf2docx"] if has_pdf2docx else [],
        "word_to_pdf": word_to_pdf_engines,
        "ready": has_pdf2docx and len(word_to_pdf_engines) > 0,
    }


def convert_pdf_to_docx(input_path: Path, output_path: Path) -> str:
    """
    Chuyển đổi tệp PDF sang Word (.docx) bằng pdf2docx.
    Trả về tên engine đã sử dụng.
    """
    try:
        from pdf2docx import Converter
    except ImportError as exc:
        raise RuntimeError(
            "Thiếu thư viện 'pdf2docx'. Hãy chạy: pip install -r requirements.txt"
        ) from exc

    cv = Converter(str(input_path))
    try:
        cv.convert(str(output_path), start=0, end=None)
    finally:
        cv.close()

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError("Không thể tạo tệp Word từ tệp PDF đầu vào.")

    return "pdf2docx"


def _convert_word_via_docx2pdf(input_path: Path, output_path: Path) -> None:
    """Chuyển đổi Word sang PDF thông qua Microsoft Word (docx2pdf)."""
    from docx2pdf import convert as docx2pdf_convert

    com_initialized = False
    pythoncom = None
    if platform.system() == "Windows":
        try:
            import pythoncom as _pythoncom  # type: ignore

            pythoncom = _pythoncom
            pythoncom.CoInitialize()
            com_initialized = True
        except Exception:
            pass

    try:
        docx2pdf_convert(str(input_path), str(output_path))
    finally:
        if com_initialized and pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def _convert_word_via_libreoffice(
    soffice_bin: str, input_path: Path, output_path: Path
) -> None:
    """Chuyển đổi Word sang PDF thông qua LibreOffice headless."""
    out_dir = output_path.parent
    cmd = [
        soffice_bin,
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(input_path),
    ]
    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"LibreOffice lỗi: {result.stderr.strip() or result.stdout.strip()}")

    generated = out_dir / f"{input_path.stem}.pdf"
    if generated != output_path and generated.exists():
        generated.replace(output_path)


def _find_unicode_font() -> Optional[Path]:
    """Tìm font TTF hỗ trợ tiếng Việt (Unicode) trên hệ thống."""
    candidates = []
    if platform.system() == "Windows":
        windir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        candidates.extend(
            [
                windir / "arial.ttf",
                windir / "tahoma.ttf",
                windir / "segoeui.ttf",
                windir / "times.ttf",
            ]
        )
    else:
        candidates.extend(
            [
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
                Path("/Library/Fonts/Arial.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            ]
        )

    for font_path in candidates:
        if font_path.exists():
            return font_path
    return None


def _convert_docx_via_reportlab(input_path: Path, output_path: Path) -> None:
    """
    Fallback thuần Python: đọc nội dung .docx bằng python-docx và xuất PDF bằng ReportLab.
    Hỗ trợ đoạn văn, tiêu đề, bảng biểu và font Unicode tiếng Việt.
    """
    if input_path.suffix.lower() != ".docx":
        raise RuntimeError(
            "Định dạng .doc cũ cần Microsoft Word hoặc LibreOffice. "
            "Hãy lưu tệp dưới dạng .docx hoặc cài đặt LibreOffice."
        )

    from xml.sax.saxutils import escape

    from docx import Document
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_name = "Helvetica"
    unicode_font = _find_unicode_font()
    if unicode_font is not None:
        font_name = "UnicodeFont"
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(unicode_font)))

    styles = getSampleStyleSheet()
    normal_style = ParagraphStyle(
        "VNNormal",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=11,
        leading=16,
        spaceAfter=6,
    )
    heading_styles = {
        "Heading 1": ParagraphStyle(
            "VNH1",
            parent=normal_style,
            fontSize=18,
            leading=24,
            spaceBefore=12,
            spaceAfter=8,
            textColor=colors.HexColor("#1e293b"),
        ),
        "Heading 2": ParagraphStyle(
            "VNH2",
            parent=normal_style,
            fontSize=15,
            leading=20,
            spaceBefore=10,
            spaceAfter=6,
            textColor=colors.HexColor("#1e293b"),
        ),
        "Heading 3": ParagraphStyle(
            "VNH3",
            parent=normal_style,
            fontSize=13,
            leading=18,
            spaceBefore=8,
            spaceAfter=4,
            textColor=colors.HexColor("#334155"),
        ),
    }

    doc = Document(str(input_path))
    story = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            story.append(Spacer(1, 6))
            continue
        style_name = para.style.name if para.style else ""
        p_style = heading_styles.get(style_name, normal_style)
        safe_text = escape(text).replace("\n", "<br/>")
        story.append(Paragraph(safe_text, p_style))

    for table in doc.tables:
        data = []
        for row in table.rows:
            row_cells = [
                Paragraph(escape(cell.text.strip()).replace("\n", "<br/>"), normal_style)
                for cell in row.cells
            ]
            data.append(row_cells)
        if data:
            rl_table = Table(data, repeatRows=1)
            rl_table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(Spacer(1, 6))
            story.append(rl_table)
            story.append(Spacer(1, 10))

    if not story:
        story.append(Paragraph(" ", normal_style))

    pdf_doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    pdf_doc.build(story)


def convert_word_to_pdf(input_path: Path, output_path: Path) -> str:
    """
    Chuyển đổi tệp Word (.docx/.doc) sang PDF theo thứ tự ưu tiên:
    1. Microsoft Word (docx2pdf)
    2. LibreOffice (soffice)
    3. ReportLab (fallback thuần Python)
    Trả về tên engine đã sử dụng.
    """
    errors = []

    # 1. Microsoft Word via docx2pdf
    if _module_available("docx2pdf") and _has_ms_word():
        try:
            _convert_word_via_docx2pdf(input_path, output_path)
            if output_path.exists() and output_path.stat().st_size > 0:
                return "Microsoft Word (docx2pdf)"
        except Exception as exc:
            errors.append(f"Microsoft Word: {exc}")

    # 2. LibreOffice
    soffice_bin = _find_libreoffice()
    if soffice_bin:
        try:
            _convert_word_via_libreoffice(soffice_bin, input_path, output_path)
            if output_path.exists() and output_path.stat().st_size > 0:
                return "LibreOffice"
        except Exception as exc:
            errors.append(f"LibreOffice: {exc}")

    # 3. ReportLab fallback
    if _module_available("reportlab") and _module_available("docx"):
        try:
            _convert_docx_via_reportlab(input_path, output_path)
            if output_path.exists() and output_path.stat().st_size > 0:
                return "ReportLab (Fallback)"
        except Exception as exc:
            errors.append(f"ReportLab: {exc}")

    detail = " | ".join(errors) if errors else "Không tìm thấy engine chuyển đổi nào."
    raise RuntimeError(f"Không thể chuyển đổi Word sang PDF. Chi tiết: {detail}")
