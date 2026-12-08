#!/usr/bin/env python3
"""Draws the diagrams of ../../robotic-swope.md with matplotlib, as SVG files.

    python3 mkdiagrams.py <outdir>      (normally this folder)

Set PREVIEW=<dir> to also write PNG copies there, for checking.

The look follows the diagrams of the lco-software reports (docs/images/*/mkdiagrams.py in
that repository): a title and a one-line point, rounded boxes with a bold first line, grey
"rooms" with an uppercase label, and the colors below. Coordinates are pixels from the top
left, as in an SVG file.

layers.svg       chimera's layers of objects
t80s.svg         chimera at T80S
opd.svg          chimera at OPD, on the LNA 40 cm
flags.svg        the Supervisor's flag states
night.svg        how a night is shared between Supervisor, RobObs and Scheduler
swope-today.svg  Swope's control chain today
proposed.svg     the proposed robotic system
interlocks.svg   the six interlock layers and the watchdog
may-open.svg     the checks before the dome opens
weather.svg      how the Supervisor picks a weather reading
"""

import math
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Polygon  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
PREVIEW = os.environ.get("PREVIEW")
DPI = 100
PT = 72 / DPI  # one pixel, in points
W = 1120  # every figure has the same width, so text has the same size in the document

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"],
        "svg.fonttype": "none",
        "svg.hashsalt": "robotic-swope",
        "lines.scale_dashes": False,
    }
)

INK = "#1c1c1c"
ROOM = "#f5f5f1"
# box classes: fill, stroke, stroke width (px), dash (px)
BOX = {
    "room": (ROOM, "#bdbdb2", 1.2, None),
    "dm": ("#e2effa", "#2a6fb0", 1.5, None),  # chimera, used as it is
    "lnk": ("#efe6f6", "#7b3fa0", 1.5, None),  # chimera-swope drivers
    "srv": ("#e4f4e4", "#2e7d32", 1.5, None),  # running or allowed
    "new": ("#fff4c2", "#b8860b", 1.6, None),  # new work
    "pc": ("#fff1dc", "#c26a00", 1.5, None),  # people
    "dev": ("#ffffff", "#7a7a7a", 1.2, None),  # hardware and services
    "bad": ("#fdecea", "#c62828", 1.5, None),  # refused, failed
    "note": ("#fffbe6", "#c9b458", 1.0, None),  # a note in the night sequence
    "none": ("#fafafa", "#b0b0b0", 1.2, (5, 4)),
}
# text classes: size (px), color, weight
TEXT = {
    "t": (19, INK, "bold"),
    "st": (14, "#444444", "normal"),
    "h": (14, INK, "bold"),
    "b": (13, INK, "normal"),
    "s": (12, "#444444", "normal"),
    "lab": (12, "#666666", "bold"),
}
# line classes: color, width (px), dash (px)
LINE = {
    "arr": ("#333333", 2.0, None),
    "arrd": ("#333333", 2.0, (6, 4)),
    "life": ("#9a9a9a", 1.2, (4, 4)),
    "bus": ("#333333", 2.0, None),
}


class Fig:
    def __init__(self, h, title, subtitle=None):
        self.h = h
        self.fig = plt.figure(figsize=(W / DPI, h / DPI), dpi=DPI)
        self.fig.patch.set_facecolor("white")
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(h, 0)
        self.ax.axis("off")
        self.txt(20, 30, title, "t")
        if subtitle:
            self.txt(20, 52, subtitle, "st")

    # text ------------------------------------------------------------------------------
    def txt(self, x, y, s, cls="s", ha="left", bg=False):
        size, color, weight = TEXT[cls]
        t = self.ax.text(
            x,
            y,
            s,
            fontsize=size * PT,
            color=color,
            fontweight=weight,
            ha=ha,
            va="baseline",
            zorder=6,
        )
        if bg:
            t.set_bbox(
                dict(fc=bg if isinstance(bg, str) else "white", ec="none", pad=1.2)
            )
        return t

    def lines(self, x, y, rows, cls="s", ha="left", lh=15, bg=False):
        for i, r in enumerate(rows):
            self.txt(x, y + i * lh, r, cls, ha, bg)

    def width(self, t):
        return t.get_window_extent(renderer=self.fig.canvas.get_renderer()).width

    # shapes ----------------------------------------------------------------------------
    def rect(self, cls, x, y, w, h, rx=6, z=3):
        fc, ec, lw, dash = BOX[cls]
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={rx}",
                fc=fc,
                ec=ec,
                lw=lw * PT,
                ls=(0, tuple(d * PT for d in dash)) if dash else "-",
                zorder=z,
            )
        )

    def box(self, cls, x, y, w, h, rows, nbold=1, lh=16):
        self.rect(cls, x, y, w, h)
        y0 = y + h / 2 - (len(rows) - 1) * lh / 2 + 5
        for i, r in enumerate(rows):
            self.txt(x + w / 2, y0 + i * lh, r, "h" if i < nbold else "s", "center")

    def room(self, x, y, w, h, label):
        self.rect("room", x, y, w, h, rx=10, z=0.5)
        self.txt(x + 16, y + 22, label.upper(), "lab")

    # lines and arrows ------------------------------------------------------------------
    def path(self, pts, cls="arr", head="end"):
        """A polyline; head is None, "end", "start" or "both"."""
        color, lw, dash = LINE[cls]
        pts = [tuple(p) for p in pts]
        hl = 13  # arrowhead length
        draw = list(pts)
        if head in ("end", "both"):
            draw[-1] = self._back(pts[-2], pts[-1], hl - 2)
            self._head(pts[-2], pts[-1], color, hl)
        if head in ("start", "both"):
            draw[0] = self._back(pts[1], pts[0], hl - 2)
            self._head(pts[1], pts[0], color, hl)
        xs, ys = zip(*draw)
        self.ax.add_line(
            Line2D(
                xs,
                ys,
                color=color,
                lw=lw * PT,
                ls=(0, tuple(d * PT for d in dash)) if dash else "-",
                solid_capstyle="butt",
                solid_joinstyle="miter",
                zorder=2,
            )
        )

    @staticmethod
    def _back(p0, p1, d):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        n = math.hypot(dx, dy)
        return (p1[0] - dx / n * d, p1[1] - dy / n * d)

    def _head(self, p0, p1, color, hl, hw=11):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        n = math.hypot(dx, dy)
        ux, uy = dx / n, dy / n
        bx, by = p1[0] - ux * hl, p1[1] - uy * hl
        self.ax.add_patch(
            Polygon(
                [
                    p1,
                    (bx - uy * hw / 2, by + ux * hw / 2),
                    (bx + uy * hw / 2, by - ux * hw / 2),
                ],
                closed=True,
                fc=color,
                ec=color,
                lw=0.5 * PT,
                zorder=2.5,
            )
        )

    # legend ----------------------------------------------------------------------------
    def legend(self, y, swatches=(), samples=(), x=30):
        """samples: (line class, label); swatches: (box class, label)."""
        for cls, label in samples:
            self.path(
                [(x, y - 4), (x + 46, y - 4)],
                cls,
                head="end" if cls.startswith("arr") else None,
            )
            t = self.txt(x + 56, y, label, "s")
            x += 56 + self.width(t) + 34
        for cls, label in swatches:
            if x > W - 160:
                x, y = 30, y + 26
            self.rect(cls, x, y - 11, 18, 13, rx=2)
            t = self.txt(x + 26, y, label, "s")
            x += 26 + self.width(t) + 34

    def save(self, name):
        self.fig.savefig(os.path.join(OUT, name), format="svg", metadata={"Date": None})
        if PREVIEW:
            self.fig.savefig(
                os.path.join(PREVIEW, name.replace(".svg", ".png")), format="png"
            )
        plt.close(self.fig)


# 1. chimera's layers -----------------------------------------------------------------------
f = Fig(
    640,
    "chimera in layers",
    "Controllers use only the standard interfaces, so the same controller runs on any "
    "telescope that has drivers for its hardware.",
)
X, BW = 160, 640
rows = [
    (
        "dm",
        85,
        [
            "Controllers: hardware-agnostic tasks",
            "Supervisor, RobObs, Scheduler, Autofocus, PointVerify, sky flats",
        ],
    ),
    ("dm", 191, ["Core", "the Manager publishes every object on the bus"]),
    (
        "dm",
        297,
        [
            "Instruments: one standard interface per device type",
            "Telescope, Dome, Camera, FilterWheel, Focuser, WeatherStation",
        ],
    ),
    (
        "lnk",
        403,
        ["Drivers: vendor protocols", "TCS JSON, OpenTPL, TheSkyX, PWI4, serial lines"],
    ),
    ("dev", 509, ["Hardware"]),
]
for cls, y, r in rows:
    f.box(cls, X, y, BW, 58 if len(r) > 1 else 46, r)
for (_, y, _), (_, y2, _), lab in zip(
    rows,
    rows[1:],
    [
        "instrument calls and events",
        "interface methods",
        "vendor protocol",
        "Ethernet, serial, USB",
    ],
):
    f.path([(480, y + 58), (480, y2)], head="both")
    f.txt(492, (y + 58 + y2) / 2 + 4, lab)
f.lines(
    830,
    424,
    [
        "A Swope port adds drivers.",
        "The core and the controllers",
        "are used as they are.",
    ],
    "b",
    lh=17,
)
f.legend(
    608,
    [
        ("dm", "chimera, the same at every site"),
        ("lnk", "drivers, one per kind of hardware"),
        ("dev", "hardware"),
    ],
)
f.save("layers.svg")


# 2 and 3. chimera at T80S and at OPD -------------------------------------------------------
def site(name, title, subtitle, room_label, wx, sup, rob, ctl, hw, sup_hw):
    f = Fig(680, title, subtitle)
    wh = 22 + 16 * (len(wx) - 1) + 20
    f.box("dev", 30, 152 - wh / 2, 280, wh, wx)
    f.room(340, 85, 500, 345, room_label)
    f.box("dm", 370, 125, 200, 54, sup)
    f.box("dm", 370, 235, 200, 54, rob)
    f.box("dm", 370, 345, 200, 62, ["Scheduler"])
    f.box("dm", 610, 345, 200, 62, ctl)
    f.box("pc", 900, 125, 190, 54, ["People", "by Telegram"])
    hh = 22 + 16 * (len(hw) - 1) + 20
    f.box("dev", 340, 490, 500, hh, hw)
    f.path([(310, 152), (370, 152)])
    f.path([(570, 140), (900, 140)], head="both")
    f.path([(570, 166), (870, 166), (870, 490 + hh / 2), (840, 490 + hh / 2)])
    f.lines(880, 320, sup_hw)
    f.path([(470, 179), (470, 235)])
    f.txt(482, 211, "start and stop")
    f.path([(470, 289), (470, 345)])
    f.txt(482, 321, "next program")
    f.path([(570, 376), (610, 376)])
    f.path([(470, 407), (470, 490)])
    f.txt(482, 463, "point and expose")
    f.path([(710, 407), (710, 490)])
    f.legend(
        650,
        [("dm", "chimera"), ("pc", "people"), ("dev", "weather stations and hardware")],
    )
    f.save(name)


site(
    "t80s.svg",
    "chimera at T80S",
    "Three weather stations, a Supervisor in charge of the night, and every device on Ethernet.",
    "chimera, on several hosts",
    [
        "Weather stations, in order",
        "1. T80S mast: Vaisala and cloud sensor",
        "2. LCOGT station",
        "3. Blanco 4 m station, with seeing",
    ],
    ["Supervisor"],
    ["RobObs"],
    ["Controllers", "AutoAlign, PointVerify,", "sky flats, QC"],
    [
        "Hardware, all on Ethernet",
        "ASTELCO telescope, hexapod and cover",
        "ASH dome with slit and flap",
        "T80SCam with filters and shutter",
        "Dome fans, M1 fan, lamps",
    ],
    ["open, close,", "park, fans"],
)

site(
    "opd.svg",
    "chimera at OPD, on the LNA 40 cm",
    "One process on one Linux computer. The vendor programs for mount and focuser run beside it.",
    "one chimera process under systemd",
    [
        "Weather stations, in order",
        "Station 0: OPD station",
        "humidity, wind, temperature",
        "Station 1: AAG Cloud Watcher",
        "transparency and rain",
    ],
    ["Supervisor", "14 checklist files"],
    ["RobObs", "10 projects"],
    ["Controllers", "Autofocus, AutoSkyFlat,", "image transfer"],
    [
        "Hardware",
        "Paramount ME via TheSkyX",
        "Focuser, rotator and M1 fan via PWI4",
        "QHY600 and FLI filter wheel",
        "Dome on a serial line",
    ],
    ["open, close,", "park"],
)


# 4. flag states ------------------------------------------------------------------------------
f = Fig(
    590,
    "The Supervisor's flags",
    "Each object has one flag. Opening is allowed only from ready or operating, and a lock "
    "lasts until its last key is released.",
)
BWD, BH = 120, 46
C = {
    "unset": (160, 210),
    "ready": (450, 210),
    "operating": (800, 210),
    "error": (1020, 210),
    "lock": (160, 440),
    "close": (450, 440),
}
cls = {
    "unset": "none",
    "ready": "srv",
    "operating": "srv",
    "error": "dev",
    "lock": "dev",
    "close": "dev",
}
for k, (cx, cy) in C.items():
    f.box(cls[k], cx - BWD / 2, cy - BH / 2, BWD, BH, [k])
f.ax.add_patch(Circle((48, 210), 7, fc="#333333", ec="none", zorder=3))
f.path([(55, 210), (100, 210)])
f.path([(220, 210), (390, 210)])
f.txt(305, 202, "first set", ha="center")
f.path([(510, 199), (740, 199)])
f.txt(625, 191, "slew or program begins", ha="center")
f.path([(740, 221), (510, 221)])
f.txt(625, 239, "tracking stops or program ends", ha="center")
f.path([(860, 210), (960, 210)])
f.lines(910, 238, ["program ends", "in ERROR"], ha="center")
f.path([(1020, 187), (1020, 130), (450, 130), (450, 187)])
f.txt(735, 122, "cleared by a person or a recovery item", ha="center")
f.path([(435, 233), (435, 417)])
f.txt(426, 330, "park, end of night", ha="right")
f.path([(465, 417), (465, 233)])
f.lines(474, 318, ["unpark, or a rule", "sets ready"])
f.path([(800, 233), (800, 440), (510, 440)])
f.txt(810, 340, "stop_all")
f.path([(395, 230), (205, 417)])
f.txt(300, 292, "locked with a key", ha="right")
f.path([(390, 430), (220, 430)])
f.txt(305, 422, "locked with a key", ha="center")
f.path([(220, 452), (390, 452)])
f.txt(305, 470, "last key released", ha="center")
f.lines(
    560,
    504,
    [
        "Several keys can hold one object: wind, humidity, rain, sunup, operator.",
        "A rule that tries to set a locked object to ready is refused.",
    ],
    "b",
    lh=18,
)
f.legend(
    566,
    [
        ("srv", "the Supervisor may open"),
        ("dev", "opening refused"),
        ("none", "before the first set"),
    ],
)
f.save("flags.svg")


# 5. a night ------------------------------------------------------------------------------
P = {"W": 110, "S": 300, "R": 490, "Q": 680, "T": 860, "P": 1035}
heads = {
    "W": ("dev", ["Weather stations"]),
    "S": ("dm", ["Supervisor"]),
    "R": ("dm", ["RobObs"]),
    "Q": ("dm", ["Scheduler"]),
    "T": ("dev", ["Telescope, dome", "and camera"]),
    "P": ("pc", ["Person on call"]),
}
sections = [
    (
        "evening",
        [
            ("note", "S", "every cycle: read the time, the weather and the flags"),
            ("S", "T", "after sunset: unpark, open slit, dome track"),
            ("S", "R", "start"),
            ("S", "P", "dome open, with a photo"),
        ],
    ),
    (
        "observing, until the Supervisor stops the night",
        [
            ("R", "R", "pick the best program for now"),
            ("R", "Q", "add program and wake"),
            ("Q", "T", "point, focus, expose"),
            ("T", "Q", "frames", "reply"),
            ("Q", "R", "program ended OK, ERROR or ABORTED", "reply"),
        ],
    ),
    (
        "wind closes the dome, and the hold time reopens it",
        [
            ("W", "S", "wind above the limit", "reply"),
            ("S", "T", "close slit"),
            ("S", "R", "stop_all"),
            ("S", "S", "lock dome with key wind"),
            ("S", "P", "closed on wind"),
            ("W", "S", "wind below the limit for 30 min", "reply"),
            ("S", "S", "release key wind"),
            ("S", "T", "open slit again"),
            ("S", "R", "start"),
        ],
    ),
    (
        "morning twilight",
        [
            ("S", "R", "stop_all"),
            ("S", "T", "close slit, park"),
            ("S", "S", "lock dome with key sunup"),
        ],
    ),
]
DY, SELF, NOTE = 30, 40, 38


def step(m):
    return NOTE if m[0] == "note" else SELF if m[0] == m[1] else DY


H = 140 + sum(30 + sum(step(m) for m in ms) + 14 for _, ms in sections) + 60
f = Fig(
    H,
    "How a night is shared",
    "The Supervisor decides whether the telescope may observe. RobObs decides what to observe, "
    "and the Scheduler runs it.",
)
for k, x in P.items():
    cls_, rows_ = heads[k]
    f.box(cls_, x - 75, 76, 150, 48, rows_, nbold=2)
    f.path([(x, 124), (x, H - 54)], "life", head=None)
y = 140
for label, ms in sections:
    hgt = 30 + sum(step(m) for m in ms) + 6
    f.room(20, y, 1080, hgt, label)
    y += 38
    for m in ms:
        a, b, text = m[0], m[1], m[2]
        if a == "note":
            f.rect("note", P[b] - 100, y - 4, 330, 26, rx=3, z=3)
            f.txt(P[b] - 90, y + 13, text, "s")
            y += NOTE
        elif a == b:
            x = P[a]
            f.path([(x, y), (x + 34, y), (x + 34, y + 16), (x + 2, y + 16)])
            f.txt(x + 42, y + 12, text, bg=ROOM)
            y += SELF
        else:
            x1, x2 = P[a], P[b]
            f.path(
                [(x1, y + 8), (x2 + (-2 if x2 > x1 else 2), y + 8)],
                "arrd" if len(m) > 3 else "arr",
            )
            f.txt((x1 + x2) / 2, y + 1, text, ha="center", bg=ROOM)
            y += DY
    y += 14
f.legend(H - 20, [], [("arr", "command"), ("arrd", "reply or reading")])
f.save("night.svg")


# 6. Swope today ------------------------------------------------------------------------------
f = Fig(
    660,
    "Swope today",
    "An observer drives the telescope from two programs and does by hand everything the "
    "software cannot do.",
)
f.box("pc", 430, 78, 180, 44, ["Observer"])
f.room(40, 150, 700, 120, "control room")
f.box("srv", 70, 190, 270, 56, ["TPS on Windows", "telescope GUI"])
f.box(
    "srv",
    380,
    190,
    330,
    56,
    ["Swope CCD app on a Mac", "camera, filters, focus, telescope window"],
)
f.box(
    "pc",
    790,
    170,
    300,
    76,
    [
        "By hand",
        "key switch, Console Power, mirror cover,",
        "platform, flat lamp, E-stops",
    ],
)
f.box(
    "srv", 50, 330, 280, 56, ["Swope-TCS on a Raspberry Pi", "JSON over TCP port 50000"]
)
f.box("dev", 420, 330, 190, 56, ["env-api", "site weather and seeing"])
f.box("dev", 640, 330, 190, 56, ["CCD server", "and dewar"])
f.path([(470, 122), (470, 138), (205, 138), (205, 190)])
f.path([(545, 122), (545, 190)])
f.path([(610, 100), (940, 100), (940, 170)])
f.path([(190, 246), (190, 330)])
f.path([(400, 246), (400, 296), (290, 296), (290, 330)])
f.path([(540, 330), (540, 246)])
f.txt(549, 292, "advisory display")
f.path([(420, 358), (330, 358)])
f.txt(375, 378, "refraction only", ha="center")
f.path([(700, 246), (700, 330)])
f.room(40, 450, 1050, 140, "telescope and dome")
f.box("dev", 70, 495, 200, 64, ["RA and Dec drives", "on CAN bus"])
f.box(
    "dev",
    300,
    495,
    290,
    64,
    ["Dome PLC", "rotation, shutter, windscreen,", "lights, platform sensor"],
)
f.box("dev", 620, 495, 190, 64, ["Focus and tube fans"])
f.box("dev", 840, 495, 140, 64, ["Guider"])
f.path([(190, 386), (190, 425)], head=None)
f.path([(170, 425), (910, 425)], "bus", head=None)
for x in (170, 445, 715):
    f.path([(x, 425), (x, 495)])
f.path([(910, 426), (910, 495)], head="both")
f.txt(920, 470, "both ways")
f.path([(1030, 246), (1030, 450)])
f.legend(
    630,
    [
        ("pc", "people"),
        ("srv", "Swope software in service"),
        ("dev", "hardware and services"),
    ],
)
f.save("swope-today.svg")


# 7. the proposed system ----------------------------------------------------------------------
f = Fig(
    880,
    "Proposed system",
    "chimera takes the observer's place on the instrument Mac. A watchdog elsewhere can close "
    "the dome if chimera goes quiet.",
)
f.box("dev", 330, 80, 300, 50, ["env-api", "swope, dupont and magellan stations"])
f.room(40, 160, 770, 545, "Swope instrument Mac")
f.room(60, 200, 730, 400, "chimera, started by launchd")
f.box("lnk", 90, 245, 180, 54, ["Weather stations", "0, 1 and 2"])
f.box("dm", 330, 245, 180, 54, ["Supervisor"])
f.box("dm", 330, 335, 180, 54, ["RobObs"])
f.box("dm", 330, 425, 180, 54, ["Scheduler"])
f.box("dm", 90, 421, 180, 62, ["Controllers", "Autofocus, PointVerify,", "sky flats"])
f.box(
    "lnk",
    330,
    520,
    430,
    56,
    ["Swope instruments", "telescope, dome, focuser, camera, fans"],
)
f.box("srv", 400, 625, 290, 50, ["Swope CCD app", "TCP 51911"])
f.box("dev", 430, 745, 230, 44, ["CCD server"])
f.box(
    "new",
    860,
    245,
    230,
    66,
    ["Watchdog", "on another host,", "it can only stop and close"],
)
f.box("pc", 860, 380, 170, 50, ["Person on call"])
f.box("srv", 860, 520, 230, 56, ["Swope-TCS", "TCP 50000"])
f.box("dev", 860, 640, 230, 56, ["Drives, dome PLC, focus"])
f.path([(330, 105), (300, 105), (300, 258), (270, 258)])
f.path([(630, 105), (975, 105), (975, 245)])
f.path([(270, 286), (330, 286)])
f.path([(420, 299), (420, 335)])
f.txt(430, 322, "start and stop")
f.path([(420, 389), (420, 425)])
f.txt(430, 412, "next program")
f.path([(420, 479), (420, 520)])
f.path([(180, 483), (180, 548), (330, 548)])
f.path([(510, 290), (660, 290), (660, 520)])
f.lines(670, 400, ["open, close,", "park"])
f.path([(510, 258), (860, 258)], "arrd")
f.txt(690, 251, "heartbeat", ha="center", bg=ROOM)
f.path([(510, 274), (830, 274), (830, 405), (860, 405)], head="both")
f.path([(945, 311), (945, 380)])
f.path([(1060, 311), (1060, 520)])
f.lines(1052, 466, ["stop and", "close shutter"], ha="right")
f.path([(760, 548), (860, 548)])
f.path([(975, 576), (975, 640)])
f.path([(545, 576), (545, 625)])
f.path([(545, 675), (545, 745)])
f.legend(
    830,
    [
        ("dm", "chimera, used as it is"),
        ("lnk", "chimera-swope drivers"),
        ("srv", "Swope software in service"),
        ("new", "new work"),
        ("pc", "people"),
        ("dev", "hardware and services"),
    ],
)
f.save("proposed.svg")


# 8. interlock layers ----------------------------------------------------------------------
f = Fig(
    600,
    "Six interlock layers",
    "Each layer assumes the one above it can fail. The watchdog skips layers 3 to 5 and goes "
    "to the TCS.",
)
layers = [
    ("pc", ["6. People", "E-stop buttons, key switch, operator lock by phone"]),
    (
        "dm",
        [
            "5. RobObs",
            "night only, airmass at the start and end of a block, block ends before dawn",
        ],
    ),
    ("dm", ["4. Supervisor", "flags and lock keys, weather, time of day, stale data"]),
    (
        "new",
        [
            "3. chimera-swope drivers",
            "altitude limit, timeouts, read-back after every command",
        ],
    ),
    (
        "srv",
        [
            "2. TCS",
            "altitude 15 degrees, hour angle -6 h to +7 h, platform down, drives initialized",
        ],
    ),
    (
        "srv",
        [
            "1. Hardware",
            "limit switches, E-stop chain, 24 V key, PLC Local mode, shutter timeout",
        ],
    ),
]
y = 82
for i, (c, r) in enumerate(layers):
    f.box(c, 60, y, 700, 54, r)
    if i:
        f.path([(410, y - 26), (410, y)])
    y += 80
f.box(
    "new",
    830,
    292,
    260,
    70,
    ["Watchdog", "stops and closes when layer 4", "goes silent or the weather is bad"],
)
f.path([(960, 362), (960, 429), (760, 429)], "arrd")
f.legend(
    572,
    [
        ("pc", "people"),
        ("dm", "exists in chimera, needs Swope rules"),
        ("new", "new work"),
        ("srv", "exists, not changed by this plan"),
    ],
)
f.save("interlocks.svg")


# 9. may the dome open? --------------------------------------------------------------------
f = Fig(
    790,
    "May the dome open?",
    "Every check must pass before the shutter moves, and the driver confirms the shutter "
    "really opened.",
)
X, BW, CX = 230, 380, 420
f.box("dev", X, 78, BW, 44, ["Open requested by a rule or a person"])
f.room(110, 145, 530, 165, "in chimera-supervisor today")
f.box("dm", X, 180, BW, 44, ["Site flag ready or operating?"])
f.box("dm", X, 250, BW, 44, ["Dome flag ready or operating?"])
f.room(110, 330, 530, 330, "in the Swope dome driver, to write")
f.box(
    "lnk",
    X,
    365,
    BW,
    62,
    [
        "TCS healthy?",
        "drives initialized, remote mode, platform down,",
        "no limit or E-stop bit",
    ],
)
f.box("lnk", X, 452, BW, 44, ["Sun below the horizon?"])
f.box("lnk", X, 521, BW, 44, ["Send SHUTTER OPEN"])
f.box("lnk", X, 590, BW, 44, ["Open limit read back within 35 s?"])
f.box("srv", X, 700, BW, 50, ["Open", "dome flag operating"])
f.box("bad", 760, 312, 300, 56, ["Refuse", "and report which key holds"])
f.box(
    "bad",
    700,
    581,
    360,
    62,
    ["Send SHUTTER CLOSE", "set the dome flag to error,", "call a person"],
)
for y0, y1, lab in [
    (122, 180, None),
    (224, 250, "yes"),
    (294, 365, "yes"),
    (427, 452, "yes"),
    (496, 521, "yes"),
    (565, 590, None),
    (634, 700, "yes"),
]:
    f.path([(CX, y0), (CX, y1)])
    if lab:
        f.txt(CX + 10, 322 if y0 == 294 else (y0 + y1) / 2 + 5, lab)
for cy in (202, 272, 396, 474):
    f.path([(X + BW, cy), (690, cy)], head=None)
    f.txt(650, cy - 7, "no", ha="center")
f.path([(690, 202), (690, 474)], head=None)
f.path([(690, 340), (760, 340)])
f.path([(X + BW, 612), (700, 612)])
f.txt(655, 605, "no", ha="center")
f.lines(
    730,
    420,
    [
        "The supervisor knows only its flags.",
        "The driver checks the hardware, so",
        "a person opening the dome from the",
        "command line gets the same checks.",
    ],
    "b",
    lh=18,
)
f.save("may-open.svg")


# 10. weather station choice ----------------------------------------------------------------
f = Fig(
    590,
    "How the Supervisor picks a weather reading",
    "The first station with fresh data and a number wins, one quantity at a time.",
)
X, BW, CX = 220, 420, 430
f.box("dev", X, 78, BW, 44, ["A condition needs a quantity, for example wind speed"])
for i, y in enumerate((160, 240, 320)):
    f.box("dm", X, y, BW, 44, [f"Station {i} fresh, with a number?"])
    f.box("srv", 720, y, 220, 44, [f"Use station {i}"])
    f.path([(X + BW, y + 22), (720, y + 22)])
    f.txt(680, y + 15, "yes", ha="center")
    f.path([(CX, y - 38 if i == 0 else y - 36), (CX, y)])
    if i:
        f.txt(CX + 10, y - 13, "no")
f.box("bad", X, 400, BW, 44, ["No fresh value anywhere"])
f.path([(CX, 364), (CX, 400)])
f.txt(CX + 10, 387, "no")
f.box(
    "pc",
    80,
    490,
    400,
    64,
    [
        "A plain threshold passes",
        "wind_speed above: 16 counts as true,",
        "so a close rule fires",
    ],
)
f.box(
    "pc",
    520,
    490,
    420,
    64,
    [
        "A threshold with for: fails",
        "wind_speed below: 13 for: 1h counts as false,",
        "so nothing reopens on old data",
    ],
)
f.path([(330, 444), (330, 467), (280, 467), (280, 490)])
f.path([(530, 444), (530, 467), (730, 467), (730, 490)])
f.lines(
    670,
    410,
    [
        "Fresh: younger than max_weather_age (10 min),",
        "by the reading's own timestamp.",
        "NaN means the station does not measure it.",
    ],
    "s",
    lh=16,
)
f.save("weather.svg")
