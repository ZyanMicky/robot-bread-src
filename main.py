#!/usr/bin/env python3
"""Tiny kitchen robot hoisting a hilariously lopsided sourdough loaf.

Fully procedural, stdlib only. Draws at 2x supersampling with span fills,
box-downscales to 1024x1024, and writes a PNG with a hand-rolled encoder.
Deterministic: every speckle comes from a seeded RNG.
"""
import math
import os
import random
import struct
import zlib

SS = 2                      # supersampling factor
OUT = 1024                  # final image is OUT x OUT
W = OUT * SS                # internal canvas width
H = OUT * SS                # internal canvas height
px = bytearray(W * H * 3)   # RGB framebuffer
rng = random.Random(20261217)


def S(v):
    """Scale a design-space (1024) coordinate to canvas space."""
    return v * SS


def clamp255(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t),
            lerp(c1[2], c2[2], t))


def shade(color, f):
    return (clamp255(color[0] * f), clamp255(color[1] * f),
            clamp255(color[2] * f))


# ---------------------------------------------------------------- spans
def span(y, x0, x1, color):
    """Fill a solid horizontal span on canvas row y."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    px[i:i + n * 3] = bytes((clamp255(color[0]), clamp255(color[1]),
                              clamp255(color[2]))) * n


def span_alpha(y, x0, x1, color, alpha):
    """Alpha-blend a horizontal span over what is already drawn."""
    if y < 0 or y >= H or alpha <= 0:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    if alpha >= 1.0:
        span(y, x0, x1, color)
        return
    inv = 1.0 - alpha
    r, g, b = color[0] * alpha, color[1] * alpha, color[2] * alpha
    i = (y * W + x0) * 3
    end = i + (x1 - x0 + 1) * 3
    while i < end:
        px[i] = int(px[i] * inv + r)
        px[i + 1] = int(px[i + 1] * inv + g)
        px[i + 2] = int(px[i + 2] * inv + b)
        i += 3


# ---------------------------------------------------------------- shapes
def fill_rect(x, y, w, h, top, bottom=None):
    """Rectangle (design coords) with optional vertical gradient."""
    if bottom is None:
        bottom = top
    y0, y1 = int(S(y)), int(S(y + h))
    for cy in range(max(0, y0), min(H, y1)):
        t = (cy - y0) / max(1, y1 - y0)
        span(cy, S(x), S(x + w), mix(top, bottom, t))


def fill_ellipse(cx, cy, rx, ry, top, bottom=None, alpha=1.0):
    """Axis-aligned ellipse, vertical gradient, optional alpha."""
    if bottom is None:
        bottom = top
    ccx, ccy, rrx, rry = S(cx), S(cy), S(rx), S(ry)
    y0, y1 = int(ccy - rry), int(ccy + rry)
    for y in range(max(0, y0), min(H, y1 + 1)):
        dy = (y - ccy) / rry
        if abs(dy) > 1.0:
            continue
        dx = rrx * math.sqrt(1.0 - dy * dy)
        t = (y - y0) / max(1, y1 - y0)
        if alpha >= 1.0:
            span(y, ccx - dx, ccx + dx, mix(top, bottom, t))
        else:
            span_alpha(y, ccx - dx, ccx + dx, mix(top, bottom, t), alpha)


def fill_ellipse_rot(cx, cy, rx, ry, deg, top, bottom=None, alpha=1.0):
    """Rotated ellipse via per-row quadratic span solving."""
    if bottom is None:
        bottom = top
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    ccx, ccy, rrx, rry = S(cx), S(cy), S(rx), S(ry)
    A = (ca / rrx) ** 2 + (sa / rry) ** 2
    yext = math.sqrt((rrx * sa) ** 2 + (rry * ca) ** 2)
    y0, y1 = int(ccy - yext), int(ccy + yext)
    for y in range(max(0, y0), min(H, y1 + 1)):
        v = y - ccy
        B = 2.0 * v * ca * sa * (1.0 / rrx ** 2 - 1.0 / rry ** 2)
        C = v * v * ((sa / rrx) ** 2 + (ca / rry) ** 2) - 1.0
        disc = B * B - 4.0 * A * C
        if disc < 0:
            continue
        root = math.sqrt(disc)
        x_lo = ccx + (-B - root) / (2.0 * A)
        x_hi = ccx + (-B + root) / (2.0 * A)
        t = (y - y0) / max(1, y1 - y0)
        if alpha >= 1.0:
            span(y, x_lo, x_hi, mix(top, bottom, t))
        else:
            span_alpha(y, x_lo, x_hi, mix(top, bottom, t), alpha)


def fill_rrect(x, y, w, h, r, top, bottom=None, alpha=1.0):
    """Rounded rectangle built from a rect plus four corner ellipses."""
    if bottom is None:
        bottom = top
    fill_rect(x + r, y, w - 2 * r, h, top, bottom)
    fill_rect(x, y + r, r, h - 2 * r, mix(top, bottom, 0.15),
              mix(top, bottom, 0.85))
    fill_rect(x + w - r, y + r, r, h - 2 * r, mix(top, bottom, 0.15),
              mix(top, bottom, 0.85))
    for ccx, ccy, t in ((x + r, y + r, 0.0), (x + w - r, y + r, 0.0),
                        (x + r, y + h - r, 1.0), (x + w - r, y + h - r, 1.0)):
        fill_ellipse(ccx, ccy, r, r, mix(top, bottom, t),
                      mix(top, bottom, min(1.0, t + 0.2)), alpha)


def fill_poly(points, top, bottom=None, alpha=1.0):
    """Scanline polygon fill (design coords), vertical gradient."""
    if bottom is None:
        bottom = top
    pts = [(S(x), S(y)) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(max(0, y0), min(H, y1 + 1)):
        nodes = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                nodes.append(x1 + (y - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        t = (y - y0) / max(1, y1 - y0)
        col = mix(top, bottom, t)
        for i in range(0, len(nodes) - 1, 2):
            if alpha >= 1.0:
                span(y, nodes[i], nodes[i + 1], col)
            else:
                span_alpha(y, nodes[i], nodes[i + 1], col, alpha)


def thick_line(x1, y1, x2, y2, width, color, alpha=1.0):
    """Round-capped thick segment stamped from small ellipses."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / max(1.0, width * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        fill_ellipse(lerp(x1, x2, t), lerp(y1, y2, t),
                     width / 2, width / 2, color, color, alpha)


def polyline(points, width, color, alpha=1.0):
    for i in range(len(points) - 1):
        thick_line(points[i][0], points[i][1],
                   points[i + 1][0], points[i + 1][1], width, color, alpha)


def bezier(p0, p1, p2, p3, width, color, alpha=1.0, taper=0.0):
    """Cubic bezier stroke, optionally tapering toward the end."""
    steps = 90
    prev = p0
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] +
             3 * mt * t * t * p2[0] + t ** 3 * p3[0])
        y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] +
             3 * mt * t * t * p2[1] + t ** 3 * p3[1])
        w = width * (1.0 - taper * t)
        thick_line(prev[0], prev[1], x, y, w, color, alpha)
        prev = (x, y)


def arc(cx, cy, rx, ry, start_deg, end_deg, width, color, alpha=1.0):
    steps = 70
    prev = None
    for i in range(steps + 1):
        a = math.radians(lerp(start_deg, end_deg, i / steps))
        pt = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev is not None:
            thick_line(prev[0], prev[1], pt[0], pt[1], width, color, alpha)
        prev = pt


def speckles(cx, cy, rx, ry, count, color, alpha, rmin=1.2, rmax=3.4):
    """Deterministic dusting of tiny dots inside an ellipse region."""
    for _ in range(count):
        a = rng.uniform(0, math.tau)
        rr = math.sqrt(rng.uniform(0, 1))
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        r = rng.uniform(rmin, rmax)
        fill_ellipse(x, y, r, r * 0.75, color, color, alpha)


# ---------------------------------------------------------------- palette
CREAM_WALL_TOP = (250, 226, 183)
CREAM_WALL_BOT = (222, 178, 128)
SAGE = (150, 158, 118)
WOOD_TOP = (186, 120, 64)
WOOD_BOT = (120, 66, 32)
WOOD_DARK = (92, 48, 24)
OUTLINE = (94, 52, 30)
CRUST_TOP = (232, 158, 82)
CRUST_MID = (196, 112, 48)
CRUST_BOT = (138, 70, 30)
CRUST_DARK = (104, 50, 22)
CRUMB = (246, 214, 158)
BODY_TOP = (252, 244, 228)
BODY_BOT = (214, 192, 164)
VISOR_TOP = (92, 84, 92)
VISOR_BOT = (44, 40, 50)
IRIS = (196, 104, 32)
BLUSH = (244, 138, 128)
FLOUR = (255, 250, 238)
STEAM = (255, 252, 246)
GOLD_LIGHT = (255, 224, 150)


def draw_background():
    # warm bakery wall, golden on the left where the window sits
    fill_rect(0, 0, 1024, 760, CREAM_WALL_TOP, CREAM_WALL_BOT)
    fill_rect(640, 0, 384, 760, (214, 196, 150), (168, 152, 108))
    # soft sage band low on the right wall, like painted wainscot
    fill_rect(660, 430, 364, 330, (168, 170, 128), (138, 142, 104))
    fill_rect(660, 424, 364, 10, (120, 96, 64), (120, 96, 64))

    # window with golden panes, upper left
    fill_rrect(56, 36, 252, 430, 14, (255, 240, 196), (255, 206, 128))
    fill_rrect(56, 36, 252, 430, 14, (255, 244, 205), (255, 216, 142))
    for i in range(3):  # mullions
        fill_rect(56 + 84 * (i + 1) - 5, 36, 10, 430,
                  (168, 118, 72), (140, 94, 54))
    for i in range(3):
        fill_rect(56, 36 + 108 * (i + 1) - 5, 252, 10,
                  (168, 118, 72), (140, 94, 54))
    fill_rect(44, 458, 276, 18, (176, 124, 76), (138, 92, 52))  # sill
    # leafy plant silhouette on the sill, kept soft and simple
    fill_poly([(120, 458), (132, 408), (196, 408), (208, 458)],
              (176, 116, 78), (138, 84, 52))
    for cx, cy, r in ((128, 386, 34), (168, 356, 42), (208, 388, 32),
                      (148, 330, 30), (192, 322, 26)):
        fill_ellipse(cx, cy, r, r * 0.82, (116, 148, 84), (84, 116, 62),
                     alpha=0.9)
    # sunbeam washing diagonally across the scene
    fill_poly([(90, 60), (300, 60), (760, 760), (330, 760)],
              GOLD_LIGHT, GOLD_LIGHT, alpha=0.13)
    fill_poly([(150, 60), (250, 60), (640, 760), (430, 760)],
              GOLD_LIGHT, GOLD_LIGHT, alpha=0.10)

    # shelf with jars, upper right, deliberately muted
    fill_rect(700, 196, 324, 16, (150, 100, 58), (116, 74, 40))
    fill_rect(700, 392, 324, 16, (150, 100, 58), (116, 74, 40))
    jar_cols = [((226, 204, 168), (196, 168, 126)),
                ((204, 188, 158), (170, 150, 116)),
                ((232, 214, 182), (202, 180, 140)),
                ((196, 176, 148), (162, 142, 112))]
    for i, (jt, jb) in enumerate(jar_cols):
        jx = 716 + i * 78
        jh = 92 + (i % 2) * 26
        fill_rrect(jx, 196 - jh, 56, jh, 10, jt, jb)
        fill_rrect(jx + 6, 196 - jh - 14, 44, 16, 6,
                   (150, 104, 62), (118, 78, 44))
        fill_ellipse(jx + 16, 196 - jh + 26, 8, jh * 0.3,
                     FLOUR, FLOUR, alpha=0.35)
    for i, (jt, jb) in enumerate(jar_cols[:3]):
        jx = 726 + i * 88
        fill_rrect(jx, 392 - 74, 62, 74, 10, jt, jb)
        fill_rrect(jx + 8, 392 - 88, 46, 15, 6,
                   (150, 104, 62), (118, 78, 44))
    # hanging towel on the sage wall
    fill_poly([(918, 452), (976, 452), (986, 600), (946, 632),
               (906, 598)], (238, 224, 196), (206, 188, 156))
    polyline([(924, 470), (930, 596)], 5, (168, 120, 92), alpha=0.6)
    polyline([(966, 470), (972, 592)], 5, (168, 120, 92), alpha=0.6)
    fill_ellipse(947, 452, 7, 7, WOOD_DARK, WOOD_DARK)


def draw_counter():
    # wooden worktop the robot stands on
    fill_rect(0, 738, 1024, 286, WOOD_TOP, WOOD_BOT)
    fill_rect(0, 738, 1024, 12, (222, 156, 92), (222, 156, 92))
    # plank seams converging slightly for a hint of perspective
    for i, y in enumerate((806, 874, 948)):
        fill_rect(0, y, 1024, 5, WOOD_DARK, WOOD_DARK)
        fill_rect(0, y + 5, 1024, 3, (214, 144, 82), (214, 144, 82))
    for x in (140, 420, 700, 940):
        polyline([(x, 750), (x - 46, 1024)], 4, WOOD_DARK, alpha=0.45)
    # wood grain streaks
    for _ in range(46):
        gx = rng.uniform(10, 980)
        gy = rng.uniform(756, 1006)
        gl = rng.uniform(40, 150)
        polyline([(gx, gy), (gx + gl, gy + rng.uniform(-4, 4))],
                 rng.uniform(2, 4), (150, 88, 44), alpha=0.35)
    # warm pool of window light on the counter, feathered in rings
    for rx, ry, a in ((460, 162, 0.05), (400, 140, 0.06), (330, 116, 0.07),
                      (252, 90, 0.08)):
        fill_ellipse(420, 876, rx, ry, GOLD_LIGHT, GOLD_LIGHT, alpha=a)


def flour_pawprint(cx, cy, scale, alpha=0.85):
    """Little flour paw print: one pad plus four toe beans."""
    fill_ellipse(cx, cy, 17 * scale, 13 * scale, FLOUR, FLOUR, alpha)
    for dx, dy in ((-20, -15), (-7, -21), (7, -21), (20, -15)):
        fill_ellipse(cx + dx * scale, cy + dy * scale,
                     6.5 * scale, 8.5 * scale, FLOUR, FLOUR, alpha)


def draw_counter_props():
    # tipped flour sack, lower left, spilling a soft pile
    fill_poly([(-30, 820), (6, 664), (96, 624), (196, 656), (228, 748),
               (196, 824)], (232, 202, 162), (186, 150, 108))
    fill_ellipse_rot(96, 656, 104, 44, -6, (236, 208, 168),
                     (222, 190, 146))
    fill_poly([(6, 664), (96, 624), (150, 640), (70, 690), (22, 700)],
              (244, 220, 182), (214, 178, 132))
    polyline([(30, 700), (26, 806)], 6, (176, 140, 100), alpha=0.7)
    polyline([(86, 676), (96, 812)], 6, (176, 140, 100), alpha=0.55)
    # dark sack mouth with flour mounded inside it
    fill_ellipse_rot(196, 716, 52, 66, 18, (146, 106, 68), (116, 82, 50))
    fill_ellipse_rot(200, 724, 38, 50, 18, FLOUR, (232, 218, 192))
    fill_ellipse(214, 756, 52, 30, (255, 252, 242), FLOUR)
    # spilled pile: overlapping flat lobes, not one perfect oval
    for cx, cy, rx, ry in ((262, 800, 104, 32), (226, 784, 72, 28),
                           (306, 790, 64, 24), (262, 772, 48, 20)):
        fill_ellipse(cx, cy, rx, ry, FLOUR, (234, 220, 194))
    speckles(270, 800, 150, 44, 90, FLOUR, 0.8, 1.4, 4.2)
    # copper mixing bowl, right side, behind the robot
    fill_poly([(742, 664), (986, 664), (946, 758), (782, 758)],
              (206, 138, 84), (140, 84, 44))
    fill_ellipse(864, 664, 122, 26, (232, 170, 108), (196, 128, 72))
    fill_ellipse(864, 662, 104, 19, (150, 92, 50), (120, 70, 38))
    fill_ellipse(812, 700, 20, 34, FLOUR, FLOUR, alpha=0.16)
    arc(864, 700, 112, 62, 15, 165, 7, (120, 70, 38), alpha=0.55)
    # scattered flour dust and pawprints across the worktop
    speckles(512, 920, 500, 110, 240, FLOUR, 0.5, 1.2, 3.6)
    speckles(180, 860, 170, 70, 110, FLOUR, 0.75, 1.4, 4.0)
    flour_pawprint(150, 930, 1.0)
    flour_pawprint(258, 968, 0.85, 0.7)
    flour_pawprint(806, 946, 0.95, 0.8)
    flour_pawprint(902, 900, 0.75, 0.6)
    # wooden spoon resting bottom right
    thick_line(846, 986, 1006, 946, 17, (168, 106, 58))
    fill_ellipse_rot(828, 990, 46, 24, 14, (188, 124, 70), (142, 88, 46))
    fill_ellipse_rot(828, 988, 32, 15, 14, (150, 92, 50), (122, 72, 38))
    speckles(828, 986, 30, 13, 22, FLOUR, 0.85, 1.2, 3.0)


def handprint(cx, cy, scale, flip=1):
    """Flour handprint pressed onto the robot's belly."""
    fill_ellipse(cx, cy, 26 * scale, 30 * scale, FLOUR, FLOUR, alpha=0.92)
    fingers = [(-30, -34, 9, 20), (-11, -46, 9, 24), (9, -47, 9, 25),
               (28, -38, 9, 21), (38, -8, 8, 17)]
    for dx, dy, frx, fry in fingers:
        fill_ellipse_rot(cx + flip * dx * scale, cy + dy * scale,
                         frx * scale, fry * scale, flip * dx * 0.55,
                         FLOUR, FLOUR, alpha=0.92)
    # palm creases knocked back out of the flour
    arc(cx, cy + 4 * scale, 15 * scale, 17 * scale, 200, 330, 3.4 * scale,
        BODY_BOT, alpha=0.5)


def draw_robot_body():
    # soft contact shadow grounding the little fellow
    fill_ellipse(512, 862, 262, 44, (70, 38, 20), (70, 38, 20), alpha=0.38)
    fill_ellipse(512, 856, 196, 32, (62, 32, 16), (62, 32, 16), alpha=0.35)

    # tiptoe feet, heels lifted with the effort of the lift
    for fx, tilt in ((424, -8), (604, 8)):
        fill_ellipse_rot(fx, 852, 74, 40, tilt, OUTLINE, OUTLINE)
        fill_ellipse_rot(fx, 846, 68, 35, tilt, BODY_TOP, BODY_BOT)
        fill_ellipse_rot(fx - 14, 830, 34, 13, tilt, FLOUR, FLOUR, alpha=0.8)
    # stubby legs disappearing under the round body
    thick_line(448, 792, 436, 838, 44, shade(BODY_BOT, 0.96))
    thick_line(580, 792, 592, 838, 44, shade(BODY_BOT, 0.96))

    # arms raised overhead, drawn before the loaf so it rests on them
    arm_col = (238, 222, 196)
    arm_dark = (196, 172, 140)
    for pts in ([(338, 648), (272, 548), (318, 440)],
                [(688, 648), (758, 552), (740, 458)]):
        polyline(pts, 56, OUTLINE)
        polyline(pts, 46, arm_dark)
        polyline([(x - 5, y - 4) for x, y in pts], 34, arm_col)
        # elbow joint ring
        fill_ellipse(pts[1][0], pts[1][1], 27, 27, arm_dark, arm_dark)
        fill_ellipse(pts[1][0], pts[1][1], 19, 19, arm_col, arm_dark)
        fill_ellipse(pts[1][0], pts[1][1], 7, 7, (120, 104, 88),
                     (120, 104, 88))

    # round cream body with a gentle dark outline for thumbnail clarity
    fill_ellipse(512, 654, 214, 202, OUTLINE, OUTLINE)
    fill_ellipse(512, 648, 206, 194, BODY_TOP, BODY_BOT)
    # belly light and side shading
    fill_ellipse(478, 700, 150, 128, FLOUR, FLOUR, alpha=0.35)
    fill_ellipse(668, 668, 74, 158, (188, 160, 126), (188, 160, 126),
                 alpha=0.38)
    fill_ellipse(360, 620, 52, 128, FLOUR, FLOUR, alpha=0.4)
    # little side ear-dial, left
    fill_ellipse(316, 646, 30, 38, (150, 134, 116), (110, 96, 80))
    fill_ellipse(312, 646, 19, 27, (196, 182, 160), (150, 134, 116))
    fill_ellipse(310, 646, 8, 12, (96, 84, 74), (96, 84, 74))
    # status light and vent slits low on the body
    fill_ellipse(384, 764, 9, 9, (120, 226, 232), (70, 180, 196))
    fill_ellipse(381, 761, 3.5, 3.5, FLOUR, FLOUR)
    for i in range(3):
        thick_line(404, 758 + i * 13, 436, 758 + i * 13, 5,
                   (150, 130, 106), alpha=0.8)

    # soft shadow the loaf casts across the top of the body
    fill_ellipse(540, 486, 190, 42, (120, 88, 58), (120, 88, 58),
                 alpha=0.22)
    # flour handprints proudly worn on the belly
    handprint(452, 756, 0.92, flip=1)
    handprint(606, 742, 0.78, flip=-1)
    speckles(512, 700, 190, 170, 150, FLOUR, 0.55, 1.2, 3.2)


def draw_face():
    # dark visor face-plate
    fill_ellipse(512, 600, 160, 112, OUTLINE, OUTLINE)
    fill_ellipse(512, 596, 152, 104, VISOR_TOP, VISOR_BOT)
    fill_ellipse(452, 540, 104, 44, FLOUR, FLOUR, alpha=0.16)
    speckles(512, 596, 140, 92, 46, FLOUR, 0.4, 1.0, 2.4)

    # huge amber eyes gazing up at the loaf in triumph
    for ex in (446, 578):
        fill_ellipse(ex, 592, 47, 56, FLOUR, (238, 226, 204))
        fill_ellipse(ex + 3, 578, 31, 36, (232, 140, 52), (150, 72, 20))
        fill_ellipse(ex + 3, 576, 24, 29, IRIS, (128, 58, 16))
        fill_ellipse(ex + 3, 572, 13, 16, (38, 22, 16), (38, 22, 16))
        fill_ellipse(ex - 6, 560, 9, 11, FLOUR, FLOUR)
        fill_ellipse(ex + 13, 588, 5, 6, FLOUR, FLOUR, alpha=0.9)
        # upper lid line for expression
        arc(ex, 592, 47, 56, 196, 344, 7, (30, 24, 28))
    # raised proud brows
    arc(446, 522, 40, 26, 205, 335, 10, FLOUR)
    arc(578, 522, 40, 26, 205, 335, 10, FLOUR)

    # open delighted grin with a peek of tongue
    fill_poly([(468, 648), (558, 648), (542, 686), (512, 698),
               (484, 686)], (70, 34, 30), (70, 34, 30))
    fill_ellipse(513, 666, 45, 28, (70, 34, 30), (70, 34, 30))
    fill_ellipse(513, 684, 25, 13, (240, 128, 128), (216, 96, 104))
    fill_rrect(488, 647, 50, 9, 4, FLOUR, FLOUR)
    arc(513, 658, 47, 30, 18, 162, 6, (30, 24, 28))

    # blush cheeks spilling past the visor edge
    fill_ellipse(356, 662, 34, 20, BLUSH, BLUSH, alpha=0.75)
    fill_ellipse(668, 662, 34, 20, BLUSH, BLUSH, alpha=0.75)
    fill_ellipse(356, 658, 20, 11, (252, 172, 158), (252, 172, 158),
                 alpha=0.8)
    fill_ellipse(668, 658, 20, 11, (252, 172, 158), (252, 172, 158),
                 alpha=0.8)


def draw_chef_hat():
    # chef hat knocked askew, squished under the loaf on the left
    puffs = [(224, 452, 60, 52), (282, 424, 66, 58), (338, 448, 54, 48),
             (252, 488, 58, 46), (314, 482, 56, 44)]
    for cx, cy, rx, ry in puffs:
        fill_ellipse_rot(cx, cy, rx + 5, ry + 5, -16, OUTLINE, OUTLINE)
    for cx, cy, rx, ry in puffs:
        fill_ellipse_rot(cx, cy, rx, ry, -16, (255, 251, 240),
                          (216, 198, 172))
    # hat band, tilted with the whole hat
    fill_poly([(248, 490), (368, 462), (384, 504), (264, 534)],
              (246, 238, 222), (208, 190, 162))
    polyline([(248, 490), (368, 462)], 6, OUTLINE, alpha=0.8)
    polyline([(264, 534), (384, 504)], 6, OUTLINE, alpha=0.8)
    polyline([(262, 512), (376, 484)], 5, (206, 188, 160), alpha=0.9)
    # soft fold shading in the puff
    arc(284, 442, 46, 36, 150, 320, 7, (206, 188, 160), alpha=0.8)
    arc(240, 470, 36, 28, 140, 310, 6, (206, 188, 160), alpha=0.7)
    speckles(288, 460, 88, 54, 60, FLOUR, 0.9, 1.4, 3.6)


def loaf_tail_points():
    """Centreline of the drooping flat side, sagging to the right."""
    pts = []
    for i in range(15):
        t = i / 14
        x = lerp(560, 892, t)
        y = 318 + 150 * (t ** 1.35) + 26 * math.sin(t * math.pi)
        r = lerp(128, 52, t ** 0.8)
        pts.append((x, y, r))
    return pts


def draw_loaf():
    tail = loaf_tail_points()
    # outline pass first: slightly larger dark silhouettes
    for x, y, r in tail:
        fill_ellipse_rot(x, y, r * 1.28 + 6, r + 6, 24, OUTLINE, OUTLINE)
    fill_ellipse_rot(414, 252, 316, 198, -9, OUTLINE, OUTLINE)
    # drooping tail, flat and floppy compared with the giant dome
    for x, y, r in tail:
        fill_ellipse_rot(x, y, r * 1.28, r, 24, CRUST_TOP, CRUST_BOT)
    # the hilariously oversized dome bulge
    fill_ellipse_rot(414, 248, 308, 190, -9, (240, 172, 94), CRUST_BOT)
    fill_ellipse_rot(392, 206, 252, 138, -9, (246, 186, 106), CRUST_MID)
    # golden top light and deep underside shadow
    fill_ellipse_rot(348, 158, 196, 82, -12, (252, 206, 132),
                     (252, 206, 132), alpha=0.55)
    fill_ellipse_rot(470, 386, 268, 74, -6, CRUST_DARK, CRUST_DARK,
                     alpha=0.42)
    fill_ellipse_rot(760, 492, 168, 40, 16, CRUST_DARK, CRUST_DARK,
                     alpha=0.4)
    # pale torn crumb where the dome rips open into the droop:
    # irregular cluster of overlapping lobes, never one perfect disc
    for cx, cy, rx, ry, rot in ((600, 238, 62, 74, 14), (648, 292, 74, 88, 20),
                                (626, 362, 66, 72, 24), (676, 356, 48, 58, 28),
                                (584, 322, 46, 66, 10)):
        fill_ellipse_rot(cx, cy, rx, ry, rot, (238, 200, 138),
                         (214, 164, 100))
    for cx, cy, rx, ry, rot in ((612, 262, 44, 54, 14), (650, 318, 50, 62, 20),
                                (630, 372, 42, 46, 24)):
        fill_ellipse_rot(cx, cy, rx, ry, rot, (250, 226, 176),
                         (234, 196, 134))
    # soft crust shading feathering into the crumb from the dome side
    for cx, cy, r in ((572, 232, 34), (564, 292, 38), (578, 354, 34),
                      (600, 404, 26)):
        fill_ellipse(cx, cy, r, r * 1.3, CRUST_MID, CRUST_BOT, alpha=0.45)
    speckles(632, 322, 66, 96, 130, (206, 158, 96), 0.65, 1.6, 4.4)
    speckles(632, 322, 60, 88, 70, (252, 236, 196), 0.8, 1.4, 3.4)

    # scoring slash sweeping across the dome, crumb bursting through
    bezier((238, 300), (330, 196), (470, 128), (612, 168),
           46, CRUST_DARK, alpha=0.9, taper=0.35)
    bezier((244, 292), (334, 192), (470, 128), (604, 166),
           34, (250, 222, 168), taper=0.35)
    bezier((256, 284), (342, 192), (468, 136), (592, 168),
           17, (255, 240, 202), taper=0.4)
    # crisp dark ear along the top lip of the slash
    bezier((262, 262), (356, 168), (478, 112), (600, 152),
           13, CRUST_DARK, taper=0.45)
    bezier((276, 250), (366, 162), (482, 110), (592, 146),
           6, (140, 76, 34), taper=0.45)
    # secondary shallow score marks on the drooping side
    for sx, sy in ((716, 402), (792, 440), (852, 470)):
        bezier((sx - 34, sy + 12), (sx - 8, sy - 14), (sx + 22, sy - 16),
               (sx + 40, sy + 2), 11, (250, 222, 168), alpha=0.9)
        bezier((sx - 34, sy + 16), (sx - 6, sy - 8), (sx + 24, sy - 10),
               (sx + 40, sy + 6), 5, CRUST_DARK, alpha=0.7)

    # crust texture: toasted speckles and flour dusting on top
    speckles(414, 248, 290, 172, 520, (150, 82, 36), 0.5, 1.4, 4.6)
    speckles(414, 230, 280, 160, 340, (252, 214, 150), 0.5, 1.4, 4.2)
    speckles(760, 440, 180, 70, 220, (150, 82, 36), 0.45, 1.4, 4.0)
    fill_ellipse_rot(392, 150, 190, 66, -10, FLOUR, FLOUR, alpha=0.5)
    fill_ellipse_rot(300, 196, 110, 52, -14, FLOUR, FLOUR, alpha=0.42)
    speckles(396, 158, 210, 72, 260, FLOUR, 0.85, 1.4, 4.4)
    speckles(716, 392, 150, 52, 110, FLOUR, 0.5, 1.2, 3.4)

    # little hands gripping the underside, fingers over the crust
    for hx, hy, flip in ((326, 436, 1), (738, 470, -1)):
        fill_ellipse(hx, hy, 34, 30, OUTLINE, OUTLINE)
        fill_ellipse(hx, hy - 3, 29, 25, BODY_TOP, BODY_BOT)
        for i in range(3):
            fx = hx + flip * (-17 + i * 17)
            thick_line(fx, hy - 6, fx + flip * 2, hy - 26, 17, OUTLINE)
            thick_line(fx, hy - 6, fx + flip * 2, hy - 26, 12,
                       (246, 232, 208))
        speckles(hx, hy - 12, 30, 26, 26, FLOUR, 0.9, 1.2, 3.0)


def draw_steam_and_air():
    # curling steam wisps rising off the hot crust
    # alpha stays tiny: overlapping stamps accumulate toward opaque
    wisps = [((520, 92), (470, 40), (560, 6), (516, -40), 34, 0.045),
             ((668, 150), (620, 84), (716, 48), (676, -16), 30, 0.04),
             ((392, 66), (352, 14), (430, -14), (398, -58), 28, 0.038),
             ((806, 330), (772, 272), (838, 240), (812, 182), 24, 0.032)]
    for p0, p1, p2, p3, w, a in wisps:
        bezier(p0, p1, p2, p3, w, STEAM, alpha=a, taper=0.55)
        bezier(p0, p1, p2, p3, w * 0.55, STEAM, alpha=a * 0.9, taper=0.55)
    # flour motes drifting in the golden light
    for _ in range(130):
        mx = rng.uniform(60, 980)
        my = rng.uniform(60, 820)
        r = rng.uniform(1.0, 3.0)
        fill_ellipse(mx, my, r, r, FLOUR, FLOUR,
                     alpha=rng.uniform(0.25, 0.8))
    # a few proud sparkles around the loaf
    for sx, sy, sr in ((150, 150, 16), (904, 210, 13), (862, 118, 10),
                       (196, 392, 11)):
        polyline([(sx - sr, sy), (sx + sr, sy)], 5, (255, 240, 196),
                 alpha=0.9)
        polyline([(sx, sy - sr), (sx, sy + sr)], 5, (255, 240, 196),
                 alpha=0.9)
        fill_ellipse(sx, sy, 4, 4, FLOUR, FLOUR)


def draw_vignette():
    # gentle warm vignette to keep eyes on the hero
    for i in range(26):
        inset = i * 7
        a = 0.028 * (1.0 - i / 26)
        band = (84, 46, 24)
        for (x, y, w, h) in ((inset, inset, 1024 - 2 * inset, 7),
                             (inset, 1017 - inset, 1024 - 2 * inset, 7),
                             (inset, inset, 7, 1024 - 2 * inset),
                             (1017 - inset, inset, 7, 1024 - 2 * inset)):
            y0, y1 = int(S(y)), int(S(y + h))
            for cy in range(max(0, y0), min(H, y1)):
                span_alpha(cy, S(x), S(x + w), band, a)


# ---------------------------------------------------------------- output
def downscale():
    """Box-average the 2x canvas down to OUT x OUT RGB rows."""
    rows = []
    stride = W * 3
    for oy in range(OUT):
        row = bytearray(OUT * 3)
        base0 = (oy * SS) * stride
        base1 = base0 + stride
        for ox in range(OUT):
            i = ox * SS * 3
            j = ox * 3
            row[j] = (px[base0 + i] + px[base0 + i + 3] +
                      px[base1 + i] + px[base1 + i + 3] + 2) >> 2
            row[j + 1] = (px[base0 + i + 1] + px[base0 + i + 4] +
                          px[base1 + i + 1] + px[base1 + i + 4] + 2) >> 2
            row[j + 2] = (px[base0 + i + 2] + px[base0 + i + 5] +
                          px[base1 + i + 2] + px[base1 + i + 5] + 2) >> 2
        rows.append(bytes(row))
    return rows


def png_chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data +
            struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))


def write_png(path, rows):
    raw = bytearray()
    prev = bytes(OUT * 3)
    for row in rows:
        # Up filter: smooth gradients compress far better this way
        filtered = bytes((a - b) & 0xFF for a, b in zip(row, prev))
        raw.append(2)
        raw.extend(filtered)
        prev = row
    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) +
           png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           png_chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw_background()
    draw_counter()
    draw_counter_props()
    draw_robot_body()
    draw_face()
    draw_chef_hat()
    draw_loaf()
    draw_steam_and_air()
    draw_vignette()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downscale())
    print(f"wrote {path} ({size} bytes, {OUT}x{OUT})")


if __name__ == "__main__":
    main()
