import base64
from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from markdown_it import MarkdownIt

import db as d
import visuals
from writing import production


def html(c, a, images=False, urls=None):
    doc = MarkdownIt("commonmark", {"html": False}).disable(["image", "link", "autolink"]).render(a["body"])
    for el, style in {
        "h2": "font-size:20px;color:#146e79;margin-top:32px",
        "p": "margin:16px 0",
        "blockquote": "border-left:3px solid #19838b;padding-left:12px;margin:0;color:#607182",
    }.items():
        doc = doc.replace(f"<{el}>", f'<{el} style="{style}">')
    note = production.sources(c, a)
    refs = "".join(
        f'<p><a href="{escape(v["url"])}">{escape(v["name"])} · {escape(v["url"])}</a></p>'
        for v in note["evidence"]
    )
    if images:
        for v in d.rows(c, d.assets, d.assets.c.article == a["id"], d.assets.c.position):
            if v["kind"] == "封面":
                continue
            src = (
                urls[v["id"]]
                if urls
                else "data:image/png;base64,"
                + base64.b64encode(visuals.render(v, a["platform"], d.config(c)["watermark"])).decode()
            )
            image = f'<img src="{escape(src)}" alt="{escape(v["heading"])}" style="max-width:100%">'
            if "##" not in doc and "把过程画成" in doc:
                doc = doc.replace("把过程画成", image + "把过程画成")
            else:
                doc += image
    return f'<section style="font:16px/1.9 sans-serif;color:#26384b;overflow-wrap:anywhere"><h1>{escape(a["title"])}</h1>{doc}<h3>资料来源</h3>{refs}</section>'


def pack(c, a):
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        for v in d.rows(c, d.assets, d.assets.c.article == a["id"], d.assets.c.position):
            z.writestr(
                f"{v['position'] + 1:02}-{v['kind']}.png",
                visuals.render(v, a["platform"], d.config(c)["watermark"]),
            )
        z.writestr("article.html", '<meta charset="UTF-8">' + html(c, a, True))
        z.writestr("文案.txt", "\n\n".join(a[key] for key in ["title", "body", "tags", "comment"]))
    return out.getvalue()
