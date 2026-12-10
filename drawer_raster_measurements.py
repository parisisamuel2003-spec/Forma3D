"""Read a labeled exploded drawer's printed metrics and cross-check its cut list."""
from collections import Counter, defaultdict
import csv
import io
import re
import subprocess

import fitz
from PIL import Image, ImageOps

from grouped_metric_cut_list import read as read_cut_list

_MM = re.compile(r"(\d{2,4})\s*mm",re.I)
_DRAWER_HEADING = "medidas da gaveta pronta"


def _label_lines(tsv, size):
    groups = defaultdict(list)
    w,h = size
    if min(w,h)<=0:
        return []
    for row in csv.DictReader(io.StringIO(tsv),delimiter="\t",quoting=csv.QUOTE_NONE):
        if row.get("level") != "5" or not row.get("text","").strip():
            continue
        key = tuple(row[k] for k in ("block_num","par_num","line_num"))
        try:
            confidence = float(row["conf"])
            x,y,dx,dy = (int(row[k]) for k in ("left","top","width","height"))
        except (ValueError,TypeError):
            continue
        groups[key].append((row["text"],confidence,x,y,x+dx,y+dy))
    res = []
    for g in groups.values():
        line = " ".join(i[0] for i in sorted(g,key=lambda v:v[2]))
        m = _MM.fullmatch(line)
        if not m or any(i[1]<70 for i in g):
            continue
        box = (min(i[2] for i in g)/w,min(i[3] for i in g)/h,
               max(i[4] for i in g)/w,max(i[5] for i in g)/h)
        if not 0<=box[0]<box[2]<=1 or not 0<=box[1]<box[3]<=1:
            continue
        res.append((int(m[1]),box))
    return res


def _layout(labels):
    # Notes on the end face are stacked left; the parallel side-length
    # dimensions are stacked lower-right. Never turn pixel spans into mm.
    if len(labels)!=4:
        return None
    left = sorted((v for v in labels if v[1][2]<.42),key=lambda item:item[1][1])
    right = sorted((v for v in labels if v[1][0]>.46),key=lambda item:item[1][1])
    if len(left)!=2 or len(right)!=2:
        return None
    if not (left[0][1][3]<left[1][1][1]<right[0][1][1] and right[0][1][3]<right[1][1][1]):
        return None
    return left+right


def _crop(page):
    if page.rotation or not any(s.strip().casefold()==_DRAWER_HEADING for s in page.get_text().splitlines()):
        return None
    images = page.get_image_info()
    if len(images)!=1:
        return None
    box = fitz.Rect(images[0]["bbox"])
    if not page.rect.contains(box) or not 100<=min(box.width,box.height)<=max(box.width,box.height)<=950:
        return None
    return box


def _scan(page,box,args, zoom, mode):
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),clip=box,colorspace=fitz.csGRAY,alpha=False)
    im = Image.frombytes("L",(pix.width,pix.height),pix.samples)
    if mode=="auto":
        im = ImageOps.autocontrast(im)
    elif mode=="threshold":
        im = im.point(lambda v:255 if v>205 else 0)
    buf=io.BytesIO()
    im.save(buf,format="PNG")
    p=subprocess.run(args,input=buf.getvalue(),capture_output=True,timeout=12,check=True)
    return _label_lines(p.stdout.decode("utf-8"),im.size)


def read_view(page,tessdata=None,*,command="tesseract"):
    box = _crop(page)
    if box is None:
        return None
    args=[command,"stdin","stdout","--psm","11","-l","eng"]
    if tessdata is not None:
        args.extend(("--tessdata-dir",str(tessdata)))
    args.extend(("-c","tessedit_create_tsv=1"))
    try:
        variants = [_layout(_scan(page,box,args,z,m))
                    for z,m in ((2.7,"auto"),(3.,"gray"),(3.,"threshold"),(3.3,"auto"))]
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return None
    valid = [x for x in variants if x]
    keys = Counter(tuple(n for n,_ in v) for v in valid)
    if len(keys)!=1 or len(valid)<2:
        return None
    records = valid[0]
    # A matching number in another part of the page is not a confirming vote.
    if any(abs(a-b)>.045 for rec in valid[1:] for (_,r),(_,s) in zip(records,rec) for a,b in zip(r,s)):
        return None
    def absolute(r):
        return [box.x0+box.width*r[0],box.y0+box.height*r[1],
                box.x0+box.width*r[2],box.y0+box.height*r[3]]
    return {"page":page.number+1,"labels_mm":tuple(n for n,_ in records),
            "label_boxes_pt":tuple(absolute(r) for _,r in records),"agreeing_passes":len(valid)}


def check_cut_geometry(rows,view):
    """Return checked envelope evidence, not placed parts."""
    if not view:
        return None
    width,height,box_depth,full_depth = view["labels_mm"]
    drawer = [r for r in rows if r["group"].startswith("gaveta")]
    if len(drawer)!=4 or len({r["group"] for r in drawer})!=1:
        return None
    roles = {r["role"]:r for r in drawer}
    if set(roles)!={"laterais","traseira","fundo","frente"}:
        return None
    a,b,c,f=(roles[key] for key in ("laterais","traseira","fundo","frente"))
    if not (a["quantity"]==2 and b["quantity"]==c["quantity"]==f["quantity"]==1):
        return None
    side_len,side_h,t = a["size_mm"]
    back_w,back_h,back_t = b["size_mm"]
    bottom_w,bottom_len,bottom_t = c["size_mm"]
    fascia_w,fascia_h,fascia_t = f["size_mm"]
    if (back_w!=bottom_w or width!=back_w+2*t or height!=side_h or side_h!=back_h
            or box_depth!=side_len or bottom_len+back_t!=box_depth
            or full_depth!=box_depth+fascia_t or not (t==back_t==bottom_t==fascia_t)
            or not (fascia_w>=width and fascia_h>=height)):
        return None
    return {"box_mm":(width,box_depth,height),"depth_with_front_mm":full_depth,
            "front_mm":(fascia_w,fascia_h,fascia_t),"source_view":view,"cut_list_page":a["page"],
            "side_mm":(t,side_len,side_h),"back_mm":(back_w,back_t,back_h),
            "bottom_mm":(bottom_w,bottom_len,bottom_t)}


def inspect(doc,tessdata=None):
    """Keep evidence in the same document and reject multiple matching views/lists."""
    if not 2<=len(doc)<=15 or doc.needs_pass:
        return None
    view_pages = [p.number for p in doc if _crop(p) is not None]
    if len(view_pages)!=1:
        return None
    lists = [items for p in doc if (items:=read_cut_list(p))]
    if len(lists)!=1:
        return None
    return check_cut_geometry(lists[0],read_view(doc[view_pages[0]],tessdata))
