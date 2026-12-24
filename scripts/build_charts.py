from __future__ import annotations

import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results" / "comparison.csv"
OUT = ROOT / "artifacts" / "figures"


def font(size: int, bold: bool = False):
    candidates = [
        Path(r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\calibrib.ttf" if bold else r"C:\Windows\Fonts\calibri.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


COLORS = {"openstack": "#365F91", "yandex": "#FFCC00"}
LABELS = {"openstack": "OpenStack SeaweedFS", "yandex": "Yandex Object Storage"}


def load_rows():
    with DATA.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def draw_grouped_chart(filename: str, metric: str, title: str, unit: str):
    rows = load_rows()
    groups = [(size, op) for size in (1, 8, 32) for op in ("GET", "PUT")]
    values = {
        (r["provider"], int(float(r["size_mib"])), r["operation"]): float(r[metric])
        for r in rows
    }
    width, height = 1800, 1000
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    title_font = font(48, True)
    axis_font = font(26)
    value_font = font(23, True)
    small_font = font(21)

    d.text((90, 50), title, fill="#111827", font=title_font)
    d.text((90, 112), f"15 наблюдений на группу, {unit}", fill="#4B5563", font=axis_font)

    left, top, right, bottom = 150, 210, 1720, 830
    max_value = max(values.values()) * 1.12
    grid_steps = 5
    for i in range(grid_steps + 1):
        y = bottom - (bottom - top) * i / grid_steps
        d.line((left, y, right, y), fill="#D9DDE3", width=2)
        label = f"{max_value * i / grid_steps:,.0f}".replace(",", " ")
        d.text((left - 18, y), label, fill="#4B5563", font=small_font, anchor="rm")

    group_width = (right - left) / len(groups)
    bar_width = group_width * 0.28
    for idx, (size, operation) in enumerate(groups):
        center = left + group_width * (idx + 0.5)
        for offset, provider in [(-0.58, "openstack"), (0.08, "yandex")]:
            value = values[(provider, size, operation)]
            x0 = center + offset * bar_width
            x1 = x0 + bar_width
            y0 = bottom - (bottom - top) * value / max_value
            d.rounded_rectangle((x0, y0, x1, bottom), radius=8, fill=COLORS[provider])
            label = f"{value:,.1f}".replace(",", " ")
            d.text(((x0 + x1) / 2, y0 - 10), label, fill="#111827", font=value_font, anchor="ms")
        d.text((center, bottom + 28), f"{size} МБ", fill="#111827", font=axis_font, anchor="ma")
        d.text((center, bottom + 64), operation, fill="#4B5563", font=small_font, anchor="ma")

    legend_y = 925
    x = 570
    for provider in ("openstack", "yandex"):
        d.rounded_rectangle((x, legend_y, x + 44, legend_y + 28), radius=6, fill=COLORS[provider])
        d.text((x + 58, legend_y + 14), LABELS[provider], fill="#111827", font=axis_font, anchor="lm")
        x += 420

    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / filename, dpi=(180, 180), optimize=True)


def main():
    draw_grouped_chart(
        "latency_p50.png",
        "latency_ms_p50",
        "Медианная задержка операций",
        "миллисекунды, меньше лучше",
    )
    draw_grouped_chart(
        "throughput.png",
        "aggregate_mib_per_second",
        "Агрегированная пропускная способность",
        "МБ/с, больше лучше",
    )
    print(f"Created charts in {OUT}")


if __name__ == "__main__":
    main()
