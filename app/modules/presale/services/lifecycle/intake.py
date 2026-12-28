"""仅在本机读取非标售前资料。附件内容始终视为数据，不运行宏或访问外链。"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from lxml import etree

from app.core.config import settings

SOURCE_LIMIT = min(settings.MAX_UPLOAD_SIZE, 10 * 1024 * 1024)
TOTAL_LIMIT = 30 * 1024 * 1024
MAX_FILES = 8
MAX_TEXT = 45000
MAX_PAGES = 40
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
SAFE_TYPES = IMAGE_TYPES | {".txt", ".md", ".csv", ".pdf", ".docx", ".xlsx", ".dxf"}
KINDS = {"inquiry", "agreement", "drawing", "photo", "supplement"}


@dataclass
class Source:
    name: str
    kind: str
    raw: bytes
    pieces: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    images: list[tuple[str, bytes]] = field(default_factory=list)
    length: int = 0
    stored_id: int | None = None

    def add(self, location: str, text: str, method: str):
        value = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", text).strip()
        if not value:
            return
        remaining = MAX_TEXT - self.length
        if len(value) > remaining:
            self.warn("文字超出读取上限，后续内容需人工核对")
        if remaining > 0:
            self.pieces.append(
                dict(location=location, text=value[:remaining], method=method)
            )
            self.length += min(len(value), remaining)

    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    def metadata(self):
        return dict(
            name=self.name,
            kind=self.kind,
            size=len(self.raw),
            warnings=self.warnings,
            text_length=self.length,
            parts=len(self.pieces),
        )


def validate_source(name, kind, raw):
    if kind not in KINDS:
        raise ValueError("资料类别无效")
    name = (name or "").strip()
    if (
        not name
        or len(name) > 180
        or re.search(r"[/\\\x00-\x1f]", name)
        or Path(name).suffix.lower() not in SAFE_TYPES
    ):
        raise ValueError(
            "文件名或格式不支持，请使用 PDF、DOCX、XLSX、TXT、CSV、DXF 或常见图片"
        )
    if not raw or len(raw) > SOURCE_LIMIT:
        raise ValueError(f"{name} 为空或超出单文件大小限制")
    return Source(name, kind, raw)


def _decode(data):
    if b"\x00" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ValueError("文件不是可读取的文本")
    for encoding in (
        "utf-8-sig",
        "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "gb18030",
    ):
        try:
            return data.decode(encoding)
        except UnicodeError:
            continue
    raise ValueError("文本编码无法识别，请转为 UTF-8")


def _ocr(source: Source, raw: bytes, location: str):
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if (
                image.format not in {"JPEG", "PNG", "TIFF", "WEBP"}
                or image.width * image.height > 24000000
            ):
                raise ValueError("图片格式不支持或像素过大")
            if getattr(image, "n_frames", 1) > 1:
                source.warn("多帧图片只读取首帧")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((2400, 2400))
            image = image.convert("RGB")
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            if len(source.images) < 2:
                image.thumbnail((1100, 1100))
                small = io.BytesIO()
                image.save(small, format="JPEG", quality=90)
                source.images.append((location, small.getvalue()))
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError) as exc:
        raise ValueError("图片不可读取，请确认文件格式与尺寸") from exc

    if not shutil.which("tesseract"):
        source.warn("本机未安装 OCR，请人工补充图片文字")
        return
    try:
        nlines = 0
        for psm in ("6", "11") if source.kind in ("drawing", "photo") else ("6",):
            r = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "chi_sim+eng", "--psm", psm],
                input=buf.getvalue(),
                capture_output=True,
                timeout=24,
                check=True,
            )
            text = r.stdout.decode("utf-8", errors="replace").strip()
            if text and not any(
                p["text"] == text and p["location"] == location for p in source.pieces
            ):
                nlines += 1
                source.add(location, text, "OCR")
        if not nlines:
            source.warn(f"{location} 无清晰文字，需确认现场信息")
    except (OSError, subprocess.SubprocessError):
        source.warn(f"{location} OCR 未完成，请核对原件")


def _pdf(source: Source):
    if not source.raw.startswith(b"%PDF-"):
        raise ValueError("PDF 文件头无效")
    pdfinfo = shutil.which("pdfinfo")
    if not (shutil.which("pdftotext") and pdfinfo):
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("缺少 PDF 读取组件，请安装 Poppler 或 pypdf") from exc
        r = PdfReader(io.BytesIO(source.raw))
        if r.is_encrypted or len(r.pages) > MAX_PAGES:
            raise ValueError("PDF 加密或超出 40 页，请解密或拆分")
        for n, page in enumerate(r.pages, 1):
            source.add(f"第{n}页", page.extract_text() or "", "PDF")
        source.warn("未启用 PDF 图像渲染，扫描页和图纸需另附图片")
        return
    with tempfile.TemporaryDirectory(prefix="presale-") as temp:
        path = Path(temp) / "document.pdf"
        path.write_bytes(source.raw)
        info = subprocess.run(
            [pdfinfo, str(path)],
            capture_output=True,
            timeout=12,
            check=True,
            env={"LC_ALL": "C"},
        ).stdout.decode("utf-8", errors="ignore")
        count = re.search(r"(?m)^Pages:\s+(\d+)", info)
        if (
            not count
            or not 1 <= int(count.group(1)) <= MAX_PAGES
            or re.search(r"Encrypted:\s+yes", info)
        ):
            raise ValueError("PDF 加密或超出 40 页，请解密或拆分")
        output = Path(temp) / "content.txt"
        subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", str(path), str(output)],
            check=True,
            timeout=20,
            capture_output=True,
        )
        if output.stat().st_size > 4000000:
            raise ValueError("PDF 解码后过大，请分段上传")
        pages = output.read_text(encoding="utf-8", errors="replace").split("\f")
        rendered = 0
        for n in range(1, int(count.group(1)) + 1):
            text = pages[n - 1].strip() if n <= len(pages) else ""
            loc = f"第{n}页"
            source.add(loc, text, "PDF")
            if len(text) >= 20 and source.kind != "drawing":
                continue
            if rendered >= 6 or not shutil.which("pdftoppm"):
                source.warn("部分扫描页或图纸未渲染，请按页核对")
                continue
            rendered += 1
            subprocess.run(
                [
                    "pdftoppm",
                    "-f",
                    str(n),
                    "-l",
                    str(n),
                    "-singlefile",
                    "-png",
                    "-scale-to",
                    "2100",
                    str(path),
                    str(Path(temp) / "raster"),
                ],
                check=True,
                timeout=20,
                capture_output=True,
            )
            _ocr(source, (Path(temp) / "raster.png").read_bytes(), loc)


def _office(source: Source, ext: str):
    with zipfile.ZipFile(io.BytesIO(source.raw)) as z:
        items = z.infolist()
        if (
            len(items) > 1200
            or sum(i.file_size for i in items) > 48 * 1024 * 1024
            or any(
                i.flag_bits & 1
                or i.file_size > 20 * 1024 * 1024
                or "vbaproject" in i.filename.lower()
                for i in items
            )
        ):
            raise ValueError("Office 文件过大、加密或含宏，请转换为普通文档")

        def xml(filename):
            data = z.read(filename)
            if b"<!DOCTYPE" in data.upper():
                raise ValueError("文档含不支持的 XML 声明")
            return etree.fromstring(
                data,
                parser=etree.XMLParser(
                    resolve_entities=False,
                    load_dtd=False,
                    no_network=True,
                    huge_tree=False,
                ),
            )

        def texts(node):
            return " ".join(t.text or "" for t in node.iter("{*}t")).strip()

        names = z.namelist()
        if ext == ".docx":
            root = xml("word/document.xml")
            for n, para in enumerate(root.iter("{*}p"), 1):
                source.add(f"段落{n}", texts(para), "DOCX")
                if n >= 6000:
                    source.warn("仅处理前 6000 段")
                    break
            if root.find(".//{*}tbl") is not None:
                for n, row in enumerate(root.iter("{*}tr"), 1):
                    if n > 1500:
                        break
                    source.add(
                        f"表格行{n}",
                        " | ".join(texts(c) for c in row.findall("{*}tc")),
                        "DOCX",
                    )
        else:
            shared = []
            if "xl/sharedStrings.xml" in names:
                shared = [texts(s) for s in xml("xl/sharedStrings.xml").iter("{*}si")]
            sheets = sorted(
                x for x in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", x)
            )
            if not sheets or len(sheets) > 32:
                raise ValueError("工作表数量无效或过多，请拆分")
            for sheet in sheets:
                for n, row in enumerate(xml(sheet).iter("{*}row"), 1):
                    if n > 2500 or source.length >= MAX_TEXT:
                        source.warn("工作表内容超过读取上限，请核对后续行")
                        break
                    cells = []
                    for c in row.iter("{*}c"):
                        if c.find("{*}f") is not None:
                            source.warn("未执行 Excel 公式，请核对计算列")
                            continue
                        val = c.findtext("{*}v") or texts(c)
                        if c.get("t") == "s":
                            val = (
                                shared[int(val)]
                                if val.isdigit() and int(val) < len(shared)
                                else ""
                            )
                        if val:
                            cells.append(val)
                    source.add(
                        f"{Path(sheet).stem} 行{row.get('r', n)}",
                        " | ".join(cells),
                        "XLSX",
                    )
        images = [
            x
            for x in names
            if re.fullmatch(r"(?:word|xl)/media/[^/]+\.(?:png|jpg|jpeg)", x, re.I)
        ]
        for n, name in enumerate(images[:3], 1):
            _ocr(source, z.read(name), f"嵌图{n}")
        if len(images) > 3:
            source.warn("仅识别前 3 张嵌图")


def _dxf(source: Source):
    text = _decode(source.raw)
    if not re.search(r"(?im)^\s*SECTION\s*$", text) or "ENTITIES" not in text.upper():
        raise ValueError("请使用 ASCII DXF，原生三维图纸请导出带标注的 PDF 或图片")
    lines = text.splitlines()
    kind = None
    for i in range(0, len(lines) - 1, 2):
        code, body = lines[i].strip(), lines[i + 1].strip()
        if code == "0":
            kind = body.upper()
        if kind in {"TEXT", "MTEXT", "ATTRIB", "DIMENSION"} and code in {"1", "3"}:
            source.add(f"{kind} 第{i + 2}行", body.replace("\\P", " "), "DXF")
    source.warn("仅识别 DXF 文字和标注，未从几何实体推断尺寸")


def parse(source: Source):
    ext = Path(source.name).suffix.lower()
    try:
        if ext in IMAGE_TYPES:
            _ocr(source, source.raw, "图片")
        elif ext == ".pdf":
            _pdf(source)
        elif ext in {".docx", ".xlsx"}:
            _office(source, ext)
        elif ext == ".dxf":
            _dxf(source)
        else:
            source.add("正文", _decode(source.raw), ext[1:].upper())
    except ValueError:
        raise
    except (
        OSError,
        KeyError,
        zipfile.BadZipFile,
        etree.XMLSyntaxError,
        subprocess.SubprocessError,
        RuntimeError,
    ) as exc:
        raise ValueError(f"{source.name} 读取失败，请检查文件是否损坏或加密") from exc
    if not source.pieces:
        source.warn("未读取到可引用的文字，需人工补充")
    return source
