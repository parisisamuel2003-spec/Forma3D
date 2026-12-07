from pathlib import Path
import json
import os
import time
from PIL import Image, ImageDraw, ImageFont
import vision
from single_panel import Q
from engine import parse_geometry

vision.endpoint = lambda: os.environ["FORMA3D_BUILD_API"]
report = {"expected_mm": [1200, 600, 18], "progress": [], "model_calls": []}
out = Path("qa_ai_diagnostic.json")
def save():
    body = json.dumps(report, ensure_ascii=True, indent=2)
    out.write_text(body + "\n", encoding="utf-8")
def progress(message):
    report["progress"].append(message)
    print(message.encode("ascii", "backslashreplace").decode(), flush=True)
    save()
original_api = vision.api
def logged_api(route, payload=None, timeout=15):
    entry = {"route": route}
    report["model_calls"].append(entry)
    start = time.monotonic()
    try:
        data = original_api(route, payload, timeout)
        entry.update({k: data[k] for k in ("model", "done_reason", "prompt_eval_count", "eval_count", "load_duration", "eval_duration") if k in data})
        if route == "chat":
            entry["message_content"] = data.get("message", {}).get("content", "")[:16000]
        return data
    except Exception as exc:
        entry["error"] = str(exc)
        raise
    finally:
        entry["elapsed_s"] = round(time.monotonic() - start, 2)
        save()
vision.api = logged_api
im = Image.new("RGB", (1000, 700), "white")
d = ImageDraw.Draw(im)
font = ImageFont.truetype("arial.ttf", 32)
d.rectangle((200, 120, 800, 420), outline="black", width=3)
d.text((330, 65), "1200 mm", font=font, fill="black")
d.text((35, 250), "600 mm", font=font, fill="black")
d.rectangle((200, 510, 800, 519), outline="black", width=2)
d.text((350, 530), "18 mm", font=font, fill="black")
d.text((200, 5), "PAINEL - uma chapa retangular", font=font, fill="black")
d.text((200, 430), "VISTA SUPERIOR", font=font, fill="black")
d.text((200, 590), "VISTA FRONTAL", font=font, fill="black")
save()
try:
    report["ocr"] = vision.offline_ocr(im)
except Exception as exc:
    report["ocr_error"] = str(exc)
start = time.monotonic()
session = {}
try:
    labeled = Image.new("RGB", (1250, 850), "white")
    pen = ImageDraw.Draw(labeled)
    pen.rectangle((120,80,780,420), outline="black", width=3)
    labels = ("Chapa retangular unica", "Largura: 1177 mm", "Profundidade: 483 mm", "Espessura: 23 mm")
    for i, label in enumerate(labels):
        pen.text((140, 470+65*i), label, font=ImageFont.truetype("arial.ttf", 46), fill="black")
    prior_calls = len(report["model_calls"])
    tick = time.monotonic()
    labeled_result = vision.analyze(labeled, "", "")
    report["explicit_without_qwen"] = {"overall_mm": labeled_result.get("overall_mm"), "calls": len(report["model_calls"])-prior_calls, "s": round(time.monotonic()-tick, 2)}
    assert report["explicit_without_qwen"]["overall_mm"]==[1177,483,23] and report["explicit_without_qwen"]["calls"]==0
    result = vision.analyze(im, "", "", progress=progress, session=session)
    report["result"] = result
    if result.get("questions") == [Q] and not result.get("pieces"):
        report["targeted_only"] = True
        initial_calls = len(report["model_calls"])
        result = vision.analyze(im, "", Q+": 600 mm", session=session, progress=progress)
        report["resume_calls"] = len(report["model_calls"])-initial_calls
        report["after_confirmation"] = result
        assert report["resume_calls"] == 0, "The answer must resume without another generation"
    spec, parts, questions, warnings = parse_geometry(result)
    report["parsed"] = {"spec_valid": spec is not None, "sizes_mm": [p.size for p in parts], "questions": questions, "warnings": warnings}
    report["exact"] = spec is not None and len(parts) == 1 and all(abs(a-b) < 0.5 for a,b in zip(parts[0].size, report["expected_mm"]))
    if report["exact"]:
        from engine import skp, dxf
        skp(spec,parts,"qa_panel.skp")
        dxf(spec,parts,"qa_panel.dxf",faces=True)
        from openskp import SkpFile
        import ezdxf
        report["skp_instances"] = len(SkpFile.open("qa_panel.skp").parse().root.instances)
        report["dxf_faces"] = len(ezdxf.readfile("qa_panel.dxf").modelspace().query("3DFACE"))
        assert report["skp_instances"]==1 and report["dxf_faces"]==6
except Exception as exc:
    report["error"] = f"{type(exc).__name__}: {exc}"
finally:
    report["elapsed_s"] = round(time.monotonic() - start, 2)
    save()
print(out.read_text(encoding="utf-8"), flush=True)
if "error" in report or not report.get("exact"):
    raise SystemExit(1)
