"""Render the framework's bilingual package index and its transparent SVG header."""

import base64
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
GROUPS = (
    ("HTTP and auth", "وب و دسترسی", "http fastapi litestar"),
    ("Database", "پایگاه داده", "sql sqlalchemy tortoise oxyde"),
    ("Tasks and events", "تسک و پیام", "taskiq celery faststream"),
    ("State and caching", "دادهٔ مشترک و کش", "redis cache"),
    ("Search and graphs", "جست‌وجو، بردار و گراف", "es ts qdrant chroma neo4j"),
    ("File processing", "فایل و ذخیره‌سازی", "files storage docs pdf image av"),
    ("Application tools", "ابزارهای برنامه", "helpers cli security locale tabular"),
    ("Computation", "محاسبات", "numpilio wingpilio"),
    ("Releases", "انتشار", "flow"),
)


def table(packages: list[dict], fa: bool) -> str:
    available = {p["name"].removeprefix("papilio-"): p for p in packages}
    lines = ["| بخش | بسته‌ها |" if fa else "| Area | Packages |", "| --- | --- |"]
    for en, pr, keys in (*GROUPS, ("More libraries", "کتابخانه‌های دیگر", "")):
        row = []
        for key in keys.split() if keys else sorted(available):
            item = available.pop(key, None)
            if item:
                row.append(f"[`{item['name']}`](https://github.com/{item['repo']})")
        if row:
            lines.append(f"| {pr if fa else en} | {' · '.join(row)} |")
    return "\n".join(lines)


def palette(package: dict, local: Path | None) -> tuple[str, str]:
    if local:
        source = local / package["repo"].split("/")[1]
        if package["name"] == "wingpilio":
            source = local / "wings"
        svg = (source / "assets/logo-dark.svg").read_bytes()
    else:
        from urllib.error import HTTPError

        url = f"https://raw.githubusercontent.com/{package['repo']}/{package['branch']}/assets/logo-dark.svg"
        try:
            with urlopen(url, timeout=20) as response:
                svg = response.read()
        except HTTPError as error:
            if error.code != 404:
                raise
            svg = b"<svg/>"
    gradient = ElementTree.fromstring(svg).find(".//*[@id='accent']")
    if gradient is not None:
        color = gradient[0].attrib["stop-color"]
        if re.fullmatch("#[0-9a-fA-F]{6}", color):
            return package["name"], color
    return package["name"], "#" + hashlib.sha256(package["name"].encode()).hexdigest()[:6]


def flight(index: int, count: int, name: str, color: str) -> str:
    # Each side uses a staggered formation. Wings fold around their own thorax.
    side = -1 if index % 2 == 0 else 1
    column = index // 2 % 4
    row = index // 8
    rows = (count + 7) // 8
    x = 600 + side * (283 + column * 74 + (row % 2) * 18)
    y = 180 + (row - (rows - 1) / 2) * min(74, 288 / rows) + side * (column - 1.5) * 12
    size = min(1, 4 / rows) * (0.72 + 0.12 * ((index * 7) % 4))
    delay = index / count * 3
    return f'''  <g transform="translate({x} {y:.2f}) rotate({-side * 20}) scale({size:.3f})" color="{color}">
    <title>{name}</title>
    <g class="flight" style="--dx:{-side * (abs(x - 600) - 165)}px;--dy:{180 - y:.2f}px;--delay:{delay:.3f}s">
      <g class="flutter"><use href="#butterfly"/></g>
    </g>
  </g>'''


def banner(colors: list[tuple[str, str]], theme: str) -> str:
    logo = base64.b64encode((ASSETS / f"logo-{theme}.png").read_bytes()).decode()
    formation = "\n".join(flight(i, len(colors), *pair) for i, pair in enumerate(colors))
    template = (ROOT / ".github/scripts/family.svg").read_text()
    return (
        template.replace("{{formation}}", formation)
        .replace("{{logo}}", logo)
        .replace("{{brightness}}", "4" if theme == "dark" else "1")
    )


def update(packages: list[dict], local: Path | None = None) -> None:
    libraries = [p for p in packages if p["name"] != "papilio"]
    if not libraries:
        raise ValueError("No matching public distributions. Keeping the last successful index.")
    colors = [palette(p, local) for p in libraries]
    changes = {}
    for theme in ("light", "dark"):
        changes[ASSETS / f"banner-{theme}.svg"] = banner(colors, theme)
    for name in ("README.md", "README.fa.md"):
        path = ROOT / name
        before, body = path.read_text().split("<!-- family:start -->")
        _, after = body.split("<!-- family:end -->")
        content = table(libraries, name == "README.fa.md")
        changes[path] = (
            before + "<!-- family:start -->\n\n" + content + "\n\n<!-- family:end -->" + after
        )
    for target, value in changes.items():
        target.write_text(value)


if __name__ == "__main__":
    update(json.loads(Path(sys.argv[1]).read_text())["packages"])
