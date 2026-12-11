"""Blender (4.0) рендер BlastTag:  blender -b -P render.py -- <out_dir> <view> [samples]
view: hero | exploded | cutaway | helmet | top
"""
import bpy, sys, os, json, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, VIEW = argv[0], argv[1]
SAMPLES = int(argv[2]) if len(argv) > 2 else 128
LIGHT_K = float(os.environ.get('LK', '1.0'))
S = 0.01  # 1 мм -> 0.01 м-одиниці Blender (1 BU = 100 мм)

meta = json.load(open(os.path.join(OUT, "parts.json")))

# ------------------------------------------------------------------ сцена
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = False
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.004
sc.cycles.blur_glossy = 1.0
sc.cycles.sample_clamp_indirect = 3.0
try:
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
except Exception:
    pass
sc.render.resolution_x, sc.render.resolution_y = (1800, 1200) if SAMPLES > 40 else (720, 480)
sc.render.film_transparent = False
sc.view_settings.view_transform = "Filmic" if "Filmic" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "AgX"
sc.view_settings.look = "Medium High Contrast" if sc.view_settings.view_transform == "Filmic" else "None"
sc.cycles.max_bounces = 8
sc.cycles.transmission_bounces = 8

world = bpy.data.worlds.new("w"); sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.80, 0.81, 0.83, 1)
bg.inputs[1].default_value = 0.12

# ------------------------------------------------------------------ матеріали
_mats = {}
def nodes_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes["Principled BSDF"]

def set_in(p, key, val):
    for k in ([key] if isinstance(key, str) else key):
        if k in p.inputs:
            p.inputs[k].default_value = val
            return

def material(kind, color):
    key = (kind, tuple(round(c, 3) for c in color))
    if key in _mats:
        return _mats[key]
    m, n, l, p = nodes_mat(f"{kind}_{len(_mats)}")
    set_in(p, "Base Color", (*color, 1))
    if kind == "matte":          # FDM-пластик з ледь помітними шарами
        set_in(p, "Roughness", 0.62)
        set_in(p, ["Specular IOR Level", "Specular"], 0.35)
        tc = n.new("ShaderNodeTexCoord"); wave = n.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"; wave.bands_direction = "Z"
        wave.inputs["Scale"].default_value = 1.57  # період ~0.2 мм (координати об’єкта в мм)
        wave.inputs["Distortion"].default_value = 0.3
        bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.06
        bump.inputs["Distance"].default_value = 0.0005
        l.new(tc.outputs["Object"], wave.inputs["Vector"])
        l.new(wave.outputs["Fac"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], p.inputs["Normal"])
    elif kind == "plastic":
        set_in(p, "Roughness", 0.4)
    elif kind == "pcb":
        set_in(p, "Roughness", 0.28); set_in(p, ["Coat Weight", "Clearcoat"], 0.4)
    elif kind in ("metal", "brass"):
        set_in(p, "Metallic", 1.0); set_in(p, "Roughness", 0.28 if kind == "metal" else 0.22)
    elif kind == "rubber":
        set_in(p, "Roughness", 0.75); set_in(p, ["Specular IOR Level", "Specular"], 0.25)
    elif kind == "glass":
        set_in(p, "Roughness", 0.05); set_in(p, ["Transmission Weight", "Transmission"], 1.0)
        set_in(p, "IOR", 1.49)
    elif kind == "wrap":
        set_in(p, "Roughness", 0.25); set_in(p, ["Coat Weight", "Clearcoat"], 0.6)
    elif kind == "cloth":
        set_in(p, "Roughness", 0.95)
    elif kind == "emit":
        set_in(p, ["Emission Color", "Emission"], (*color, 1)); set_in(p, "Emission Strength", 6.0)
    _mats[key] = m
    return m

# ------------------------------------------------------------------ імпорт
def import_stl(path):
    before = set(bpy.data.objects)
    try:
        bpy.ops.wm.stl_import(filepath=path)
    except Exception:
        bpy.ops.import_mesh.stl(filepath=path)
    ob = [o for o in bpy.data.objects if o not in before][0]
    return ob

objs = {}
for name, m in meta.items():
    ob = import_stl(os.path.join(OUT, "stl", name + ".stl"))
    ob.name = name
    ob.scale = (S, S, S)
    me = ob.data
    for poly in me.polygons:
        poly.use_smooth = True
    if hasattr(me, "use_auto_smooth"):
        me.use_auto_smooth = True; me.auto_smooth_angle = math.radians(32)
    else:
        mod = ob.modifiers.new("ws", "WEIGHTED_NORMAL") if False else None
        try:
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(32))
        except Exception:
            pass
    kind = m["material"]
    color = m["color"]
    if name == "led":
        kind, color = "emit", (0.1, 1.0, 0.25)
    if name == "lightpipe":
        kind, color = "emit", (0.15, 0.9, 0.3)
    me.materials.append(material(kind, color))
    objs[name] = ob

root = bpy.data.objects.new("root", None); sc.collection.objects.link(root)
for ob in objs.values():
    ob.parent = root

# ------------------------------------------------------------------ студія
def backdrop(z0=-0.12, size=6.0, color=(0.86, 0.87, 0.88)):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z0))
    fl = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    # загин задника
    me = fl.data
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.subdivide(number_cuts=40)
    bpy.ops.object.mode_set(mode="OBJECT")
    for v in me.vertices:
        y = v.co.y
        if y > 0.6:
            t = y - 0.6
            v.co.z += t * t * 0.9
    for p in me.polygons:
        p.use_smooth = True
    m, n, l, p = nodes_mat("backdrop")
    set_in(p, "Base Color", (*color, 1)); set_in(p, "Roughness", 0.9)
    me.materials.append(m)
    return fl

def area_light(name, loc, target, power, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = power; ld.size = size; ld.color = color
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo)
    lo.location = loc
    d = Vector(target) - Vector(loc)
    lo.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return lo

def camera(loc, target, lens=70, dof=None):
    cd = bpy.data.cameras.new("cam"); cd.lens = lens
    co = bpy.data.objects.new("cam", cd); sc.collection.objects.link(co)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if dof:
        cd.dof.use_dof = True; cd.dof.focus_distance = (Vector(target) - Vector(loc)).length; cd.dof.aperture_fstop = dof
    sc.camera = co
    return co

def studio(target, scale=1.0):
    k = LIGHT_K * scale * scale
    area_light("key", (1.6 * scale, -1.6 * scale, 2.0 * scale), target, 60 * k, 1.2 * scale)
    area_light("fill", (-2.2 * scale, -0.9 * scale, 1.1 * scale), target, 18 * k, 2.0 * scale, (0.9, 0.95, 1.0))
    area_light("rim", (-0.5 * scale, 2.2 * scale, 1.6 * scale), target, 45 * k, 0.9 * scale, (1.0, 0.95, 0.9))
    area_light("top", (0, 0, 2.8 * scale), target, 15 * k, 2.0 * scale)

def apply_explode(factor=1.0):
    for n, ob in objs.items():
        ob.location.z = meta[n]["explode"] * S * factor

def hide(names_prefix):
    for n, ob in objs.items():
        if n.startswith(names_prefix):
            ob.hide_render = True

def cut_half(names, y_cut=4.0):
    """Розріз корпусу площиною Y = y_cut (видаляємо половину з y > y_cut... ближню до камери)."""
    bpy.ops.mesh.primitive_cube_add(size=1)
    cutter = bpy.context.active_object
    cutter.scale = (1.0, 0.5, 0.6); cutter.location = (0, (y_cut * S) - 0.25, 0.05)
    cutter.hide_render = True; cutter.display_type = "WIRE"
    for n in names:
        ob = objs[n]
        mod = ob.modifiers.new("cut", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.object = cutter
        mod.solver = "EXACT"
    return cutter

def save(name):
    sc.render.filepath = os.path.join(OUT, "renders", name + ".png")
    os.makedirs(os.path.dirname(sc.render.filepath), exist_ok=True)
    bpy.ops.render.render(write_still=True)

def project_labels(fname, groups):
    """Записує 2D-координати (у пікселях) центрів груп деталей для підписів."""
    from bpy_extras.object_utils import world_to_camera_view
    bpy.context.view_layer.update()
    res = {}
    for label, prefixes in groups.items():
        pts = []
        for n, ob in objs.items():
            if n.startswith(tuple(prefixes)) and not ob.hide_render:
                for c in ob.bound_box:
                    pts.append(ob.matrix_world @ Vector(c))
        if not pts:
            continue
        ctr = sum(pts, Vector()) / len(pts)
        p = world_to_camera_view(sc, sc.camera, ctr)
        xs = [world_to_camera_view(sc, sc.camera, q).x for q in pts]
        res[label] = {"x": p.x * sc.render.resolution_x, "y": (1 - p.y) * sc.render.resolution_y,
                      "xmax": max(xs) * sc.render.resolution_x, "xmin": min(xs) * sc.render.resolution_x}
    json.dump(res, open(os.path.join(OUT, "renders", fname), "w"), indent=1)

# ------------------------------------------------------------------ види
C = Vector((0, 0, 0.08))
if VIEW == "hero":
    backdrop(z0=(-10.0 - 0.6) * S)
    studio(C, 1.0)
    root.rotation_euler = (0, 0, math.radians(-18))
    camera((1.45, -1.85, 1.30), (0.0, 0.0, 0.03), lens=85, dof=4.0)
    save("01_hero_assembled")
elif VIEW == "exploded":
    apply_explode(1.0)
    backdrop(z0=(-36.0) * S, color=(0.9, 0.91, 0.92))
    studio(Vector((0, 0, 0.3)), 1.4)
    root.rotation_euler = (0, 0, math.radians(-25))
    sc.render.resolution_x, sc.render.resolution_y = 1500, 1900
    camera((2.05, -2.45, 1.95), (0.0, 0.0, 0.30), lens=62)
    if not os.environ.get("NORENDER"):
        save("02_exploded")
    project_labels("02_exploded_labels.json", {
        "Кришка (PETG), порт тиску з решіткою": ["lid"],
        "Гвинти M2×12": ["screw1"],
        "Кнопка (TPU) і світловод RGB-індикатора": ["button", "lightpipe"],
        "Сітка 316 + мембрана ePTFE (IP67)": ["mesh", "membrane"],
        "П'єзо-тригер Ø12 (миттєве пробудження)": ["piezo"],
        "Силіконова муфта порту": ["sleeve"],
        "Ущільнювач TPU": ["gasket"],
        "Плата: XIAO nRF52840 Sense + MPXH6400A": ["pcb", "xiao", "mpxh", "adxl", "bmp", "boost", "induct", "opamp", "lpcomp", "cap", "tact", "led", "jst", "swd"],
        "Термовставки M2": ["insert0"],
        "Акумулятор Li-Po 400 мА·год": ["battery"],
        "Вібромотор Ø8": ["motor"],
        "Основа (PETG) з «ластівчиним хвостом»": ["base"],
        "Адаптер на рейку ARC шолома": ["arc_adapter"],
    })
elif VIEW == "cutaway":
    hide("screw")
    cut_half([n for n in objs if not n.startswith(("screw",))], y_cut=4.0)
    backdrop(z0=(-10.0 - 0.6) * S)
    studio(C, 1.0)
    root.rotation_euler = (0, 0, math.radians(-8))
    camera((0.55, -2.25, 0.85), (0.0, 0.02, 0.06), lens=100, dof=8)
    save("03_cutaway")
elif VIEW == "top":
    backdrop(z0=(-10.0 - 0.6) * S)
    studio(C, 1.0)
    camera((0.0, -0.15, 2.9), (0.0, 0.0, 0.0), lens=120)
    save("05_top")
elif VIEW == "helmet":
    # спрощений шолом високого крою з рейкою ARC (умовна модель для ілюстрації)
    R = 1.05  # ~105 мм
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=R, location=(0, 0, 0))
    h = bpy.context.active_object; h.name = "helmet"
    h.scale = (1.0, 1.17, 0.92)
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    for v in h.data.vertices:
        v.select = v.co.z < -0.05
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.delete(type="VERT"); bpy.ops.object.mode_set(mode="OBJECT")
    # виріз «високого крою» над вухами
    bpy.ops.mesh.primitive_cylinder_add(radius=0.30, depth=3.0, location=(0, 0.05, -0.12), rotation=(0, math.radians(90), 0))
    ear = bpy.context.active_object; ear.hide_render = True; ear.display_type = "WIRE"
    sol = h.modifiers.new("sol", "SOLIDIFY"); sol.thickness = 0.08; sol.offset = -1; sol.material_offset_rim = 1
    bo = h.modifiers.new("ear", "BOOLEAN"); bo.object = ear; bo.solver = "EXACT"
    bev = h.modifiers.new("bev", "BEVEL"); bev.width = 0.012; bev.segments = 3; bev.limit_method = "ANGLE"
    for p in h.data.polygons:
        p.use_smooth = True
    m, n, l, p = nodes_mat("helmet")
    set_in(p, "Base Color", (0.24, 0.24, 0.17, 1)); set_in(p, "Roughness", 0.72)
    noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 60
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
    l.new(noise.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs["Normal"], p.inputs["Normal"])
    h.data.materials.append(m)
    em, en, el, ep = nodes_mat("edge"); set_in(ep, "Base Color", (0.03, 0.03, 0.03, 1)); set_in(ep, "Roughness", 0.6)
    h.data.materials.append(em)
    # кріплення ПНБ спереду
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -1.08, 0.34))
    shroud = bpy.context.active_object; shroud.scale = (0.34, 0.1, 0.2); shroud.rotation_euler = (math.radians(-28), 0, 0)
    sb = shroud.modifiers.new("b", "BEVEL"); sb.width = 0.03; sb.segments = 4
    shroud.data.materials.append(em)
    # рейка ARC: смуга, що повторює поверхню (перетин потовщеної оболонки зі смугою)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=R + 0.005, location=(0, 0, 0))
    rail = bpy.context.active_object; rail.name = "rail"
    rail.scale = (1.0, 1.17, 0.92); bpy.ops.object.transform_apply(scale=True)
    rsol = rail.modifiers.new("sol", "SOLIDIFY"); rsol.thickness = 0.05; rsol.offset = 1
    bpy.ops.mesh.primitive_cube_add(size=1, location=(1.0, 0.0, 0.26))
    band = bpy.context.active_object; band.scale = (1.0, 1.45, 0.17); band.hide_render = True; band.display_type = "WIRE"
    rb = rail.modifiers.new("band", "BOOLEAN"); rb.operation = "INTERSECT"; rb.object = band; rb.solver = "EXACT"
    for p in rail.data.polygons:
        p.use_smooth = True
    rm, rn, rl, rp = nodes_mat("rail")
    set_in(rp, "Base Color", (0.05, 0.05, 0.05, 1)); set_in(rp, "Roughness", 0.55)
    rail.data.materials.append(rm)
    # пристрій на рейці (збоку шолома)
    hide("screw")
    root.rotation_mode = "ZYX"
    root.rotation_euler = (0, math.radians(73), math.radians(90))
    root.location = Vector((0.988, -0.25, 0.26)) + Vector((0.916, 0, 0.279)).normalized() * 0.155
    backdrop(z0=-1.1, size=40, color=(0.83, 0.84, 0.85))
    studio(Vector((0.4, 0, 0.2)), 2.6)
    camera((3.4, -1.55, 1.25), (0.45, -0.15, 0.12), lens=50, dof=5.6)
    save("04_on_helmet")
