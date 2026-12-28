"""文件只使用本地生成样例。所有模型单测均使用确定性返回，不请求推理服务。"""

from io import BytesIO
import json
import shutil
from zipfile import ZipFile

import pytest
from PIL import Image
import httpx

from app.modules.presale.services.lifecycle import intake, local_ai, requirements


def source(name="样例.txt", kind="agreement", body=b"CT: 45s"):
    return intake.parse(intake.validate_source(name, kind, body))


def office(files):
    buf = BytesIO()
    with ZipFile(buf, "w") as bundle:
        for path, data in files.items():
            bundle.writestr(path, data)
    return buf.getvalue()


def indexed(result):
    return {f["key"]: f for f in result["fields"]}


def test_multisource_conflict_and_questions():
    inquiry = source(
        body="产品：控制板；节拍：35秒；工位数：2；供电：220V；通信：CAN、MES".encode()
    )
    drawing = source(
        "drawing.dxf",
        "drawing",
        b"0\nSECTION\n2\nENTITIES\n0\nTEXT\n1\nCT: 45s\n0\nMTEXT\n1\nCAN / MES\n0\nENDSEC\n0\nEOF\n",
    )
    result = requirements.analyze([inquiry, drawing], False)
    rows = indexed(result)
    assert rows["cycle"]["state"] == "conflict"
    assert rows["cycle"]["value"] == ""
    assert rows["power"]["value"] == "220V"
    assert rows["cycle"]["candidates"][1]["location"] == "TEXT 第8行"
    assert "几何" in drawing.warnings[0]
    assert all(q["question"] for q in result["questions"])
    assert any("协议版本" in q["question"] for q in result["questions"])
    with pytest.raises(ValueError, match="节拍"):
        requirements.confirmed_values(result, {"cycle": "待定"})


def test_equivalent_cycle_units_are_not_conflicting():
    result = requirements.analyze(
        [source(body=b"CT: 45000ms"), source(body="节拍：45秒/件".encode())], False
    )
    assert indexed(result)["cycle"]["state"] == "candidate"
    assert len(indexed(result)["cycle"]["candidates"]) == 2


def test_office_files_keep_location_and_ignore_formula():
    word = source(
        "协议.docx",
        "agreement",
        office(
            {
                "word/document.xml": '<w:document xmlns:w="word"><w:body><w:p><w:r><w:t>FCT</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:t>产品</w:t></w:tc><w:tc><w:t>电源板</w:t></w:tc></w:tr></w:tbl></w:body></w:document>'
            }
        ),
    )
    assert word.pieces[1]["location"] == "表格行1"
    book = source(
        "参数.xlsx",
        "supplement",
        office(
            {
                "xl/sharedStrings.xml": "<sst><si><t>精度：±0.5%</t></si></sst>",
                "xl/worksheets/sheet1.xml": '<worksheet><row r="13"><c t="s"><v>0</v></c><c><f>UNUSED()</f><v>999</v></c></row></worksheet>',
            }
        ),
    )
    assert book.pieces == [
        {"method": "XLSX", "location": "sheet1 行13", "text": "精度：±0.5%"}
    ]
    assert any("公式" in w for w in book.warnings)
    rows = indexed(requirements.analyze([word, book], False))
    assert rows["product"]["value"] == "电源板"
    assert rows["accuracy"]["value"] == "精度：±0.5%"


@pytest.mark.parametrize(
    "name,body",
    [
        ("../bad.txt", b"test"),
        ("contract.docm", b"test"),
        ("x.png", b"not a png"),
        ("test.pdf", b"wrong header"),
        ("model.dxf", b"binary"),
        ("office.xlsx", b"bad zip"),
        ("spec.docx", office({"word/vbaProject.bin": b"macro"})),
        ("spec.docx", office({"word/document.xml": "<!DOCTYPE d><d/>"})),
        ("empty.csv", b""),
        ("binary.txt", b"x\x00y"),
    ],
)
def test_invalid_input_never_becomes_requirement(name, body):
    with pytest.raises(ValueError):
        source(name, body=body)


def test_oversize_truncation_and_unknown_encoding(monkeypatch):
    monkeypatch.setattr(intake, "SOURCE_LIMIT", 10)
    with pytest.raises(ValueError):
        source(body=b"0" * 11)
    monkeypatch.setattr(intake, "MAX_TEXT", 3)
    doc = source(body="测试文档".encode("gb18030"))
    assert doc.pieces[0]["text"] == "测试文"
    assert doc.warnings


def test_photo_without_ocr_does_not_become_measurement(monkeypatch):
    monkeypatch.setattr(intake.shutil, "which", lambda name: None)
    image = BytesIO()
    Image.new("RGB", (18, 12), "white").save(image, format="PNG")
    photo = source("现场.png", "photo", image.getvalue())
    assert not photo.pieces and photo.images and photo.warnings
    monkeypatch.setattr(local_ai, "available", lambda: False)
    result = requirements.analyze([photo], True)
    assert result["engine"] == "rules"
    assert any("净尺寸" in q["question"] for q in result["questions"])
    assert not any(f["value"] for f in result["fields"])


def test_ignore_hallucinated_wrong_or_irrelevant_model_output(monkeypatch):
    doc = source("diagram.txt", "drawing", b"FCT\nMES / CAN\nCT: 45s")
    monkeypatch.setattr(local_ai, "available", lambda: True)

    def complete(schema, prompt, image=None):
        if image:
            return local_ai.Visual(observations=["设备近旁有立柱", "精度 0.9%"])
        return local_ai.Extracted(
            facts=[
                dict(source=0, field="power", value="MES / CAN", evidence="MES / CAN"),
                dict(source=0, field="equipment", value="FCT", evidence="FCT"),
                dict(source=0, field="site", value="9m×8m", evidence="场地9m×8m"),
                dict(source=5, field="cycle", value="CT: 55s", evidence="CT: 55s"),
            ]
        )

    doc.images.append(("嵌图1", b"placeholder"))
    monkeypatch.setattr(local_ai, "_complete", complete)
    result = requirements.analyze([doc], True)
    rows = indexed(result)
    assert not rows["power"]["value"] and not rows["site"]["value"]
    assert rows["equipment"]["candidates"][0]["ai_verified"] is True
    assert result["engine"] == "local" and result["discarded"] == 3
    assert rows["accuracy"]["state"] == "missing"
    assert rows["accuracy"]["candidates"][0]["method"] == "视觉候选"
    assert all("距离" not in q["question"] for q in result["questions"])


def test_no_external_fallback_or_cross_host_redirects(monkeypatch):
    monkeypatch.setenv("PRESALE_AI_PORT", "https://invalid.example")
    assert not local_ai.available()
    monkeypatch.setenv("PRESALE_AI_PORT", "12555")
    received = []

    def handler(request):
        assert request.url.host == "127.0.0.1" and request.url.port == 12555
        received.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": local_ai.MODEL}]})
        assert json.loads(request.content)["model"] == local_ai.MODEL
        return httpx.Response(307, headers={"Location": "https://invalid.example"})

    original = httpx.Client

    def local_only(*args, **kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(local_ai.httpx, "Client", local_only)
    result = requirements.analyze([source()], True)
    assert result["engine"] == "rules" and result["warnings"]
    assert received == ["/api/tags", "/api/chat"]
    requirements.analyze([source()], False)
    assert len(received) == 2


@pytest.mark.skipif(
    not (shutil.which("pdfinfo") and shutil.which("pdftotext")), reason="Poppler 未安装"
)
def test_real_pdf_text_page_and_page_limit(monkeypatch):
    from reportlab.pdfgen import canvas

    output = BytesIO()
    doc = canvas.Canvas(output)
    for n in (35, 45):
        doc.drawString(100, 710, f"Sample detail sheet / FCT  CT: {n}s")
        doc.showPage()
    doc.save()
    result = source("spec.pdf", "agreement", output.getvalue())
    assert [p["location"] for p in result.pieces] == ["第1页", "第2页"]
    assert (
        indexed(requirements.analyze([result], False))["cycle"]["state"] == "conflict"
    )
    monkeypatch.setattr(intake, "MAX_PAGES", 1)
    with pytest.raises(ValueError, match="拆分"):
        source("spec.pdf", "agreement", output.getvalue())
