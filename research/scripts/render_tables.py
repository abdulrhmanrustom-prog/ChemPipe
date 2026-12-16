from pathlib import Path as P
import os, json, csv
from decimal import Decimal, ROUND_HALF_UP
import sys


def fmt(value, places=2):
    value = Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return f"{value:,.{places}f}"


def display_rows(number, t):
    if number == 2:
        return t["rows"]
    (source,) = root.glob(f"Table_{number}_*.csv")
    with source.open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    result = []
    for i, row in enumerate(data):
        if number == 3:
            text = (
                fmt(row["value"]) + "%" if row["unit"] == "%" else fmt(row["value"], 0)
            )
            result.append([row["outcome"], text])
        elif number == 4:
            x = row["value"]
            if row["unit"] == "targets":
                text = row["numerator"] + " of " + row["denominator"]
            elif row["q1"]:
                text = fmt(x) + "% (" + fmt(row["q1"]) + "–" + fmt(row["q3"]) + "%)"
            elif row["unit"] == "pp":
                text = fmt(x) + " pp"
            else:
                text = fmt(x, 3 if row["unit"] == "fold" else 0)
            result.append([row["outcome"], text])
        elif number == 5:
            scale = 100 if row["metric"] == "retention" else 1
            digits = [0, 2, 0, 4, 3, 4, 4][i]

            def val(key, d=digits):
                return fmt(Decimal(row[key]) * scale, d)

            mean, lo, hi = [
                val("Random_" + k, max(digits, 2)) for k in ("mean", "p025", "p975")
            ]
            result.append(
                [t["labels"][i], val("ChemPipe"), f"{mean} [{lo}, {hi}]", val("MaxMin")]
            )
        else:
            measures = [
                fmt(row[a]) + " ± " + fmt(row[b])
                for a, b in [
                    ("runtime_s", "sd_s"),
                    ("rate", "sd_rate"),
                    ("rss_MiB", "sd_MiB"),
                ]
            ]
            result.append(
                [
                    fmt(row["records"], 0),
                    *measures,
                    fmt(row["retained"], 0),
                    fmt(row["excluded_pct"]),
                    row["after"],
                ]
            )
    return result


from reportlab.pdfbase.pdfmetrics import registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

for name, ext in [("A", ""), ("AB", "bd"), ("AI", "i")]:
    registerFont(
        TTFont(
            name,
            str(P(os.environ.get("ARIAL_DIR", "C:/Windows/Fonts")) / "arial")
            + ext
            + ".ttf",
        )
    )


def length(t, font="A"):
    return stringWidth(t, font, 11)


def wrap(s, w, font="A"):
    lines = []
    for para in s.split("\n"):
        line = ""
        for word in para.split():
            if length(word, font) > w:
                print("OVER", word, w)
            if line and length(line + " " + word, font) > w:
                lines.append(line)
                line = ""
            line = (line + " " + word).strip()
        lines.append(line)
    return lines


root = P(__file__).resolve().parents[1] / "results"
dest = root.parent / "generated"
dest.mkdir(exist_ok=True)
names = {
    2: "Chemical_Validation_and_Reproducibility",
    3: "COCONUT_Chemical_Library_Reduction",
    4: "LIT_PCBA_Known_Active_Compound_Retention",
    5: "Structural_Diversity_and_Representation",
    6: "Computational_Performance_and_Scalability",
}
for t in json.loads((root / "Manuscript_Tables.json").read_bytes()):
    number = int(t["key"])
    if str(number) not in sys.argv[1:]:
        continue
    out = Canvas(str(dest / f"Table_{number}_{names[number]}.pdf"))
    out.setTitle(t["title"])
    out.setAuthor("ChemPipe")
    W, H = (842, 595) if t["land"] else (595, 842)
    w = sum(t["widths"])
    pad = 4
    out.setPageSize((W, H))
    x = (W - w) / 2
    y = H - 48

    def put(xx, yy, s, font="A", right=False):
        out.setFont(font, 11)
        (out.drawRightString if right else out.drawString)(xx, yy, s)

    def rule(y):
        out.setLineWidth(0.75)
        out.line(x, y, x + w, y)

    title = t["title"]
    put(x, y - 11, "Table " + t["key"], "AB")
    y -= 21
    for line in wrap(title, w, "AI"):
        put(x, y - 11, line, "AI")
        y -= 15
    y -= 10
    rule(y)
    for i, vals in enumerate([t["headers"]] + display_rows(number, t)):
        group = len(vals) == 1
        widths = [w] if group else t["widths"]
        font = "AI" if group else "A"
        lines = [wrap(s, cw - 9, font) for s, cw in zip(vals, widths)]
        h = 14 * max(map(len, lines)) + 2 * pad
        xx = x
        for j, (ls, cw) in enumerate(zip(lines, widths)):
            right = not group and j not in t["left"]
            for k, txt in enumerate(ls):
                put(
                    xx + (cw - 4 if right else 4),
                    y - (h - 14 * len(ls)) / 2 - 11 - k * 14,
                    txt,
                    font,
                    right,
                )
            xx += cw
        y -= h
        if not i:
            rule(y)
    rule(y)
    y -= 9
    note = "Note. " + t["note"]
    for j, line in enumerate(wrap(note, w - 2)):
        if not j:
            put(x, y - 11, "Note.", "AI")
            put(x + length("Note. ", "AI"), y - 11, line[6:])
        else:
            put(x, y - 11, line)
        y -= 15
    assert y >= 34
    out.showPage()
    out.save()
