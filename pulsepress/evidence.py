"""Origin records and claim-scoped checks. Only public metadata is compared."""

import html
import json
import re
from collections import defaultdict
from urllib.parse import quote, unquote, urljoin, urlsplit

import sqlalchemy as sa

import bulletins
import channels
import db as d
import distribution_evidence as distributors
import editions
import model_mentions
from catalog import CATALOG, REPOS, describe, destination, publisher_host
from correlate import text_key
from monitor import ORIGINAL
from webread import Document, ReadError, article_url
from writing import changes

DIRECT = {"机构声明", "项目发布", "发行登记", "官方教程", "机构项目", "会议论文", "期刊论文", "预印本"}
PRIMARY = {"机构声明", "项目发布", "官方教程", "机构项目", "会议论文", "期刊论文", "预印本"}
INDIRECT = {"论文导读", "行业周刊", "论文索引", "聚合线索", "产品目录", "搜索线索", "社区线索", "用户订阅"}


def references(c, event_id=None):
    """Keep every observation, including secondary links which point at one canonical item."""
    sources = {s["id"]: describe(s) for s in d.rows(c, d.sources)}
    query = (
        sa.select(d.observations, d.raw.c.event, d.raw.c.terms, d.raw.c.tags, d.features.c.identity)
        .join(d.raw, d.raw.c.id == d.observations.c.item)
        .join(d.features, d.features.c.item == d.raw.c.id)
    )
    if event_id is not None:
        query = query.where(d.raw.c.event == event_id)
    events = defaultdict(list)
    for r in c.execute(query.order_by(d.observations.c.id)).mappings():
        spec = sources[r["source"]]
        m = r["details"] or {}
        host = urlsplit(r["url"]).hostname
        listed = m.get("listed_source")
        claim = spec.attribution
        if spec.kind in ("rss", "news") and spec.attribution in ORIGINAL and not publisher_host(spec, host):
            claim = "外链线索"
        events[r["event"]].append(
            dict(
                id=r["id"],
                item=r["item"],
                title=r["title"],
                url=r["url"],
                name=spec.name,
                owner=spec.owner,
                category=spec.category,
                channel=claim,
                kind=spec.kind,
                trust=spec.trust if claim == spec.attribution else min(7, spec.trust),
                original=claim in PRIMARY,
                eligible=claim in ORIGINAL,
                host=host,
                published=r["published"],
                created=r["created"],
                observed=r["updated"],
                excerpt=r["summary"] or "",
                region=spec.region,
                terms=r["terms"],
                tags=r["tags"],
                identity=r["identity"],
                heat=m.get("heat"),
                metric=m.get("metric"),
                match=m.get("match"),
                reason=m.get("reason"),
                project_field=m.get("project_field"),
                version=m.get("version"),
                prerelease=m.get("prerelease", False),
                time_hint=m.get("time_hint"),
                time_label=m.get("time_label"),
                listed_source=listed,
                destination=destination(m.get("related_to"), r["url"]),
                via=m.get("via"),
                citations=m.get("citations", []),
                title_zh=m.get("title_zh"),
                parallel=m.get("parallel"),
                parallel_warning=m.get("parallel_warning"),
                byline=m.get("byline"),
                scope=m.get("scope"),
                doi=m.get("doi"),
                status="已取得订阅元数据" if claim in ORIGINAL else "仅有线索，尚未核对原文",
                route=m.get("route", "原采集渠道"),
            )
        )
    for rows in events.values():
        rows.sort(
            key=lambda r: (
                -int(r["original"]),
                -int(r["eligible"]),
                -r["trust"],
                -int(bool(r["published"])),
                -int(len(r["excerpt"]) >= 80),
                -r["id"] if r["kind"] == "bulletin" else r["id"],
            )
        )
    return events


def coverage(refs):
    """Independent reporting candidates must not be copies, translations or links to a shared statement."""
    owners = set()
    statements = set()
    unique = []
    copies = 0
    indirect = 0
    external = []
    for ref in refs:
        if not ref["eligible"]:
            indirect += 1
            continue
        owner = ref["owner"]
        urls = {ref["url"], *ref["citations"]}
        if ref["via"]:
            urls.add(ref["via"])
        excerpt = text_key(ref["excerpt"])
        if (
            owner in owners
            or urls.intersection(statements)
            or ref["match"] == "syndication"
            or any(
                r["url"] == ref["url"]
                or (len(excerpt) >= 35 and text_key(r["excerpt"]) == excerpt)
                or (r["host"] == ref["host"] and r["host"] not in ("github.com", "pypi.org"))
                for r in unique
            )
        ):
            copies += 1
            continue
        owners.add(owner)
        statements.update(urls)
        unique.append(ref)
        if (
            ref["channel"] == "媒体报道"
            and len(excerpt) >= 35
            and not re.search(
                r"转载|转自|据.{1,12}报道|press release|syndicated|originally published|according to",
                ref["excerpt"],
                re.I,
            )
        ):
            external.append(owner)
    primary = sorted({r["owner"] for r in unique if r["original"]})
    candidates = sorted(set(external) - set(primary))
    if not unique:
        status = "仅有间接线索，缺少原文核验"
    elif len(owners) == 1:
        status = "只有一个发布主体，独立证据不足"
    elif candidates and (primary or len(candidates) > 1):
        status = "存在其他机构的报道，需逐条比对说法"
    else:
        status = "有多个出处，证据独立性待核"
    return dict(
        owners=sorted(owners),
        primary=primary,
        candidates=candidates,
        copies=copies,
        indirect=indirect,
        observations=len(refs),
        status=status,
    )


def meta_tag(text, name):
    for tag in re.findall(r"<meta\b[^>]{1,2048}>", text[:180_000], re.I):
        if re.search(r"""(?:property|name)=["']""" + re.escape(name) + """["']""", tag, re.I):
            match = re.search(r"""content=["']([^"']+)["']""", tag, re.I)
            if match:
                return html.unescape(match[1])
    return ""


def github_release(ref, read):
    """An exact canonical path plus a release page title, not an arbitrary tag mention."""
    url = ref["url"]
    repo = REPOS.get(ref["name"])
    if (
        not repo
        or not ref["version"]
        or unquote(urlsplit(url).path) != f"/{repo}/releases/tag/{ref['version']}"
        or urlsplit(url).hostname != "github.com"
    ):
        return "标签路径与订阅项目不符", False
    text = read(url).decode(errors="replace")
    path = meta_tag(text, "og:url")
    actual = urlsplit(urljoin(url, path))
    if (
        path
        and actual.hostname == "github.com"
        and unquote(actual.path) == unquote(urlsplit(url).path)
        and re.search(r"<title>Release [^<]*" + re.escape(repo) + r"[^<]*</title>", text, re.I)
    ):
        return "项目发布页的规范地址和标签一致（同源）", True
    return "未匹配发布页规范地址与项目名", False


def project_record(ref, read):
    u = urlsplit(ref["url"])
    if u.hostname != "github.com" or not re.fullmatch(r"/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", u.path):
        return "仓库地址待人工核对", False
    name = u.path.lstrip("/")
    data = json.loads(read("https://api.github.com/repos/" + name))
    if (
        data.get("full_name", "").casefold() == name.casefold()
        and not data.get("private")
        and not data.get("fork")
    ):
        return "核到公开仓库归属，仅确认仓库存在", True
    return "仓库归属尚未确定", False


def file_record(ref, read):
    path = urlsplit(ref["via"] if ref["name"] == "Hugging Face" and ref["via"] else ref["url"])
    if path.hostname != "github.com" or not re.fullmatch(
        r"/(?:huggingface/blog|openai/openai-cookbook|anthropics/anthropic-cookbook)/blob/main/[\w./%+-]+",
        path.path,
    ):
        return "资料路径需人工打开", False
    body = read("https://raw.githubusercontent.com" + path.path.replace("/blob/main/", "/main/")).decode(
        errors="replace"
    )
    if path.path.endswith(".ipynb"):
        data = json.loads(body)
        # Only title metadata is considered; never run or import notebook code.
        body = "\n".join(
            "".join(c.get("source", []))[:1500] for c in data["cells"][:5] if c.get("cell_type") == "markdown"
        )
    key = text_key(ref["title"])
    if key and key in text_key(body[:7000]):
        return "官方文件标题一致（同源）", True
    if len(body) > 80:
        return "官方文件可读，文件标题与目录需人工比对", False
    return "文件元数据不足", False


def acl_record(ref, read):
    spec = next((s for s in CATALOG.values() if s.name == ref["name"] and s.kind == "acl"), None)
    volume = spec and (spec.project or "2026.aacl")
    if not volume or not re.fullmatch(
        r"https://aclanthology\.org/" + re.escape(volume) + r"-[\w-]+\.\d+", ref["url"]
    ):
        return "论文条目与订阅卷号不符", False
    key = ref["url"].rsplit("/", 1)[-1]
    raw = read(spec.url, prefix=spec.sample_bytes) if spec.sample_bytes else read(spec.url)
    doc = Document(raw, spec.url, 200, {})
    entry = next(channels.proceedings(doc, target=key, expected=volume, sample_bytes=spec.sample_bytes), None)
    if not entry or text_key(entry.title) != text_key(ref["title"]):
        return "官方论文目录未匹配到原题名", False
    matched = ["编号", "题名"]
    for key, label in [("doi", "DOI"), ("byline", "署名")]:
        if ref.get(key):
            if entry.meta.get(key) != ref[key]:
                return f"官方论文目录的{label}有变化，需复核", False
            matched.append(label)
    return "官方论文目录" + "、".join(matched) + "一致（同源），实验结论待查", True


def check_page(ref, read):
    if ref["kind"] == "bulletin":
        return editions.check(ref, read)
    if ref["kind"] == "journal":
        return bulletins.check(ref, read)
    if ref["kind"] == "acl":
        return acl_record(ref, read)
    if ref["kind"] in ("github", "atom"):
        return github_release(ref, read)
    if ref["kind"] == "org" or (ref["kind"] == "robotics" and ref["host"] == "github.com"):
        return project_record(ref, read)
    if ref["kind"] == "cookbook" or (ref["name"] == "Hugging Face" and ref["via"]):
        return file_record(ref, read)
    if ref["kind"] == "pypi":
        return "已取得包索引，登记信息见下方", False
    if ref["kind"] in ("npm", "crates"):
        return "已核到发行登记，属于同一项目渠道", True
    # Do not turn outbound links from untrusted feeds into arbitrary server GETs.
    allow = {urlsplit(s.url).hostname for s in CATALOG.values() if s.kind in ("rss", "news")}
    allow.update({"arxiv.org", "aclanthology.org"})
    if ref["host"] not in allow or ref["kind"] == "custom":
        return "请手动打开原始链接核对", False
    url = article_url(ref["url"])
    text = read(url).decode(errors="replace")
    title = meta_tag(text, "og:title") or meta_tag(text, "citation_title")
    if not title:
        hit = re.search(r"<title[^>]*>([^<]+)</title>", text, re.I)
        title = html.unescape(hit[1]) if hit else ""
    wanted = text_key(ref["title"])
    if wanted and len(wanted) >= 6 and wanted in text_key(title):
        return "原始页面标题一致，仅核到题名", True
    return "原页可读，题名需人工比对", False


def package(ref, read):
    spec = next((s for s in CATALOG.values() if s.name == ref["name"] and s.kind == "pypi"), None)
    package = (
        spec.project
        if spec
        else {
            "OpenAI Python": "openai",
            "vLLM": "vllm",
            "Transformers": "transformers",
            "LlamaIndex": "llama-index",
        }.get(ref["name"])
    )
    version = (ref.get("version") or "").removeprefix("v")
    if not package or not re.fullmatch(r"[\w.-]{1,45}", version):
        return None
    link = "https://pypi.org/pypi/" + package + "/" + quote(version) + "/json"
    result = dict(
        name="PyPI · " + package,
        owner=ref["owner"],
        url=link,
        published=None,
        excerpt=f"登记文件只支持核对 {package} {version} 的版本和上传时间。",
        channel="发行登记",
        verified=False,
        status="登记未核实（同一项目）",
    )
    try:
        data = json.loads(read(link))
        info = data["info"]
        if (
            info["version"] == version
            and info["name"].casefold().replace("_", "-") == package
            and data["urls"]
        ):
            result.update(
                status="包名、版本及发行文件匹配（同一项目）",
                verified=True,
                published=min(x["upload_time_iso_8601"] for x in data["urls"]),
            )
    except (ValueError, KeyError, TypeError, ReadError):
        result["status"] = "未取得完整的包登记信息"
    return result


def other_projects(c, analysis):
    result = []
    owners = set()
    for hit in analysis.get("model_peers", [])[: model_mentions.MAX_OTHERS]:
        # Follow only an internal event reference, never a supplied comparison URL.
        rows = references(c, hit["event"])[hit["event"]]
        if rows and rows[0]["id"] == hit["reference"] and rows[0]["owner"] not in owners:
            result.append(rows[0])
            owners.add(rows[0]["owner"])
    return result


def study(refs, analysis, read, peers=()):
    if not refs:
        raise ValueError("事件缺少可追溯记录")
    report = coverage(refs)
    evidence = []
    primary_body = ""
    for i, ref in enumerate(refs[:12]):
        checked = False
        status = "保留出处，超出本次原文请求上限"
        if i < 4:
            try:
                if i == 0 and (peers or changes.supports(ref)):
                    status, checked, primary_body = model_mentions.read_project(ref, read, check_page)
                else:
                    status, checked = check_page(ref, read)
            except ReadError as exc:
                status = f"原文未核到 · {exc}"
            except (ValueError, KeyError, TypeError, OSError):
                status = "原文格式或网络异常"
        evidence.append(
            {
                k: ref.get(k)
                for k in (
                    "id",
                    "title",
                    "name",
                    "url",
                    "published",
                    "time_hint",
                    "time_label",
                    "excerpt",
                    "via",
                    "citations",
                    "channel",
                    "owner",
                    "listed_source",
                    "destination",
                    "byline",
                    "doi",
                    "scope",
                    "parallel",
                    "parallel_warning",
                    "version",
                    "reason",
                    "route",
                )
            }
            | dict(status=status, verified=checked)
        )
    lead = refs[0]
    pack = package(lead, read)
    if pack:
        evidence.append(pack)
    separate = distributors.records(lead, read)
    verified = [e for e in evidence if e["verified"]]
    evidence.extend(dict(checked=d.now(), **row) for row in separate)
    candidates = [x for x in verified if x["owner"] in report["candidates"] and x["channel"] == "媒体报道"]
    other = report["status"]
    if candidates:
        other += f"。{len(candidates)} 条其他媒体题名匹配，报道内容仍需复核"
    pending = "确认原始链接、发布时间、实施条件和适用范围"
    if warning := next((r["parallel_warning"] for r in refs if r.get("parallel_warning")), None):
        pending = warning["warning"] + "。两版均出自同一项目。"
    elif lead["version"]:
        pending = "确认是否为稳定版、对应仓库及变更范围。用例验证需另行记录"
    elif lead["category"] == "论文":
        pending = "核对作者、论文版本、实验设置、数据集和同行评审状态"
    findings = {
        "来源陈述": lead["title"],
        "证据归属": f"{len(refs)} 条记录，{len(report['owners'])} 个可归属发布主体，{report['copies']} 条同源或转载，{report['indirect']} 条线索",
        "原始核对": f"{len(verified)} 条元数据匹配。只涉及各条目明确注明的字段",
        "独立核验": other,
        "待核问题": pending,
        "编辑建议": analysis.get("impact", "先核对原文"),
    }
    if separate:
        findings["版本对照"] = distributors.describe(separate)
    if passages := changes.passages(lead, primary_body, d.now()):
        evidence[0]["passages"] = passages
        findings["发布原句"] = (
            f"摘要中有 {len(passages)} 处具体改动与发布正文一致。写稿只引用与所选角度相关的句子，实际效果仍待验证。"
        )
    if peers:
        records = model_mentions.compare(
            lead, primary_body, peers, read, check_page, d.datetime.now(d.TZ).date()
        )
        if records:
            evidence[0]["comparisons"] = [dict(checked=d.now(), **record) for record in records]
            findings["型号对读"] = model_mentions.summary(records)
    return evidence, findings
