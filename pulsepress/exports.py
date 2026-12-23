import base64
import re
from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from markdown_it import MarkdownIt

import draft_history as history
import model_mentions
import visuals
from webread import public_url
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
    refs = ""
    for v in note["evidence"]:
        if v.get("channel") == "下游发行记录":
            continue
        try:
            target = escape(public_url(v["url"]))
        except ValueError:
            refs += f"<p>{escape(v['name'])} · 链接待核对</p>"
            continue
        label = escape(v.get("title") or v["url"])
        refs += f'<p style="font-size:14px;margin:8px 0"><a href="{target}" style="color:#146e79">{escape(v["name"])} · {label}</a></p>'
    if images:
        view = history.book(c, a)
        for v in view["assets"]:
            if v["kind"] == "封面":
                continue
            src = (
                urls[v["id"]]
                if urls
                else "data:image/png;base64,"
                + base64.b64encode(visuals.render(v, a["platform"], view["watermark"])).decode()
            )
            image = f'<img src="{escape(src)}" alt="{escape(v["heading"])}" style="max-width:100%">'
            caption = escape(v["heading"])
            element = f'<section style="margin:22px auto">{image}<p style="font-size:13px;color:#65748b;text-align:center">{caption}</p></section>'
            if a["platform"] == "微信" and v["kind"] == "原理图":
                flow = next(
                    (
                        m
                        for m in re.finditer(r"<p[^>]*>(?:<strong>)?[^<\n]*(?:</strong>)?</p>", doc)
                        if m.group().count("→") >= 2
                    ),
                    None,
                )
                if flow:
                    doc = doc[: flow.end()] + element + doc[flow.end() :]
                else:
                    headings = list(re.finditer(r"</h2>", doc))
                    cut = (
                        headings[1].end()
                        if len(headings) > 1
                        else (doc.rfind("<p") if "#AI知识" in doc else len(doc))
                    )
                    cut = max(0, cut)
                    doc = doc[:cut] + element + doc[cut:]
            else:
                doc += element
    return f'<section style="font:16px/1.9 sans-serif;color:#26384b;overflow-wrap:anywhere"><h1 style="font-size:23px;line-height:1.5;margin:12px 0 22px">{escape(a["title"])}</h1>{doc}<h3>资料来源</h3>{refs}</section>'


def pack(c, a):
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        view = history.book(c, a)
        for v in view["assets"]:
            z.writestr(
                f"{v['position'] + 1:02}-{v['kind']}.png",
                visuals.render(v, a["platform"], view["watermark"]),
            )
        z.writestr("article.html", '<meta charset="UTF-8">' + html(c, a, True))
        z.writestr("文案.txt", "\n\n".join(a[key] for key in ["title", "body", "tags", "comment"]))
        sources = production.sources(c, a)["evidence"]
        comparisons = sources[0].get("comparisons") if sources else None
        if comparisons:
            lines = ["编辑参考 · 型号对读", model_mentions.BOUNDARY]
            for item in comparisons:
                lines.extend(["", item["label"], item["reason"], "回读时间 " + item["checked"]])
                for side in ("lead", "other"):
                    record = item[side]
                    lines.extend(
                        [
                            f"{record['owner']} · {record['name']} · {record['label']} {record['date']}",
                            record["url"],
                            record["excerpt"] or "未取得对应原句",
                        ]
                    )
            z.writestr("编辑参考-型号对读.txt", "\n".join(lines))
        versions = [v for v in sources if v.get("channel") == "下游发行记录"]
        if versions:
            text = ["编辑核对用，清单只支持版本对照。功能、性能和安全性需要另行验证。"]
            for v in versions:
                text.extend(["", v["name"], v["status"], v["url"]])
            z.writestr("编辑参考-下游版本.txt", "\n".join(text))
        if a["platform"] == "微信":
            z.writestr("摘要.txt", a["intro"])
            links = "\n".join(
                f"- {v['name']} · {v['url']}" for v in sources if v.get("channel") != "下游发行记录"
            )
            z.writestr("正文.md", f"# {a['title']}\n\n{a['body']}\n\n## 资料来源\n\n{links}\n")
    return out.getvalue()
