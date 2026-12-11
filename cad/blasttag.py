"""
BlastTag — параметрична 3D-модель датчика вибухової хвилі для шолома.
CadQuery 2.x.  Усі розміри в мм.  Запуск:  python blasttag.py  [вихідна_папка]

Система координат: X — довжина корпусу, Y — ширина, Z — висота.
z = 0 — нижня (тильна) площина корпусу, що прилягає до шолома.
Деталі експортуються в ЗІБРАНОМУ положенні; рознесений вигляд робиться зсувами (EXPLODE).
"""
import sys, os, json
import cadquery as cq

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "out")
os.makedirs(os.path.join(OUT, "stl"), exist_ok=True)
os.makedirs(os.path.join(OUT, "step"), exist_ok=True)

# ---------------------------------------------------------------- параметри
L, W = 52.0, 38.0          # габарит корпусу в плані
R_CORNER = 7.0             # радіус кутів у плані
WALL = 1.6                 # товщина стінки
FLOOR = 1.6                # товщина дна основи
BASE_H = 10.0              # висота основи (до площини роз'єму)
LID_H = 7.0                # висота кришки
LID_TOP = 2.0              # товщина верхньої стінки кришки
GASKET_T = 0.8             # TPU-ущільнювач (у стиснутому стані)
PCB_T = 1.6
PCB_Z = 7.6                # низ плати-носія
PCB_TOP = PCB_Z + PCB_T    # 9.2
BOSS_D = 5.6               # діаметр стійок під гвинти
BOSS_XY = [(sx * 20.6, sy * 12.6) for sx in (-1, 1) for sy in (-1, 1)]
INSERT_D, INSERT_H = 3.2, 4.0   # латунні термовставки M2
SCREW_CLR = 2.3
TOP_Z = BASE_H + LID_H     # 17.0 — верх корпусу
LID_IN_TOP = TOP_Z - LID_TOP

PORT_XY = (10.0, 4.0)      # приймальний порт тиску (над MPXH6400A)
PIEZO_XY = (-12.5, 9.0)    # мембранне вікно п'єзо-тригера
LED_XY = (20.0, -11.0)
BTN_XY = (19.5, 10.5)
XIAO_X0, XIAO_Y0 = -23.6, -15.2   # лівий-нижній кут модуля XIAO (USB-C до -X)

# ласточкин хвіст (dovetail) на тильній стороні — для швидкозмінних адаптерів
DT_TOP_W, DT_BOT_W, DT_H, DT_LEN = 12.0, 16.0, 3.0, 30.0
CLR = 0.25                 # зазор для друку

parts = {}      # name -> (shape, color, material)

def rr_box(l, w, h, r):
    return cq.Workplane("XY").box(l, w, h, centered=(True, True, False)).edges("|Z").fillet(r)

def add(name, shape, color, mat="plastic"):
    parts[name] = (shape, color, mat)

# ---------------------------------------------------------------- ОСНОВА (друк: PETG/ASA)
base = rr_box(L, W, BASE_H, R_CORNER).faces("<Z").edges().fillet(1.6)
cavity = rr_box(L - 2 * WALL, W - 2 * WALL, BASE_H, R_CORNER - WALL).translate((0, 0, FLOOR))
base = base.cut(cavity)
# опорний буртик під плату (по периметру)
ledge = (rr_box(L - 2 * WALL, W - 2 * WALL, PCB_Z - FLOOR, R_CORNER - WALL)
         .cut(rr_box(L - 2 * WALL - 2.4, W - 2 * WALL - 2.4, PCB_Z, R_CORNER - WALL - 1.2))
         .translate((0, 0, FLOOR)))
base = base.union(ledge)
# стійки з отворами під термовставки
for (x, y) in BOSS_XY:
    boss = cq.Workplane("XY").circle(BOSS_D / 2).extrude(BASE_H - FLOOR).translate((x, y, FLOOR))
    base = base.union(boss)
    base = base.cut(cq.Workplane("XY").circle(INSERT_D / 2 - 0.15).extrude(INSERT_H + 0.5)
                    .translate((x, y, BASE_H - INSERT_H - 0.5)))
# ребра-упори для акумулятора
for x in (-24.0 + 0.6, 12.0):
    base = base.union(cq.Workplane("XY").box(1.2, 18, 3.0, centered=(True, True, False)).translate((x, 0, FLOOR)))
# гніздо вібромотора Ø8
base = base.union(cq.Workplane("XY").circle(5.2).circle(4.1).extrude(2.0).translate((18.5, -9.5, FLOOR)))
# ласточкин хвіст на тильній стороні (по осі Y)
dt = (cq.Workplane("XZ").polyline([(-DT_TOP_W / 2, 0), (DT_TOP_W / 2, 0), (DT_BOT_W / 2, -DT_H),
                                    (-DT_BOT_W / 2, -DT_H)]).close().extrude(DT_LEN / 2, both=True))
base = base.union(dt)
# пази під ремінь/стяжку (запасне кріплення без адаптера) у ласточкиному хвості
base = base.cut(cq.Workplane("XY").box(DT_BOT_W + 2, 3.0, 1.6, centered=(True, True, False)).translate((0, 9, -DT_H)))
base = base.cut(cq.Workplane("XY").box(DT_BOT_W + 2, 3.0, 1.6, centered=(True, True, False)).translate((0, -9, -DT_H)))
add("base", base, (0.18, 0.22, 0.16), "matte")   # олива

# ---------------------------------------------------------------- КРИШКА
lid = rr_box(L, W, LID_H, R_CORNER).faces(">Z").edges().fillet(2.2).translate((0, 0, BASE_H))
lid = lid.cut(rr_box(L - 2 * WALL, W - 2 * WALL, LID_H - LID_TOP, R_CORNER - WALL).translate((0, 0, BASE_H)))
# внутрішні стійки
for (x, y) in BOSS_XY:
    lid = lid.union(cq.Workplane("XY").circle(BOSS_D / 2).extrude(LID_H - LID_TOP).translate((x, y, BASE_H)))
    lid = lid.cut(cq.Workplane("XY").circle(SCREW_CLR / 2).extrude(LID_H + 1).translate((x, y, BASE_H - 0.5)))
    lid = lid.cut(cq.Workplane("XY").circle(2.2).extrude(1.6).translate((x, y, TOP_Z - 1.5)))  # потай під голівку
# бобишка порту тиску з захисною решіткою
px, py = PORT_XY
lid = lid.union(cq.Workplane("XY").circle(8.0).extrude(1.6).translate((px, py, TOP_Z - 0.4))
                .faces(">Z").edges().fillet(1.0))
lid = lid.cut(cq.Workplane("XY").circle(1.4).extrude(10).translate((px, py, TOP_Z - 5)))
for i in range(6):
    import math
    a = math.radians(60 * i + 30)
    lid = lid.cut(cq.Workplane("XY").circle(0.9).extrude(10)
                  .translate((px + 3.6 * math.cos(a), py + 3.6 * math.sin(a), TOP_Z - 5)))
# кишеня під сітку + мембрану всередині (Ø12.4, 0.6)
lid = lid.cut(cq.Workplane("XY").circle(6.2).extrude(0.6).translate((px, py, LID_IN_TOP - 0.6 + 0.01)))
# мембранне вікно п'єзо-тригера: стінка стоншена до 0.6 мм зверху
qx, qy = PIEZO_XY
lid = lid.cut(cq.Workplane("XY").circle(6.0).extrude(1.4).translate((qx, qy, TOP_Z - 1.4)))
lid = lid.union(cq.Workplane("XY").circle(6.0).circle(5.4).extrude(0.3).translate((qx, qy, TOP_Z - 1.4)))  # кільце-маркер
# світловод і кнопка
lid = lid.cut(cq.Workplane("XY").circle(1.6).extrude(10).translate((LED_XY[0], LED_XY[1], TOP_Z - 5)))
lid = lid.cut(cq.Workplane("XY").circle(3.35).extrude(10).translate((BTN_XY[0], BTN_XY[1], TOP_Z - 5)))
lid = lid.union(cq.Workplane("XY").circle(4.6).circle(3.35).extrude(0.5).translate((BTN_XY[0], BTN_XY[1], TOP_Z)))
# виріз під USB-C (у нижньому краї кришки)
usb_y = XIAO_Y0 + 17.5 / 2
lid = lid.cut(cq.Workplane("YZ").rect(9.8, 4.6).extrude(4).edges("|X").fillet(1.2)
              .translate((-L / 2 - 1, usb_y, PCB_TOP + 1.2 + 1.6)))
# напис
lid = lid.union(cq.Workplane("XY").workplane(offset=TOP_Z).center(-9.0, -10.5)
                .text("BLAST·TAG", 4.2, 0.4, font="DejaVu Sans", kind="bold"))
add("lid", lid, (0.18, 0.22, 0.16), "matte")

# ---------------------------------------------------------------- УЩІЛЬНЮВАЧ (TPU)
gasket = (rr_box(L - 0.4, W - 0.4, GASKET_T, R_CORNER - 0.2)
          .cut(rr_box(L - 2 * WALL + 0.2, W - 2 * WALL + 0.2, GASKET_T, R_CORNER - WALL))
          .translate((0, 0, BASE_H - GASKET_T / 2)))
for (x, y) in BOSS_XY:
    gasket = gasket.cut(cq.Workplane("XY").circle(SCREW_CLR / 2).extrude(5).translate((x, y, BASE_H - 2)))
add("gasket", gasket, (0.85, 0.35, 0.08), "rubber")   # помаранчевий TPU

# ---------------------------------------------------------------- ПЛАТА-НОСІЙ
pcb = rr_box(L - 2 * WALL - 0.6, W - 2 * WALL - 0.6, PCB_T, R_CORNER - WALL - 0.3).translate((0, 0, PCB_Z))
for (x, y) in BOSS_XY:
    pcb = pcb.cut(cq.Workplane("XY").circle(BOSS_D / 2 + 0.5).extrude(5).translate((x, y, PCB_Z - 1)))
add("pcb", pcb, (0.05, 0.30, 0.16), "pcb")

def comp(name, l, w, h, x, y, color, mat="plastic", z=PCB_TOP, fillet=0.0):
    b = cq.Workplane("XY").box(l, w, h, centered=(False, False, False))
    if fillet:
        b = b.edges("|Z").fillet(fillet)
    add(name, b.translate((x, y, z)), color, mat)

# XIAO nRF52840 Sense (21 x 17.5) — плата, екран, USB-C
comp("xiao_pcb", 21.0, 17.5, 1.2, XIAO_X0, XIAO_Y0, (0.08, 0.08, 0.10), "pcb")
comp("xiao_shield", 10.5, 10.5, 1.9, XIAO_X0 + 8.0, XIAO_Y0 + 3.5, (0.80, 0.80, 0.82), "metal", z=PCB_TOP + 1.2)
usb = (cq.Workplane("YZ").rect(8.9, 3.2).extrude(7.3).edges("|X").fillet(1.3)
       .translate((XIAO_X0 - 1.0, XIAO_Y0 + 17.5 / 2, PCB_TOP + 1.2 + 1.6)))
add("xiao_usb", usb, (0.80, 0.80, 0.82), "metal")
comp("xiao_chip", 3.0, 3.0, 0.9, XIAO_X0 + 3.0, XIAO_Y0 + 11.5, (0.05, 0.05, 0.05), z=PCB_TOP + 1.2)
comp("xiao_rf", 2.0, 1.2, 0.8, XIAO_X0 + 2.5, XIAO_Y0 + 2.0, (0.75, 0.6, 0.3), z=PCB_TOP + 1.2)

# MPXH6400A (SSOP-8 з вертикальним штуцером) — швидкий канал тиску
mx, my = px, py
comp("mpxh_body", 10.5, 7.6, 3.0, mx - 5.25, my - 3.8, (0.06, 0.06, 0.06))
nip = cq.Workplane("XY").circle(1.3).extrude(LID_IN_TOP - 0.6 - (PCB_TOP + 3.0) - 0.8).translate((mx, my, PCB_TOP + 3.0))
add("mpxh_port", nip, (0.06, 0.06, 0.06))
# силіконова муфта: штуцер -> канал кришки
sleeve_h = 1.4
sleeve = cq.Workplane("XY").circle(2.4).circle(1.3).extrude(sleeve_h).translate((mx, my, LID_IN_TOP - 0.6 - sleeve_h))
add("sleeve", sleeve, (0.80, 0.12, 0.10), "rubber")
# інші компоненти
comp("boost_ic", 2.0, 2.0, 0.8, 1.0, -6.0, (0.06, 0.06, 0.06))
comp("inductor", 4.0, 4.0, 2.0, 5.0, -7.0, (0.15, 0.15, 0.15), fillet=0.6)
comp("opamp", 3.0, 1.6, 1.0, 9.0, -14.0, (0.06, 0.06, 0.06))
comp("lpcomp_rc", 1.6, 0.8, 0.6, 13.0, -14.0, (0.55, 0.45, 0.3))
for i, (x, y) in enumerate([(1, -1.5), (3, -1.5), (14, -9), (16, -9), (-1, -10), (11.5, -1)]):
    comp(f"cap{i}", 1.6, 0.8, 0.8, x, y, (0.65, 0.55, 0.35))
comp("tact_sw", 6.0, 6.0, 3.5, BTN_XY[0] - 3, BTN_XY[1] - 3, (0.12, 0.12, 0.12))
comp("tact_act", 3.4, 3.4, 1.5, BTN_XY[0] - 1.7, BTN_XY[1] - 1.7, (0.1, 0.1, 0.1), z=PCB_TOP + 3.5)
comp("led", 3.5, 2.8, 1.9, LED_XY[0] - 1.75, LED_XY[1] - 1.4, (0.95, 0.95, 0.95))
comp("jst_bat", 6.0, 4.5, 4.4, 9.5, 10.5, (0.95, 0.93, 0.88))
comp("swd_pads", 6.0, 2.0, 0.1, -20.0, 12.0, (0.85, 0.7, 0.3), "metal")

# ---------------------------------------------------------------- ВЕРХНІ ДРІБНІ ДЕТАЛІ
mesh = cq.Workplane("XY").circle(6.1).extrude(0.25).translate((px, py, LID_IN_TOP - 0.6))
add("mesh", mesh, (0.75, 0.76, 0.78), "metal")              # сітка нерж. 316
membrane = cq.Workplane("XY").circle(6.1).extrude(0.25).translate((px, py, LID_IN_TOP - 0.35))
add("membrane", membrane, (0.97, 0.97, 0.97), "cloth")     # ePTFE IP67 вент
piezo_brass = cq.Workplane("XY").circle(6.0).extrude(0.2).translate((qx, qy, LID_IN_TOP - 0.2))
add("piezo_brass", piezo_brass, (0.80, 0.62, 0.28), "metal")
piezo_cer = cq.Workplane("XY").circle(4.5).extrude(0.2).translate((qx, qy, LID_IN_TOP - 0.4))
add("piezo_ceramic", piezo_cer, (0.92, 0.92, 0.90), "metal")
lp_h = TOP_Z + 0.4 - (PCB_TOP + 1.9)
lightpipe = (cq.Workplane("XY").circle(1.5).extrude(lp_h).faces(">Z").edges().fillet(0.6)
             .union(cq.Workplane("XY").circle(2.4).extrude(0.6).translate((0, 0, lp_h - 2.6 - 0.6)))
             .translate((LED_XY[0], LED_XY[1], PCB_TOP + 1.9)))
add("lightpipe", lightpipe, (0.75, 1.0, 0.8), "glass")
btn = (cq.Workplane("XY").circle(4.4).extrude(0.8)
       .union(cq.Workplane("XY").circle(3.1).extrude(TOP_Z + 0.9 - (PCB_TOP + 5.0)).faces(">Z").edges().fillet(0.8))
       .translate((BTN_XY[0], BTN_XY[1], PCB_TOP + 5.0)))
add("button", btn, (0.85, 0.35, 0.08), "rubber")

# ---------------------------------------------------------------- АКУМУЛЯТОР, ВІБРОМОТОР
bat = (cq.Workplane("XY").box(35, 25, 5.0, centered=(False, False, False)).edges("|X").fillet(1.0)
       .translate((-23.2, -12.5, FLOOR + 0.2)))
add("battery", bat, (0.10, 0.30, 0.65), "wrap")
motor = cq.Workplane("XY").circle(4.0).extrude(2.7).translate((18.5, -9.5, FLOOR))
add("motor", motor, (0.78, 0.78, 0.80), "metal")

# ---------------------------------------------------------------- КРІПЛЕННЯ
for i, (x, y) in enumerate(BOSS_XY):
    ins = (cq.Workplane("XY").polygon(12, INSERT_D + 0.3).extrude(INSERT_H).faces(">Z").workplane()
           .hole(1.6).translate((x, y, BASE_H - INSERT_H)))
    add(f"insert{i}", ins, (0.85, 0.65, 0.25), "brass")
    head = cq.Workplane("XY").circle(1.9).extrude(1.3).faces(">Z").edges().fillet(0.5)
    head = head.cut(cq.Workplane("XY").polygon(6, 1.7).extrude(1.0).translate((0, 0, 0.5)))
    shaft = cq.Workplane("XY").circle(1.0).extrude(10.0).translate((0, 0, -10.0))
    scr = head.union(shaft).translate((x, y, TOP_Z - 1.5 + 0.1))
    add(f"screw{i}", scr, (0.12, 0.12, 0.13), "metal")

# ---------------------------------------------------------------- АДАПТЕР ARC-РЕЙКИ (друк: PETG/Nylon)
AD_L, AD_W, AD_H = 24.0, DT_LEN + 4.0, 7.0
ad = rr_box(AD_L, AD_W, AD_H, 2.5).translate((0, 2.0, -DT_H - AD_H + 1.0))
slot = (cq.Workplane("XZ").polyline([(-DT_TOP_W / 2 - CLR, 0), (DT_TOP_W / 2 + CLR, 0),
                                     (DT_BOT_W / 2 + CLR, -DT_H - CLR), (-DT_BOT_W / 2 - CLR, -DT_H - CLR)])
        .close().extrude(DT_LEN / 2 + 0.3, both=True).translate((0, -0.3, 0)))
ad = ad.cut(slot).cut(cq.Workplane("XY").box(DT_TOP_W + 2, 6, 5, centered=(True, True, False)).translate((0, -DT_LEN / 2 - 4, -2)))
# пружна защіпка, що фіксує корпус
ad = ad.cut(cq.Workplane("XY").box(1.2, 14, AD_H, centered=(True, True, False)).translate((-5.5, -DT_LEN / 2 + 5, -DT_H - AD_H)))
ad = ad.cut(cq.Workplane("XY").box(1.2, 14, AD_H, centered=(True, True, False)).translate((5.5, -DT_LEN / 2 + 5, -DT_H - AD_H)))
# Т-подібний язик під паз ARC-рейки (профіль орієнтовний — звірити з реальним шоломом)
neck = cq.Workplane("XY").box(AD_L - 2, 4.2, 2.0, centered=(True, True, False)).translate((0, 2.0, -DT_H - AD_H + 1.0 - 2.0))
head = (cq.Workplane("XY").box(AD_L - 2, 9.0, 2.0, centered=(True, True, False)).edges("|X").fillet(0.6)
        .translate((0, 2.0, -DT_H - AD_H + 1.0 - 4.0)))
ad = ad.union(neck).union(head)
add("arc_adapter", ad, (0.10, 0.10, 0.11), "matte")

# альтернативна плита під липучку/стропу (окремий STL, у рендер не входить)
vel = rr_box(50, 36, 2.4, 6.0).translate((0, 0, -DT_H - 2.4))
vel = vel.union(rr_box(DT_BOT_W + 8, DT_LEN + 2, DT_H, 2).translate((0, 0, -DT_H))).cut(slot)
for y in (-13, 13):
    vel = vel.cut(cq.Workplane("XY").box(30, 3.5, 10).translate((0, y, -DT_H)))
velcro_plate = vel

# ---------------------------------------------------------------- ЕКСПОРТ
EXPLODE = {  # dz (мм) для рознесеного вигляду
    "arc_adapter": -26, "base": 0, "motor": 9, "battery": 16, "insert": 14,
    "pcb_group": 30, "gasket": 40, "sleeve": 46, "mesh": 50, "membrane": 53, "piezo": 50,
    "lightpipe": 50, "button": 52, "lid": 64, "screw": 84,
}
PCB_GROUP = ("pcb", "xiao", "mpxh", "boost", "induct", "opamp", "lpcomp", "cap", "tact", "led", "jst", "swd")

def explode_of(name):
    if name.startswith(PCB_GROUP):
        return EXPLODE["pcb_group"]
    for k, v in EXPLODE.items():
        if name.startswith(k):
            return v
    return 0

meta = {}
asm = cq.Assembly(name="BlastTag")
for name, (shape, color, mat) in parts.items():
    cq.exporters.export(shape, os.path.join(OUT, "stl", f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
    asm.add(shape, name=name, color=cq.Color(*color))
    meta[name] = {"color": color, "material": mat, "explode": explode_of(name)}
asm.save(os.path.join(OUT, "step", "BlastTag_assembly.step"))
with open(os.path.join(OUT, "parts.json"), "w") as f:
    json.dump(meta, f, indent=1)

# друковані деталі — окремо, у положенні для друку
PRINT = os.path.join(OUT, "print")
os.makedirs(PRINT, exist_ok=True)
cq.exporters.export(base.translate((0, 0, DT_H)), os.path.join(PRINT, "01_base_PETG.stl"))
cq.exporters.export(lid.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, TOP_Z + 0.4 + 1.6)), os.path.join(PRINT, "02_lid_PETG_top-down.stl"))
cq.exporters.export(gasket.translate((0, 0, -BASE_H + GASKET_T / 2)), os.path.join(PRINT, "03_gasket_TPU95A.stl"))
cq.exporters.export(btn.translate((-BTN_XY[0], -BTN_XY[1], -(PCB_TOP + 5.0))), os.path.join(PRINT, "04_button_TPU95A.stl"))
cq.exporters.export(ad, os.path.join(PRINT, "05_arc_adapter_PETG.stl"))
cq.exporters.export(velcro_plate, os.path.join(PRINT, "06_velcro_strap_plate_PETG.stl"))
for n in ("base", "lid", "arc_adapter"):
    cq.exporters.export(parts[n][0], os.path.join(OUT, "step", f"{n}.step"))

bb = base.union(lid).val().BoundingBox()
print("parts:", len(parts), "case bbox: %.1f x %.1f x %.1f" % (bb.xlen, bb.ylen, bb.zlen))
vol = sum(parts[n][0].val().Volume() for n in ("base", "lid"))
print("printed volume base+lid: %.1f cm3 (~%.1f g PETG)" % (vol / 1000, vol / 1000 * 1.27))
