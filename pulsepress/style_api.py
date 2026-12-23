"""Admin workflow for personal originals and reversible editing preferences."""

from __future__ import annotations

import base64
import re
import uuid
from io import BytesIO

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Request
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, StrictBool, model_validator

import db as d
import visuals
import writing
from draft_history import Conflict
from writing import preferences as pref

router = APIRouter(prefix="/api/style")


class TextSample(BaseModel, extra="forbid"):
    name: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=50000)
    platform: pref.Scope = "通用"
    enabled: StrictBool = True
    kind: pref.SourceKind = "文章"

    @model_validator(mode="after")
    def check(self):
        if (
            not self.name.strip()
            or not self.content.strip()
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", self.name + self.content)
        ):
            raise ValueError("名称和内容不能为空，请检查控制字符")
        return self


class Change(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=100)
    platform: pref.Scope
    enabled: StrictBool
    kind: pref.Kind
    content: str | None = Field(default=None, min_length=1, max_length=50000)


class Restore(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    target: int = Field(ge=1)


def snapshot(name, content, kind, platform, enabled, colors=None):
    stats = {"配色": colors} if kind == "图片" else pref.analyze(content, kind)
    return dict(
        name=name.strip(), content=content, prefs=stats | {"类别": kind, "平台": platform, "启用": enabled}
    )


def remember(c, sid, record, rev, action):
    saved = {k: record[k] for k in ("name", "content", "prefs")}
    d.add(c, d.style_versions, profile=sid, rev=rev, snapshot=saved, action=action)


def insert(c, record):
    record["prefs"]["版本"] = 1
    sid = d.add(c, d.styles, **record)
    remember(c, sid, record, 1, "导入")
    return dict(id=sid, rev=1, message="已保存原创参考，原文仅保留在本地")


def fetch(c, sid, rev=None):
    if rev:
        # Serialize writers on both SQLite and PostgreSQL, then check the editor's version.
        table = d.styles
        c.execute(table.update().where(table.c.id == sid).values(name=table.c.name))
    sample = d.one(c, d.styles, id=sid)
    if not sample:
        raise HTTPException(404, "找不到这份参考")
    if rev and rev != pref.properties(sample)["rev"]:
        raise Conflict("参考已更新，请重新打开后编辑")
    return sample


def revise(c, original, record, action):
    sid = original["id"]
    rev = pref.properties(original)["rev"]
    if not d.one(c, d.style_versions, profile=sid, rev=rev):
        remember(c, sid, original, rev, "旧版导入")
    record["prefs"]["版本"] = rev + 1
    d.edit(c, d.styles, sid, **record)
    remember(c, sid, record, rev + 1, action)
    return dict(id=sid, rev=rev + 1, message="已保存为参考版本 " + str(rev + 1))


@router.post("")
def add(p: TextSample):
    with d.engine.begin() as c:
        return insert(c, snapshot(p.name, p.content, p.kind, p.platform, p.enabled))


@router.post("/image")
async def image(
    request: Request, name: str = "图片参考", platform: pref.Scope = "通用", enabled: bool = True
):
    if not 0 < len(name.strip()) <= 100 or re.search(r"[\x00-\x1f]", name):
        raise ValueError("请检查名称，最多 100 个字符")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 6000000:
            raise ValueError("参考图片限制为 6 MB")
    try:
        with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as im:
            if max(im.size) > 4096:
                raise ValueError()
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((1080, 1440))
            rgb.info.clear()
            pixels = rgb.resize((48, 48)).quantize(4).convert("RGB").getcolors()
            colors = ["#%02x%02x%02x" % col for _, col in sorted(pixels, reverse=True)]
    except Exception as e:
        raise ValueError("仅接受 4096 像素以内的 JPEG 或 PNG") from e
    filename = uuid.uuid4().hex + ".png"
    path = d.DATA / filename
    with path.open("xb") as file:
        rgb.save(file, format="PNG")
    try:
        with d.engine.begin() as c:
            return insert(c, snapshot(name, filename, "图片", platform, enabled, colors))
    except Exception:
        path.unlink(missing_ok=True)
        raise


@router.get("")
def overview(page: int = 1):
    with d.engine.connect() as c:
        return pref.profiles(c, page)


@router.post("/sample/{sid}/detail")
def detail(sid: int, target: int | None = None):
    """POST requires administrator access. Original reference content is not returned by state."""
    with d.engine.connect() as c:
        original = fetch(c, sid)
        current = pref.summary(original)
        stored = original
        if target is not None and target != current["rev"]:
            version = d.one(c, d.style_versions, profile=sid, rev=target)
            if not version:
                raise HTTPException(404, "找不到这份历史参考")
            stored = original | version["snapshot"]
        t = d.style_versions.c
        history = (
            c.execute(sa.select(t.rev, t.created, t.action).where(t.profile == sid).order_by(t.rev.desc()))
            .mappings()
            .all()
        )
        data = pref.summary(stored)
        if data["kind"] == "图片":
            filename = stored["content"]
            path = d.DATA / filename
            if re.fullmatch("[a-f0-9]{32}.png", filename) and not path.is_symlink() and path.is_file():
                with Image.open(path, formats=["PNG"]) as im:
                    im.thumbnail((480, 480))
                    buf = BytesIO()
                    im.save(buf, format="PNG")
                    data["preview"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(
                        "ascii"
                    )
        else:
            data["content"] = stored["content"]
        return dict(data=data, rev=current["rev"], history=[dict(r) for r in history])


@router.post("/sample/{sid}")
def change(sid: int, p: Change):
    with d.engine.begin() as c:
        original = fetch(c, sid, p.rev)
        meta = pref.properties(original)
        if meta["kind"] == "图片":
            if (
                p.kind != "图片"
                or p.content is not None
                or not p.name.strip()
                or re.search(r"[\x00-\x1f]", p.name)
            ):
                raise ValueError("图片只能编辑名称、平台与启用状态")
            row = snapshot(p.name, original["content"], p.kind, p.platform, p.enabled, meta["prefs"]["配色"])
        else:
            if p.kind == "图片" or p.content is None:
                raise ValueError("请提交完整的文字参考")
            text = TextSample(**p.model_dump(exclude={"rev"}))
            row = snapshot(text.name, text.content, p.kind, p.platform, p.enabled)
        return revise(c, original, row, "修改" if p.enabled else "停用")


@router.post("/sample/{sid}/restore")
def restore(sid: int, p: Restore):
    with d.engine.begin() as c:
        original = fetch(c, sid, p.rev)
        version = d.one(c, d.style_versions, profile=sid, rev=p.target)
        if not version or p.target >= p.rev:
            raise ValueError("请选择可恢复的旧版参考")
        return revise(c, original, version["snapshot"], f"恢复 v{p.target}")


class RuleEdit(BaseModel, extra="forbid"):
    rev: int = Field(ge=0)
    choices: pref.Choices


def rule_form(c, platform):
    t = d.style_rules.c
    items = c.execute(
        sa.select(t.rev, t.created, t.action).where(t.platform == platform).order_by(t.rev.desc())
    )
    current = pref.rules(c, platform)
    return dict(
        current=current, stats=pref.measure(c, platform), history=[dict(row) for row in items.mappings()]
    )


@router.post("/rules/{platform}/detail")
def rules(platform: pref.Platform, target: int | None = None):
    with d.engine.connect() as c:
        form = rule_form(c, platform)
        if target is not None:
            view = (
                {"choices": pref.Choices().model_dump(), "rev": 0}
                if target == 0
                else d.one(c, d.style_rules, platform=platform, rev=target)
            )
            if not view:
                raise HTTPException(404, "找不到这份历史偏好")
            form["view"] = view
        return form


@router.post("/rules/{platform}/preview")
def preview(platform: pref.Platform, p: RuleEdit):
    with d.engine.connect() as c:
        effect, stats, _, export = pref.plan(c, platform, preview=p.choices)
    if effect["rev"] != p.rev:
        raise Conflict("偏好已有新版本，请重新打开")
    example = writing.library()["上下文窗口"]
    titles = example.wx if platform == "微信" else example.xhs
    original = dict(title=titles[0], titles=titles, body=example.why + "\n\n" + example.example)
    result, applied = pref.apply(original, effect)
    cover = dict(
        theme=applied["theme"],
        motif="材料",
        template="封面",
        kind="封面",
        position=0,
        heading=result["title"],
        content=example.concept,
        accent=applied["accent"],
    )
    png = visuals.render(cover, platform, "预览 · 小北的AI实验室")
    return dict(
        original=original,
        example=result,
        applied=applied,
        stats=stats,
        preview="data:image/png;base64," + base64.b64encode(png).decode("ascii"),
        aggregate=export,
    )


@router.post("/rules/{platform}")
def save(platform: pref.Platform, p: RuleEdit):
    with d.engine.begin() as c:
        rev = pref.save_rules(c, platform, p.rev, p.choices.model_dump(), "保存偏好")
    return dict(rev=rev, message="已保存，仅影响后续创作")


class RuleRestore(Restore):
    target: int = Field(ge=0)


@router.post("/rules/{platform}/restore")
def revert(platform: pref.Platform, p: RuleRestore):
    with d.engine.begin() as c:
        if p.target >= p.rev:
            raise ValueError("请选择一份旧版偏好")
        previous = (
            d.one(c, d.style_rules, platform=platform, rev=p.target)
            if p.target
            else {"choices": pref.Choices().model_dump()}
        )
        if not previous:
            raise ValueError("找不到这份历史偏好")
        choices = pref.Choices(**previous["choices"])
        rev = pref.save_rules(
            c, platform, p.rev, choices.model_dump(), f"恢复 v{p.target}" if p.target else "恢复默认"
        )
    return dict(rev=rev, message="已恢复偏好，既有稿件保持不变")
