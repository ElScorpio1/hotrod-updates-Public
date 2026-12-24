# Skoda 1000 MB v42 - osvetleni presne v28 (jen sun, sede pozadi),
# azurovy lak, chrom naraznik pred plechem, tenci tesneni.
# Skoda 1000 MB v41 - predek/chrom/svetla z v28 zachovat, jen vyssi
# rozliseni renderu 2560x1600; prostredi a chrom presne jako v28.
# Skoda 1000 MB v40 - ZMENA ZAKLADU: cisty proceduralni lak bez foto
# textury + prepocitane normaly, skla z vyhlazene kontury otvoru,
# chrom s geometrii odrazoveho pruhu, interier z extrudovanych profilu,
# detaily z checklistu originalu vcetne ploutve zadniho vika.
# Skoda 1000 MB v37 - oprava vad v36 (pevna syta azurova, chrom s tmavym
# odrazem, mensi znak, uzsi prstenec, kratsi blinkr, vnitrni tesneni,
# zebra svetel ven, mensi zasterka, tvarovanejsi interier)
# Skoda 1000 MB v36 - oprava vad v35 (lak sjednocen remapem modrych texelu
# na median laku s detail faktorem, chrom metal 0,9 + jasnejsi horizont,
# uzsi kremovy prstenec, vetsi znak, cocka blinkru, vetsi napis, ovalne
# chrom zrcatko, jemnejsi scan skel 6-7,5 mm + Chaikin tesneni, cocky zadnich
# svetel, tvarovana zasterka, sedadla/palubka subsurf + bocni operky)
# Konzultace: Kilo Gateway (reflection/beam-contributor) + Pollinations
# s celym zadanim; pouzit jen high-pass detail a Chaikin koncept, jejich
# kod zamitnut (cerna base chromu, znak 0,18, vymyslena Clearcoat API).
# Skoda 1000 MB v35 - oprava vad v34 (bocni skla: no-hit je otvor jen uvnitr
# siluety sloupce, inpaint jen syté modre + blend k laku, prostredi chromu
# s sedym horizontem, oblozeni sloupku dovnitr, tesneni 12 mm)
# Skoda 1000 MB v34 - oprava vad v33 (tesneni jako plochy pasek v rovine otvoru,
# ram cela podle zakriveni panelu, inpaint jen z modreho laku + pryc ORM/normaly,
# chrom s kontrastnim prostredim, kremovy prstenec podle fotky, interier hladky)
# Skoda 1000 MB v32 - oprava vad v31 (skla z otvoru, zadne kryci desky, inpaint beze stop, chrom, interier) (palubka, panely, strop, skla, kola, svetla, SPZ, detaily, interier); dotazeni na uroven placeneho modelu (129 USD), balicek v21.
# Kod od jine AI (porovnani-129/kod-jina-ai.py) + prevod textury na 4096 z v16.
# Navazuje na v16 (kola v meritku), pridava podle POROVNANI.md:
#  exterier: prolisy poklice, otvory disku, dezen + napisy pneu, lem podbehu,
#            zadni svetla jako geometrie, SPZ "MB 1000", napis SKODA s hackem,
#            sterace, jedno zrcatko cele venku, zasterky, predni blinkry
#  interier: sedadla, palubka s budiky, volant, radici paka, pedaly, koberec,
#            tapecirunek dveri s klickami, strop, vnitrni zrcatko, pasy
#            - vse jako samostatne pojmenovane dily (prefix v17_)
# ZAVAZNA PRAVIDLA:
#  - tvary decimace2 se nemeni (zadna decimace, zadny smoothing karoserie;
#    z meshe se odstrani jen plochy puvodnich kol uvnitr podbehu jako ve v16)
#  - lak se nemeni (barva ani textura; jen clearcoat vrstva + oprava
#    cernych skvrn v laku stejne jako v16, cervena tecka u sloupku)
#  - skla se nemeni v poloze (na skla se vubec nesaha)
#  - nic se neduplikuje: dily z predchoziho behu (v17_*, v16 kola/dily)
#    se na zacatku smazou, jmena jsou unikatni, beh je idempotentni
#  - vse v realnem meritku (metry): pneu 155-14 prumer 0,608, sirka 0,155;
#    poklice prumer 0,200; znak prumer 0,052
# Pouziti:
#   blender -b --python kod-jina-ai.py -- vstup.glb vystup.glb prefix druh
#   druh: 1000mb | 1100mb | mbx   (stejne rozhrani jako v16)
import bpy
import bmesh
import math
import os
import sys

import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(argv) < 4:
    raise SystemExit("Pouziti: blender -b --python skript.py -- vstup.glb vystup.glb prefix druh")
SRC, OUT, PREFIX, KIND = argv[0], argv[1], argv[2], argv[3]
if not os.path.isfile(SRC):
    raise SystemExit("Vstupni soubor neexistuje: " + SRC)
for _d in (os.path.dirname(os.path.abspath(OUT)), os.path.dirname(os.path.abspath(PREFIX))):
    os.makedirs(_d, exist_ok=True)
if KIND not in ("1000mb", "1100mb", "mbx"):
    raise SystemExit("Nepovoleny druh auta: " + KIND)

# --- realne rozmery (metry) ---
CAR_LEN = 4.17
CAR_W = 1.62
CAR_H = 1.39
TYRE_R = 0.304            # 155-14, prumer 0,608
TYRE_W = 0.155
RIM_R = 0.190             # vnejsi lem rafku 4Jx14
CREAM_IN, CREAM_OUT = 0.112, 0.148  # odhad z fotek, viz DILY.md
HUBCAP_R = 0.100          # prumer 0,200, odhad z fotek (neovereno), viz DILY.md
HUBCAP_DEPTH = 0.032
EMBLEM_R = 0.026          # prumer 0,052 podle fotky (v36 0,068 byl terc)
WHEEL_X = (1.24, -1.16)   # stredy podbehu decimace2 (prevzato z v16)
WHEEL_Y_FRONT = 0.64   # rozchod 1,28
WHEEL_Y_REAR = 0.625   # rozchod 1,25
WHEEL_Z = TYRE_R
MIRROR_SIDE = 1           # +1 = leva strana (ridic, +Y); otocit, je-li model zrcadleny
STEER_Y = 0.36            # volant vlevo

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)

# --- nic neduplikovat: smazat dily z predchozich behu (v17 i v16) ---
OLD_PREFIXES = ("v17_", "kolo-", "zasterka", "zrcatko", "sterac", "znak-sloupku", "tyre-", "whitewall-", "rim-", "hubcap-")
for o in list(bpy.data.objects):
    if o.name.startswith(OLD_PREFIXES) and o.name != "v17_karoserie":
        bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.materials):
    if m.name.startswith(("v17-", "v16-")) and m.users == 0:
        bpy.data.materials.remove(m)


def set_inp(bsdf, names, value):
    for n in names:
        if n in bsdf.inputs:
            bsdf.inputs[n].default_value = value
            return


def make_mat(name, rgb, rough=0.4, metal=0.0, alpha=1.0):
    m = bpy.data.materials.new("v17-" + name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = tuple(
        (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
        for c in rgb) + (1.0,)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            pass
    return m


RUBBER = make_mat("pneu", (0.012, 0.012, 0.012), 0.92)
TREAD = make_mat("dezen", (0.03, 0.03, 0.03), 0.95)
CREAM = make_mat("krem", (0.85, 0.78, 0.60), 0.38)
CHROME = make_mat("chrom", (0.62, 0.65, 0.68), 0.22, 1.0)  # presne v28  # v37 zrcadlovy; tmavy pruh dela prostredi
GLASS = make_mat("sklo", (0.62, 0.74, 0.78), 0.05, 0.0, alpha=0.16)
SEAL = make_mat("tesneni", (0.008, 0.008, 0.008), 0.85)
DARK = make_mat("tmava", (0.02, 0.02, 0.02), 0.8)
CAVITY = make_mat("dutina", (0.005, 0.005, 0.005), 0.95)
REDLENS = make_mat("svetlo-cervene", (0.45, 0.015, 0.01), 0.18)
ORANGELENS = make_mat("svetlo-oranzove", (0.65, 0.22, 0.01), 0.18)
PLATE = make_mat("spz-cerna", (0.008, 0.008, 0.01), 0.35)
WHITE = make_mat("bila", (0.92, 0.92, 0.90), 0.4)
MIRRORGLASS = make_mat("zrcadlo", (0.75, 0.82, 0.88), 0.03, 1.0)
VINYL = make_mat("sedadla-bezova", (0.72, 0.58, 0.32), 0.65)
VINYL_D = make_mat("sedadla-svy", (0.45, 0.39, 0.30), 0.7)
DASH_TOP = make_mat("palubka-horni", (0.10, 0.10, 0.11), 0.55)
DASH_LOW = make_mat("palubka-svetla", (0.85, 0.78, 0.55), 0.6)
CARPET = make_mat("koberec", (0.05, 0.05, 0.055), 0.98)
DOORCARD = make_mat("tapecirunek", (0.55, 0.52, 0.46), 0.75)
HEADLINER = make_mat("strop", (0.42, 0.41, 0.38), 0.9)
BAKELITE = make_mat("bakelit", (0.015, 0.015, 0.018), 0.25)
GAUGE = make_mat("budiky", (0.01, 0.01, 0.012), 0.3)
for _m in (GLASS, SEAL, RUBBER):
    try:
        _m.use_backface_culling = False
    except Exception:
        pass

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
if not meshes:
    raise SystemExit("V souboru neni zadny mesh.")
body = max(meshes, key=lambda o: len(o.data.polygons))
body.name = "v17_karoserie"
print("BODY", body.name, len(body.data.polygons))

# --- lak: barva/textura beze zmeny, jen clearcoat + pryc normal mapa ---
for m in body.data.materials:
    if m and m.use_nodes:
        # jen lak: principled, jehoz Base Color napaji obrazkova textura.
        # Chrom/svetla/skla v meshi se nemeni (v30 je prepisovala vsechny).
        paint_nodes = []
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                bc = n.inputs.get("Base Color")
                if bc and any(l.from_node.type == "TEX_IMAGE" for l in bc.links):
                    paint_nodes.append(n)
        for n in paint_nodes:
            n.inputs["Metallic"].default_value = 0.0
            n.inputs["Roughness"].default_value = 0.50
            set_inp(n, ("Coat Weight", "Clearcoat"), 0.15)
            set_inp(n, ("Coat Roughness", "Clearcoat Roughness"), 0.08)
            # v34: ORM (metallic/roughness) a normal mapa z glTF zustavaly
            # pripojene a delaly cerne/zelene fleky u svetel a SPZ.
            # Z laku zustava jen base color textura, zbytek skalary.
            for inp_name in ("Normal", "Metallic", "Roughness",
                             "Specular IOR Level", "Specular",
                             "Coat Weight", "Clearcoat",
                             "Coat Roughness", "Clearcoat Roughness",
                             "Coat Normal", "Clearcoat Normal",
                             "Emission Color", "Emission", "Alpha"):
                inp = n.inputs.get(inp_name)
                if inp:
                    for link in list(inp.links):
                        m.node_tree.links.remove(link)
        print("MATERIAL LAK UPRAVEN", m.name, len(paint_nodes))


def box_blur(a, r):
    pad = np.pad(a, ((r, r), (r, r)) + ((0, 0),) * (a.ndim - 2), mode="edge")
    c = pad.cumsum(axis=0).cumsum(axis=1)
    c = np.pad(c, ((1, 0), (1, 0)) + ((0, 0),) * (a.ndim - 2))
    n = 2 * r + 1
    return (c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]) / (n * n)


# --- textura: jen oprava cernych skvrn a cervene tecky v laku (jako v16),
#     zadny upscale vydavany za 4K detail; vzorek barvy laku pro lem podbehu
LAK_RGB = (0.05, 0.25, 0.45)
try:
    img = None
    for m in body.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    img = n.image
    if img and img.size[0] > 64:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        a = px.reshape(h, w, 4).copy()
        for _ in range(2):
            r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
            blue = ((b > r + 0.03) & (b > g + 0.01) & (b > 0.03)).astype(np.float32)
            frac = box_blur(blue, 10)
            dark = np.maximum(np.maximum(r, g), b) < 0.05
            red_dot = (r > 0.25) & (r > g + 0.15) & (r > b + 0.15) & (frac > 0.6)
            spot = (dark & (frac > 0.5)) | red_dot
            if not spot.any():
                break
            avg = box_blur(a[:, :, :3] * blue[:, :, None], 10) / np.maximum(
                frac[:, :, None], 1e-4)
            a[:, :, :3] = np.where(spot[:, :, None], avg, a[:, :, :3])
            print("FLEKY OPRAVENO", int(spot.sum()))
        blue_px = a[:, :, :3][(a[:, :, 2] > a[:, :, 0] + 0.05) & (a[:, :, 2] > 0.05)]
        if len(blue_px) > 100:
            LAK_RGB = tuple(float(v) for v in np.median(blue_px, axis=0))
        # --- UV inpaint duplicit v textuře: texely, jejichz 3D poloha lezi
        # v oblasti puvodniho napisu/SPZ/svetel/blinkru, prebarvit na lak.
        # Vzorkuje se uvnitr trojuhelniku (barycentricky), ne cely UV obdelnik.
        try:
            uv_layer = body.data.uv_layers.active
            if uv_layer:
                regions = [
                    ("napis", lambda p: p.x > 1.88 and abs(p.y) < 0.44 and 0.48 < p.z < 0.74),
                    ("spz", lambda p: p.x < -1.86 and abs(p.y) < 0.48 and 0.44 < p.z < 0.78),
                    ("zadni-svetla", lambda p: p.x < -1.84 and 0.40 < abs(p.y) < 0.80 and 0.48 < p.z < 0.86),
                    ("blinkry", lambda p: p.x > 1.62 and abs(p.y) > 0.54 and 0.44 < p.z < 0.66),
                ]
                # v32: maska + difuze z okoli + posunute zrno laku,
                # zadna jednobarevna vypln (ve v31 byly videt skvrny)
                inpaint_mask = np.zeros((h, w), dtype=bool)
                verts_co = [v.co for v in body.data.vertices]
                # mesh jeste neni preskalovany na metry: normalizovat polohy
                _mn = [min(v[i] for v in verts_co) for i in range(3)]
                _mx = [max(v[i] for v in verts_co) for i in range(3)]
                _sc = (CAR_LEN / max(_mx[0] - _mn[0], 1e-6),
                       CAR_W / max(_mx[1] - _mn[1], 1e-6),
                       CAR_H / max(_mx[2] - _mn[2], 1e-6))
                def _norm(p):
                    return Vector(((p.x - (_mn[0] + _mx[0]) / 2) * _sc[0],
                                   (p.y - (_mn[1] + _mx[1]) / 2) * _sc[1],
                                   (p.z - _mn[2]) * _sc[2]))
                painted = {name: 0 for name, _ in regions}
                for poly in body.data.polygons:
                    c = _norm(poly.center)
                    hit_regions = [name for name, fn in regions if fn(c)]
                    if not hit_regions:
                        continue
                    idx = list(poly.vertices)
                    loops = list(poly.loop_indices)
                    # triangulace fanem
                    for t in range(1, len(idx) - 1):
                        tri_v = [verts_co[idx[0]], verts_co[idx[t]], verts_co[idx[t + 1]]]
                        tri_uv = [uv_layer.data[loops[0]].uv,
                                  uv_layer.data[loops[t]].uv,
                                  uv_layer.data[loops[t + 1]].uv]
                        for name, fn in regions:
                            if name not in hit_regions:
                                continue
                            for i in range(9):
                                for j in range(9 - i):
                                    u = i / 8.0; v = j / 8.0; wgt = 1.0 - u - v
                                    p = _norm(tri_v[0] * wgt + tri_v[1] * u + tri_v[2] * v)
                                    if not fn(p):
                                        continue
                                    uvx = tri_uv[0].x * wgt + tri_uv[1].x * u + tri_uv[2].x * v
                                    uvy = tri_uv[0].y * wgt + tri_uv[1].y * u + tri_uv[2].y * v
                                    px_i = int(uvx * (w - 1)); py_i = int(uvy * (h - 1))
                                    for dy in (-1, 0, 1):
                                        for dx in (-1, 0, 1):
                                            xx = min(max(px_i + dx, 0), w - 1)
                                            yy = min(max(py_i + dy, 0), h - 1)
                                            inpaint_mask[yy, xx] = True
                                    painted[name] += 1
                if inpaint_mask.any():
                    # dilatace o 2 texely: antialiasovane hrany duplicit
                    inpaint_mask = box_blur(inpaint_mask.astype(np.float32), 2) > 0
                    # v34: difuze JEN z modrych texelu laku. Difuze ze vsech
                    # znamych texelu rozmazavala cernou/cervenou/zelenou
                    # z puvodnich svetel a SPZ do laku (fleky ve v33).
                    _r, _g, _b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
                    # v35: jen syte modry lak. Svetle sedomodre texely
                    # chromu/odrazu (v34) delaly bile celo.
                    known = ((_b > _r + 0.10) & (_b > _g + 0.03)
                             & (_r < 0.35) & (_b > 0.05)
                             & (~inpaint_mask)).astype(np.float32)
                    remaining = inpaint_mask.copy()
                    for _rad in (2, 4, 8, 16, 32, 64):
                        _w = box_blur(known, _rad)
                        _avg = box_blur(a[:, :, :3] * known[:, :, None],
                                        _rad) / np.maximum(_w[:, :, None], 1e-4)
                        fill = remaining & (_w > 0.03)
                        if fill.any():
                            # blend k medianu laku: vypln zustane modra
                            _avg = 0.45 * _avg + 0.55 * np.array(
                                LAK_RGB, dtype=np.float32)
                            a[:, :, :3] = np.where(fill[:, :, None], _avg,
                                                   a[:, :, :3])
                            known = np.where(fill, 1.0, known)
                            remaining = remaining & (~fill)
                        if not remaining.any():
                            break
                    if remaining.any():
                        a[:, :, :3] = np.where(
                            remaining[:, :, None],
                            np.array(LAK_RGB, dtype=np.float32), a[:, :, :3])
                print("UV INPAINT DUPLICIT", painted, "texelu", int(inpaint_mask.sum()))
        except Exception as e:
            print("UV INPAINT FAIL", e)
        # --- v36: sjednoceni laku. Baked lighting v texture dela svetlou
        # strechu/kapotu a tmavsi boky. Modre texely laku se remapuji na
        # median laku nasobeny lokalnim detail faktorem (high-pass), takze
        # spáry dveri, lamely a kliky (nemodre texely) zustavaji nedotcene.
        try:
            _r, _g, _b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
            _lum = (_r + _g + _b) / 3.0
            _blur = box_blur(_lum, 3)
            _detail = np.clip(_lum / np.maximum(_blur, 1e-4), 0.96, 1.04)
            # v37: pevna syta azurova podle zavazne fotky (sRGB ~#0b7fab,
            # v linearni texture ~0,004/0,20/0,40). Median v36 byl bledy.
            _target = np.array((0.007, 0.19, 0.35), dtype=np.float32)
            _sat = np.clip((_b - np.maximum(_r * 1.10, _g * 0.98)) * 14.0,
                           0.0, 1.0)
            _wgt = (_sat * 0.97)[:, :, None]
            _new = _target[None, None, :] * _detail[:, :, None]
            a[:, :, :3] = a[:, :, :3] * (1.0 - _wgt) + _new * _wgt
            LAK_RGB = tuple(float(v) for v in _target)
            print("LAK SJEDNOCEN texelu", int((_sat > 0.5).sum()),
                  "cil", LAK_RGB)
        except Exception as e:
            print("LAK SJEDNOCENI FAIL", e)
        if max(w, h) < 4096:
            # Zvetseni na 4096 + unsharp, aby to nebylo rozmazane (z v16).
            # Poctive: ostry upscale, ne puvodni 4K detail.
            f = -(-4096 // max(w, h))
            yi = np.linspace(0, h - 1, h * f)
            xi = np.linspace(0, w - 1, w * f)
            y0 = np.floor(yi).astype(int); y1 = np.minimum(y0 + 1, h - 1)
            x0 = np.floor(xi).astype(int); x1 = np.minimum(x0 + 1, w - 1)
            fy = (yi - y0)[:, None, None]; fx = (xi - x0)[None, :, None]
            up = (a[y0][:, x0] * (1 - fy) * (1 - fx) + a[y0][:, x1] * (1 - fy) * fx
                  + a[y1][:, x0] * fy * (1 - fx) + a[y1][:, x1] * fy * fx)
            diff = up - box_blur(box_blur(up, 2), 2)
            a = np.clip(up, 0, 1)  # bez unsharp: zvyraznoval skvrny
            img.scale(w * f, h * f)
            print("TEXTURA UPSCALE NA 4096", w, "->", w * f)
        img.pixels.foreach_set(a.reshape(-1).astype(np.float32))
        img.update()
        try:
            img.pack()
        except Exception as e:
            print("PACK FAIL", e)
except Exception as e:
    print("TEXTURA FAIL", e)
LAK = make_mat("lak-lem", LAK_RGB, 0.32)
# LAK_RGB je median z textury (linearni), make_mat ho bere jako sRGB:
# nastavit primo linearni hodnotu, jinak kryci panely ztmavnou
LAK.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = tuple(LAK_RGB) + (1.0,)
set_inp(LAK.node_tree.nodes["Principled BSDF"], ("Coat Weight", "Clearcoat"), 0.65)

# --- meritko: jen kdyz vstup neni v metrech; rovnomerne, tvar se nemeni ---
bpy.context.view_layer.objects.active = body
body.select_set(True)
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
ws = [body.matrix_world @ v.co for v in body.data.vertices]
mins = [min(w[i] for w in ws) for i in range(3)]
maxs = [max(w[i] for w in ws) for i in range(3)]
dims = [maxs[i] - mins[i] for i in range(3)]
print("DIMS BEFORE", dims)
# Vstupni mesh nema pomery skutecneho auta; decimace2 ma 4,17 x 1,62 x 1,39.
body.scale = (CAR_LEN / dims[0], CAR_W / dims[1], CAR_H / dims[2])
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
ws = [body.matrix_world @ v.co for v in body.data.vertices]
mins = [min(w[i] for w in ws) for i in range(3)]
maxs = [max(w[i] for w in ws) for i in range(3)]
body.location.x -= (mins[0] + maxs[0]) / 2
body.location.y -= (mins[1] + maxs[1]) / 2
body.location.z -= mins[2]
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
assert all(abs(a - b) < 0.005 for a, b in zip(body.dimensions, (CAR_LEN, CAR_W, CAR_H))), list(body.dimensions)
body.select_set(False)
print("DIMS AFTER", list(body.dimensions))

# --- puvodni kola z meshe pryc (jen plochy uvnitr kola, jako v16) ---
centres = [(WHEEL_X[0], sy * WHEEL_Y_FRONT, WHEEL_Z) for sy in (1, -1)] + [(WHEEL_X[1], sy * WHEEL_Y_REAR, WHEEL_Z) for sy in (1, -1)]
bpy.context.view_layer.update()
# --- chranena vnejsi skorepina: prvni zasah paprsku zvenku se nikdy nemaze
PROTECTED = set()
for _sy in (1, -1):
    for _ix in range(209):
        _x = -2.08 + _ix * 0.02
        for _iz in range(68):
            _z = 0.02 + _iz * 0.02
            _hit, _loc, _n, _idx = body.ray_cast(Vector((_x, _sy * 1.5, _z)), Vector((0, -_sy, 0)))
            if _hit and not (-0.95 < _loc.x < 0.75 and abs(_loc.y) < 0.62 and _loc.z > 0.55):
                PROTECTED.add(_idx)
for _sx in (1, -1):
    for _iy in range(81):
        _y = -0.80 + _iy * 0.02
        for _iz in range(68):
            _z = 0.02 + _iz * 0.02
            _hit, _loc, _n, _idx = body.ray_cast(Vector((_sx * 3.0, _y, _z)), Vector((-_sx, 0, 0)))
            if _hit and not (-0.95 < _loc.x < 0.75 and abs(_loc.y) < 0.62 and _loc.z > 0.55):
                PROTECTED.add(_idx)
for _ix in range(209):
    _x = -2.08 + _ix * 0.02
    for _iy in range(81):
        _y = -0.80 + _iy * 0.02
        _hit, _loc, _n, _idx = body.ray_cast(Vector((_x, _y, 3.0)), Vector((0, 0, -1)))
        if _hit and not (-0.95 < _loc.x < 0.75 and abs(_loc.y) < 0.62 and 0.55 < _loc.z < 1.30):
            PROTECTED.add(_idx)
print("CHRANENA SKOREPINA PLOCH", len(PROTECTED), "z", len(body.data.polygons))
bm = bmesh.new()
bm.from_mesh(body.data)
bm.faces.ensure_lookup_table()
kill = []
for f in bm.faces:
    c = f.calc_center_median()
    for cx, cy, cz in centres:
        if abs(c.y) > 0.60 and c.z < 0.62 and math.hypot(c.x - cx, c.z - cz) < 0.305:
            kill.append(f)
            break
    else:
        # v34: puvodni teckovana zasterka z meshe pryc, jinak duplikuje
        # pridanou. Zona jen pod zadnim podbehem, plech nad z=0.30 zustava.
        if -1.74 < c.x < -1.44 and 0.46 < abs(c.y) < 0.74 and c.z < 0.30:
            kill.append(f)
print("STARA KOLA PLOCH PRYC", len(kill))
# Puvodni interier uvnitr meshe pryc, jinak duplikuje pridany interier.
# POZOR v31: maska "vnitrni-skorapina" z v30 (0.60<|y|<0.76) mazala
# vnejsi plech dveri a prahu -> velka cerna dira. Uz se nepouziva.
# Vsechny interierove masky jsou jen uvnitr kabiny (|y|<0.58) a navic
# se chrani vnejsi plech (viz guard nize).
masks = [
    ("volant", lambda c: 0.25 < c.x < 0.62 and 0.02 < c.y < 0.58 and 0.58 < c.z < 1.00),
    ("volant-venec", lambda c: 0.22 < c.x < 0.52 and 0.10 < math.hypot(c.y - STEER_Y, c.z - 0.85) < 0.25),
    ("predni-sedadla", lambda c: -0.48 < c.x < 0.46 and abs(c.y) < 0.58 and 0.30 < c.z < 0.96),
    ("tunel", lambda c: -0.25 < c.x < 0.52 and abs(c.y) < 0.20 and 0.28 < c.z < 0.58),
    ("zadni-lavice", lambda c: -1.08 < c.x < -0.42 and abs(c.y) < 0.58 and 0.33 < c.z < 0.92),
    ("palubka", lambda c: 0.50 < c.x < 0.82 and abs(c.y) < 0.58 and 0.52 < c.z < 0.94),
    ("zasterky", lambda c: -1.80 < c.x < -1.52 and abs(c.y) > 0.55 and c.z < 0.30),
    ("volant-oblouk", lambda c: 0.30 < c.x < 0.68 and 0.05 < c.y < 0.62 and 0.62 < c.z < 1.08),
]
for f in kill:
    f.tag = True
counts = {}
protected = 0
for f in bm.faces:
    if f.tag:
        continue
    c = f.calc_center_median()
    if f.index in PROTECTED:
        protected += 1
        continue
    # guard: vnejsi plech dveri/prahu/sloupku se nikdy nemaze
    if abs(c.y) > 0.58 and -1.15 < c.x < 0.80 and 0.20 < c.z < 1.00:
        protected += 1
        continue
    if f.normal.y * (1 if c.y > 0 else -1) > 0.65 and abs(c.y) > 0.52 and c.z < 1.00:
        protected += 1
        continue
    # vnitrni skorapina dveri (normala dovnitr) pryc, jinak je kazda
    # vypln jina; vnejsi plech ma normalu ven a chrani ho guard vyse
    if (0.56 < abs(c.y) < 0.72 and -0.88 < c.x < 0.68 and 0.42 < c.z < 0.97
            and f.normal.y * (1 if c.y > 0 else -1) < -0.25):
        f.tag = True; kill.append(f)
        counts["vnitrni-dvere"] = counts.get("vnitrni-dvere", 0) + 1
        continue
    # puvodni stropni skorapina: jen plochy s normalou dolu uvnitr kabiny
    if -0.85 < c.x < 0.50 and abs(c.y) < 0.58 and c.z > 1.16 and f.normal.z < -0.25:
        f.tag = True; kill.append(f)
        counts["strop-puvodni"] = counts.get("strop-puvodni", 0) + 1
        continue
    for mname, fn in masks:
        if fn(c):
            f.tag = True
            kill.append(f)
            counts[mname] = counts.get(mname, 0) + 1
            break
for mname, _fn in masks:
    print("PUVODNI INTERIER PRYC", mname, counts.get(mname, 0), flush=True)
print("CHRANNENY VNEJSI PLECH PLOCH", protected)
bmesh.ops.delete(bm, geom=kill, context="FACES")
bm.to_mesh(body.data)
bm.free()


# ================= V40 ZMENA ZAKLADU KAROSERIE =================
# Foto textura decimace2 pryc (skvrny), cisty azurovy lak podle fotky,
# custom split normaly pryc, corrective smooth + weighted normal.
for _m in body.data.materials:
    if _m and _m.use_nodes:
        for _n in _m.node_tree.nodes:
            if _n.type == "BSDF_PRINCIPLED":
                _bc = _n.inputs.get("Base Color")
                if _bc and any(l.from_node.type == "TEX_IMAGE" for l in _bc.links):
                    for _l in list(_bc.links):
                        _m.node_tree.links.remove(_l)
                    _bc.default_value = (0.003, 0.19, 0.38, 1.0)
                    _n.inputs["Roughness"].default_value = 0.45
                    _n.inputs["Metallic"].default_value = 0.0
                    set_inp(_n, ("Coat Weight", "Clearcoat"), 0.7)
                    set_inp(_n, ("Coat Roughness", "Clearcoat Roughness"), 0.06)
                    print("V40 CISTY LAK", _m.name)
try:
    body.data.free_normals_split()
    print("V40 CUSTOM NORMALY PRYC")
except Exception as _e:
    print("V40 CUSTOM NORMALY FAIL", _e)
for _p in body.data.polygons:
    _p.use_smooth = True
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
bpy.context.view_layer.objects.active = body
for _mname, _mtype, _props in (
        ("v40-corrective", "CORRECTIVE_SMOOTH",
         {"factor": 0.35, "iterations": 4, "scale": 1.0}),
        ("v40-weighted", "WEIGHTED_NORMAL",
         {"weight": 60, "thresh": 0.01})):
    try:
        _mod = body.modifiers.new(_mname, _mtype)
        for _k, _v in _props.items():
            setattr(_mod, _k, _v)
        bpy.ops.object.modifier_apply(modifier=_mod.name)
        print("V40 MODIFIER OK", _mname)
    except Exception as _e:
        print("V40 MODIFIER FAIL", _mname, _e)
body.select_set(False)

# ================= pomocne funkce =================
for _c in list(bpy.data.collections):
    if _c.name.startswith(("v17_exterier", "v17_interier")):
        bpy.data.collections.remove(_c)
COL_EXT = bpy.data.collections.new("v17_exterier")
COL_INT = bpy.data.collections.new("v17_interier")
bpy.context.scene.collection.children.link(COL_EXT)
bpy.context.scene.collection.children.link(COL_INT)


def link(obj, mat=None, interior=False):
    (COL_INT if interior else COL_EXT).objects.link(obj)
    if mat and obj.type == "MESH":
        obj.data.materials.append(mat)
    # kazdy dil pojmenovany a oddeleny; zona pro pozdejsi deformace
    obj["dil"] = obj.name
    obj["skupina"] = "interier" if interior else "exterier"
    _x = obj.location.x
    obj["deformacni_zona"] = ("predni" if _x > 0.8 else
                              "zadni" if _x < -0.8 else "stredni")
    return obj


def mesh_obj(name, verts, faces, mat, loc=(0, 0, 0), smooth=True,
             interior=False, recalc=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if recalc:
        b = bmesh.new()
        b.from_mesh(me)
        bmesh.ops.recalc_face_normals(b, faces=list(b.faces))
        b.to_mesh(me)
        b.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = loc
    return link(o, mat, interior)


def box(name, loc, size, mat, rot=(0, 0, 0), interior=False, bevel=0.0, subsurf=0):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    o.data.name = name
    o.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = o.modifiers.new("zaobleni", "BEVEL")
        mod.width = min(bevel, min(size) * 0.45)
        mod.segments = 4
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
        # v34: smooth by angle, jinak jsou zaoblene hrany fasetovane/blokove
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=0.7)
        except Exception:
            for p in o.data.polygons:
                p.use_smooth = True
    if subsurf > 0:
        # v36: tvarovany (ne blokovy) dil - subsurf po bevelu, hladke stineni
        mod = o.modifiers.new("tvarovani", "SUBSURF")
        mod.levels = subsurf
        mod.render_levels = subsurf
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
        for p_ in o.data.polygons:
            p_.use_smooth = True
    for c in list(o.users_collection):
        c.objects.unlink(o)
    return link(o, mat, interior)


def ellipsoid(name, loc, scale, mat, rot=(0, 0, 0), interior=False):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20,
                                         radius=1.0, location=loc,
                                         rotation=rot)
    o = bpy.context.object
    o.name = name
    o.data.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for p_ in o.data.polygons:
        p_.use_smooth = True
    for c in list(o.users_collection):
        c.objects.unlink(o)
    return link(o, mat, interior)


def cyl_between(name, p1, p2, radius, mat, interior=False, seg=16):
    p1, p2 = Vector(p1), Vector(p2)
    d = p2 - p1
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=seg, radius=radius, depth=d.length, location=(p1 + p2) / 2)
    o = bpy.context.object
    o.name = name
    o.data.name = name
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = d.to_track_quat("Z", "Y")
    for c in list(o.users_collection):
        c.objects.unlink(o)
    return link(o, mat, interior)


def lathe_y(name, profile, mat, loc, seg=96, smooth=True):
    """Rotacni teleso kolem osy Y (osa kola). profile = [(r, y), ...] uzavreny."""
    verts, faces = [], []
    for r, y in profile:
        for i in range(seg):
            t = 2 * math.pi * i / seg
            verts.append((r * math.cos(t), y, r * math.sin(t)))
    np_ = len(profile)
    for j in range(np_):
        j2 = (j + 1) % np_
        for i in range(seg):
            i2 = (i + 1) % seg
            faces.append((j * seg + i, j * seg + i2, j2 * seg + i2, j2 * seg + i))
    return mesh_obj(name, verts, faces, mat, loc, smooth=smooth)


def disc_y(name, r, mat, loc, seg=48, interior=False):
    verts = [(0, 0, 0)] + [(r * math.cos(2 * math.pi * i / seg), 0,
                             r * math.sin(2 * math.pi * i / seg))
                            for i in range(seg)]
    faces = [(0, 1 + (i + 1) % seg, 1 + i) for i in range(seg)]
    return mesh_obj(name, verts, faces, mat, loc, interior=interior, recalc=False)


def ring_y(name, r_in, r_out, mat, loc, seg=96):
    verts, faces = [], []
    for i in range(seg):
        t = 2 * math.pi * i / seg
        verts.append((r_out * math.cos(t), 0, r_out * math.sin(t)))
        verts.append((r_in * math.cos(t), 0, r_in * math.sin(t)))
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((2 * i, 2 * i + 1, 2 * j + 1, 2 * j))
    return mesh_obj(name, verts, faces, mat, loc, smooth=False, recalc=False)


def tube_arc(name, centre, radius, tube_r, a0, a1, mat, y, seg=48):
    """Trubka po oblouku v rovine XZ (lem podbehu). Uhel od osy +X."""
    verts, faces = [], []
    ring = 10
    for i in range(seg + 1):
        a = a0 + (a1 - a0) * i / seg
        cx = centre[0] + radius * math.cos(a)
        cz = centre[2] + radius * math.sin(a)
        for j in range(ring):
            b = 2 * math.pi * j / ring
            verts.append((cx + tube_r * math.cos(b) * math.cos(a),
                          y + tube_r * math.sin(b),
                          cz + tube_r * math.cos(b) * math.sin(a)))
    for i in range(seg):
        for j in range(ring):
            j2 = (j + 1) % ring
            faces.append((i * ring + j, i * ring + j2,
                          (i + 1) * ring + j2, (i + 1) * ring + j))
    return mesh_obj(name, verts, faces, mat)


# font s hackem (S) - systemovy, jinak vychozi Blender font
FONT = None
for fp in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    if os.path.exists(fp):
        try:
            FONT = bpy.data.fonts.load(fp)
            break
        except Exception:
            pass
print("FONT", FONT.name if FONT else "vychozi Blender (hacek overit na renderu)")


def text_mesh(name, text, size, mat, loc, rot=(0, 0, 0), extrude=0.002,
              interior=False):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = text
    cu.size = size
    cu.extrude = extrude
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    if FONT:
        cu.font = FONT
    o = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.convert(target="MESH")
    o = bpy.context.object
    o.name = name
    o.data.name = name
    for c in list(o.users_collection):
        c.objects.unlink(o)
    return link(o, mat, interior)


def tube_segments(name, segments, r, mat, interior=False):
    verts, faces = [], []
    seg = 8
    for p1, p2 in segments:
        p1, p2 = Vector(p1), Vector(p2)
        d = p2 - p1
        if d.length < 1e-6:
            continue
        q = d.to_track_quat("Z", "Y")
        base = len(verts)
        for pp in (p1, p2):
            for i in range(seg):
                t = 2 * math.pi * i / seg
                off = q @ Vector((r * math.cos(t), r * math.sin(t), 0))
                verts.append(tuple(pp + off))
        for i in range(seg):
            j = (i + 1) % seg
            faces.append((base + i, base + j, base + seg + j, base + seg + i))
    if faces:
        return mesh_obj(name, verts, faces, mat, smooth=False,
                        interior=interior, recalc=False)
    return None




def extrude_profile_y(name, profile_xz, y0, y1, mat, interior=False,
                      bevel=0.02):
    """Tvar z bocniho profilu (x,z) extrudovany pres sirku y0..y1.
    Zaklad interieru v40 misto kvadru."""
    n = len(profile_xz)
    verts = [(x, y0, z) for x, z in profile_xz] + \
            [(x, y1, z) for x, z in profile_xz]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    o = mesh_obj(name, verts, faces, mat, smooth=True, interior=interior)
    if bevel > 0:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        mod = o.modifiers.new("zaobleni-profilu", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception as e:
            print("PROFIL BEVEL FAIL", name, e)
        for p_ in o.data.polygons:
            p_.use_smooth = True
        o.select_set(False)
    return o


bpy.context.view_layer.update()
# ================= RAYCAST USAZENI DILU NA POVRCH =================
# Dily/skla se neusazuji odhadem souradnic: povrch karoserie se meri
# raycastem na skutecny mesh (body je v pocatku, transformace aplikovane).
def surface_y(x, z, sy):
    """y vnejsiho povrchu na strane sy v bode (x,z), nebo None."""
    hit, loc, _n, _i = body.ray_cast(Vector((x, sy * 1.5, z)),
                                     Vector((0, -sy, 0)))
    if hit and sy * loc.y > 0.45:
        return loc.y
    return None


def surface_x(y, z, sx):
    """x povrchu cele/zadi (sx=+1 cele, -1 zad) v bode (y,z), nebo None."""
    hit, loc, _n, _i = body.ray_cast(Vector((sx * 3.0, y, z)),
                                     Vector((-sx, 0, 0)))
    if hit and sx * loc.x > 1.2:
        return loc.x
    return None


def side_y(x, z, sy, fallback, inset=0.018):
    """y pro dil/sklo u boku: raycast pod/ nad otvorem, jinak fallback."""
    for zz in (z, 0.90, 0.86, 1.30, 0.70):
        y = surface_y(x, zz, sy)
        if y is not None:
            return y - sy * inset
    return sy * fallback


print("RAYCAST BOK L", surface_y(0.0, 0.70, 1), "P", surface_y(0.0, 0.70, -1))
print("RAYCAST CELO", surface_x(0.0, 0.60, 1), "ZAD", surface_x(0.0, 0.60, -1))

# ================= KOLA =================
def cream_ring_with_holes(name, loc, side):
    """Kremovy prstenec 0,124-0,190 s 10 skutecnymi vetracimi otvory
    (polarni mrizka, plochy v otvorech chybi, za nimi tmava dutina disku)."""
    rows = [(0.124, -0.006), (0.150, -0.002), (0.175, 0.001), (0.190, 0.002)]  # presne v28
    seg = 360
    verts = []
    for r, dy in rows:
        for i in range(seg):
            t = 2 * math.pi * i / seg
            verts.append((r * math.cos(t), side * dy, r * math.sin(t)))
    faces = []
    n_holes = 10
    for j in range(len(rows) - 1):
        rc = (rows[j][0] + rows[j + 1][0]) / 2
        for i in range(seg):
            tc = 2 * math.pi * (i + 0.5) / seg
            # podle zavazne fotky je kremovy prstenec plny, bez otvoru
            pass
            i2 = (i + 1) % seg
            a, b = j * seg + i, j * seg + i2
            c, d2 = (j + 1) * seg + i2, (j + 1) * seg + i
            faces.append((a, b, c, d2) if side > 0 else (a, d2, c, b))
    return mesh_obj(name, verts, faces, CREAM, loc, smooth=False, recalc=False)


def tread_mesh(name, loc):
    """Dezen jako geometrie: 48 bloku x 3 rady, stredni rada posunuta."""
    verts, faces = [], []
    n = 96
    for k in range(n):
        for row, yoff in enumerate((-0.048, 0.0, 0.048)):
            t = 2 * math.pi * (k + (0.5 if row == 1 else 0.0)) / n
            # blok: tangencialne 0,030, radialne 0,006, sirka 0,040
            ht, hr, hw = 0.0095, 0.001, 0.021
            r0 = TYRE_R - 0.001
            base = len(verts)
            for dr in (-hr, hr):
                for dy in (-hw, hw):
                    for dt in (-ht, ht):
                        a = t + dt / TYRE_R
                        r = r0 + dr
                        verts.append((r * math.cos(a), yoff + dy,
                                      r * math.sin(a)))
            faces += [(base + 0, base + 1, base + 3, base + 2),
                      (base + 4, base + 6, base + 7, base + 5),
                      (base + 0, base + 4, base + 5, base + 1),
                      (base + 2, base + 3, base + 7, base + 6),
                      (base + 0, base + 2, base + 6, base + 4),
                      (base + 1, base + 5, base + 7, base + 3)]
    return mesh_obj(name, verts, faces, RUBBER, loc, smooth=False)


def build_wheel(tag, cx, cy, cz):
    side = 1 if cy > 0 else -1
    outer = cy + side * (TYRE_W / 2)     # vnejsi bocnice licuje s karoserii
    hw = TYRE_W / 2
    # pneumatika: lathe profil - ploche celo, zaoblene rameno, vyduta bocnice
    prof = [(0.178, -hw + 0.012), (0.205, -hw), (0.255, -hw),
            (0.292, -hw + 0.010), (0.302, -0.045), (TYRE_R, -0.020),
            (TYRE_R, 0.020), (0.302, 0.045), (0.292, hw - 0.010),
            (0.255, hw), (0.205, hw), (0.178, hw - 0.012),
            (0.172, 0.0)]
    if side < 0:
        prof = [(r, -y) for r, y in reversed(prof)]
    lathe_y("v17_kolo-%s-pneu" % tag, prof, RUBBER, (cx, cy, cz), seg=96)
    tread_mesh("v17_kolo-%s-dezen" % tag, (cx, cy, cz))
    # bocni zebro + tenky cerny prouzek u kremoveho prstence
    ring_y("v17_kolo-%s-prouzek" % tag, 0.174, 0.180, DARK,
           (cx, outer + side * 0.002, cz))
    ring_y("v17_kolo-%s-zebro" % tag, 0.232, 0.238, TREAD,
           (cx, outer + side * 0.005, cz))
    # napis na pneu (nahore na bocnici, tecne)
    text_mesh("v17_kolo-%s-napis-pneu" % tag, "155 R 14", 0.020, TREAD,
              (cx, outer + side * 0.006, cz + 0.245),
              rot=(math.pi / 2, 0, math.pi if side > 0 else 0), extrude=0.001)
    # disk: miskovy profil, tmava dutina za otvory kremoveho prstence
    dprof = [(0.0, -0.030), (0.10, -0.030), (0.150, -0.018), (RIM_R, -0.006),
             (RIM_R, 0.004), (0.150, -0.004), (0.10, -0.016), (0.0, -0.016)]
    if side < 0:
        dprof = [(r, -y) for r, y in reversed(dprof)]
    lathe_y("v17_kolo-%s-disk" % tag, dprof, CAVITY,
            (cx, outer - side * 0.028, cz), seg=72)
    cream_ring_with_holes("v17_kolo-%s-kremovy-prstenec" % tag,
                          (cx, outer + side * 0.0015, cz), side)
    ring_y("v17_kolo-%s-chromovy-lem" % tag, 0.192, 0.198, DARK,
           (cx, outer + side * 0.003, cz))
    tube_arc("v17_lem-podbehu-%s" % tag, (cx, cy, cz), 0.338, 0.009,
             math.radians(8), math.radians(172), LAK, side * 0.748)
    # poklice prumer 0,200 s prolisy: koncentricke lisovane drazky v profilu
    # V33: zadny bod profilu nesmi presahnout HUBCAP_R=0,100. Ve v32 byl
    # bod 0,108, takze skutecny prumer vysel 0,216 a assert skript shodil.
    # polomery jako zlomky HUBCAP_R (proporce puvodniho profilu), aby
    # se chyba pri zmene prumeru neopakovala
    hp = [(0.0, 0.028), (0.30 * HUBCAP_R, 0.027),
          (0.55 * HUBCAP_R, 0.023), (0.75 * HUBCAP_R, 0.016),
          (0.90 * HUBCAP_R, 0.007), (HUBCAP_R, 0.0),
          (HUBCAP_R, -0.006), (0.0, -0.006)]
    assert max(r for r, _y in hp) == HUBCAP_R, "profil poklice presahuje HUBCAP_R"
    if side < 0:
        hp = [(r, -y) for r, y in reversed(hp)]
    lathe_y("v17_kolo-%s-poklice" % tag, hp, CHROME,
            (cx, outer - side * 0.020, cz), seg=96)
    # v40 chrom zaklad: tmavy odrazovy pruh + jasny srpek jako geometrie
    # na kopuli poklice (podle fotky), funguje v kazdem prostredi
    for _bname, _z0, _z1, _bmat in (
            ("odrazovy-pruh", -0.028, 0.012,
             make_mat("chrom-tmavy-odraz", (0.03, 0.03, 0.035), 0.15, 0.9)),
            ("jasny-srpek", 0.030, 0.062,
             make_mat("chrom-jasny-odraz", (0.98, 0.98, 0.98), 0.05, 1.0))):
        _bv, _bf = [], []
        _nx = 25
        for _iz in range(5):
            _zz = _z0 + (_z1 - _z0) * _iz / 4
            for _ix in range(_nx):
                _xx = -0.088 + 0.176 * _ix / (_nx - 1)
                _rr = math.hypot(_xx, _zz)
                _dome = 0.028 * max(0.0, 1.0 - (_rr / HUBCAP_R) ** 2) ** 0.6
                _bv.append((cx + _xx, outer - side * 0.020
                            + side * (_dome + 0.0015), cz + _zz))
        for _iz in range(4):
            for _ix in range(_nx - 1):
                _a = _iz * _nx + _ix
                _bf.append((_a, _a + 1, _a + _nx + 1, _a + _nx)
                           if side > 0 else (_a, _a + _nx, _a + _nx + 1, _a + 1))
        mesh_obj("v17_kolo-%s-%s" % (tag, _bname), _bv, _bf, _bmat,
                 smooth=True, recalc=False)
    # znak prumer 0,050: tmavy stred, chromovy krouzek a sipka (zjednodusene)
    disc_y("v17_kolo-%s-znak" % tag, EMBLEM_R, make_mat("znak-modry", (0.02, 0.10, 0.35), 0.25),
           (cx, outer + side * 0.0095, cz), seg=40)
    ring_y("v17_kolo-%s-znak-krouzek" % tag, EMBLEM_R * 0.80, EMBLEM_R,
           CHROME, (cx, outer + side * 0.0105, cz), seg=40)
    box("v17_kolo-%s-znak-sipka" % tag,
        (cx + 0.005, outer + side * 0.0115, cz),
        (0.036, 0.003, 0.010), CHROME)
    box("v17_kolo-%s-znak-kridlo" % tag,
        (cx - 0.013, outer + side * 0.010, cz + 0.008),
        (0.016, 0.002, 0.006), CHROME, rot=(0, math.radians(35), 0))


for tag, (cx, cy, cz) in zip(("PL", "PP", "ZL", "ZP"),
                             [(WHEEL_X[0], WHEEL_Y_FRONT, WHEEL_Z),
                              (WHEEL_X[0], -WHEEL_Y_FRONT, WHEEL_Z),
                              (WHEEL_X[1], WHEEL_Y_REAR, WHEEL_Z),
                              (WHEEL_X[1], -WHEEL_Y_REAR, WHEEL_Z)]):
    build_wheel(tag, cx, cy, cz)

# ================= EXTERIER - drobnosti =================
# Puvodni blinkry, zadni svetla, zasterky a znak sloupku uz v meshi jsou; nepridavat duplicity.
# SPZ vzadu: cerna tabulka 0,44 x 0,11, bile pismo "MB 1000", chromovy ramecek
_spz_x = surface_x(0.0, 0.60, -1)
if _spz_x is None:
    _spz_x = min((v.co.x for v in body.data.vertices if abs(v.co.y) < 0.25 and 0.58 < v.co.z < 0.71), default=-2.03)
print("SPZ POVRCH X", _spz_x)
box("v17_spz-ramecek", (_spz_x - 0.004, 0, 0.60), (0.008, 0.36, 0.12), CHROME,
    bevel=0.008)
box("v17_spz", (_spz_x - 0.009, 0, 0.60), (0.006, 0.34, 0.105), PLATE, bevel=0.006)
text_mesh("v17_spz-text", "MB 1000", 0.055, WHITE, (_spz_x - 0.014, 0, 0.60),
          rot=(math.pi / 2, 0, -math.pi / 2), extrude=0.0015)

# Puvodni napis, znak a sterace uz v meshi jsou; nepridavat duplicity.
# jedno vnejsi zrcatko cele venku (ridicova strana): nozka + hlava + sklo
sy = MIRROR_SIDE
cyl_between("v17_zrcatko-nozka", (0.62, sy * 0.72, 0.95),
            (0.60, sy * 0.80, 1.00), 0.007, CHROME)
ellipsoid("v17_zrcatko-hlava", (0.60, sy * 0.845, 1.025),
          (0.024, 0.075, 0.046), CHROME)
ellipsoid("v17_zrcatko-sklo", (0.584, sy * 0.845, 1.025),
          (0.008, 0.056, 0.032), MIRRORGLASS)


# --- zadni svetla jako geometrie pres puvodni tmave desky ---
for _tag, _sy in (("L", 1), ("P", -1)):
    _rx = surface_x(_sy * 0.63, 0.68, -1)
    if _rx is None:
        _rx = -2.02
    print("ZADNI SVETLO", _tag, "POVRCH X", _rx)
    box("v17_zadni-svetlo-%s-ramecek" % _tag, (_rx - 0.006, _sy * 0.63, 0.67),
        (0.016, 0.095, 0.210), CHROME, bevel=0.012)
    ellipsoid("v17_zadni-svetlo-%s-cervene" % _tag,
              (_rx - 0.012, _sy * 0.63, 0.715), (0.018, 0.040, 0.056), REDLENS)
    ellipsoid("v17_zadni-svetlo-%s-oranzove" % _tag,
              (_rx - 0.012, _sy * 0.63, 0.615), (0.018, 0.040, 0.036), ORANGELENS)
    for _ri in range(3):
        box("v17_zadni-svetlo-%s-zebro-%d" % (_tag, _ri),
            (_rx - 0.028, _sy * 0.63, 0.685 + _ri * 0.032),
            (0.008, 0.068, 0.008), REDLENS, bevel=0.002)
    # predni blinkr: oranzova cocka u cela + chromovy sip dozadu po boku,
    # y mereno raycastem, celek nepresahuje celo auta
    _by = side_y(1.86, 0.53, _sy, 0.72, inset=-0.002)
    print("BLINKR", _tag, "POVRCH Y", _by)
    ellipsoid("v17_blinkr-%s-sip" % _tag, (1.70, _by + _sy * 0.004, 0.53),
              (0.170, 0.006, 0.011), CHROME)
    ellipsoid("v17_blinkr-%s" % _tag, (1.85, _by + _sy * 0.002, 0.53),
              (0.085, 0.014, 0.022), ORANGELENS)
    disc_y("v17_odrazka-%s" % _tag, 0.0275, REDLENS,
           (0, 0, 0), seg=32).location = (_rx - 0.010, _sy * 0.63, 0.505)
    bpy.data.objects["v17_odrazka-%s" % _tag].rotation_euler = (0, 0, math.pi / 2)
    # mala zasterka za zadnim kolem
    _mf_v, _mf_f = [], []
    for _iz in range(6):
        _zz = 0.050 + _iz * 0.040
        _ww = 0.080 - _iz * 0.002
        for _iy in range(5):
            _yy = _sy * 0.62 + (_iy - 2) / 2 * _ww
            _xx = -1.46 - 0.004 * math.sin(_iz / 5 * math.pi) \
                - 0.010 * ((_iy - 2) / 2) ** 2
            _mf_v.append((_xx, _yy, _zz))
    for _iz in range(5):
        for _iy in range(4):
            _a = _iz * 5 + _iy
            _mf_f.append((_a, _a + 1, _a + 6, _a + 5))
    mesh_obj("v17_zasterka-%s" % _tag, _mf_v, _mf_f, RUBBER,
             smooth=True, recalc=False)
    disc_y("v17_znak-sloupku-%s" % _tag, 0.018, CHROME,
           (-0.88, _sy * 0.665, 1.02), seg=32)
    # zadna zaplata pres lamely: ve v29 delala sedy prouzek

# --- napis SKODA s hackem pres zkomoleny puvodni na masce ---
_nx = surface_x(0.0, 0.605, 1)
if _nx is None:
    _nx = max((v.co.x for v in body.data.vertices if abs(v.co.y) < 0.30 and 0.55 < v.co.z < 0.72), default=2.02)
print("NAPIS POVRCH X", _nx)
# v34: ram kopiruje zakriveni cela - kazdy bod se meri raycastem na panel
# a lezi 4 mm pred nim v jeho rovine. Obdelnik v konstantnim x (v33)
# stal pred zakrivenym panelem jako klec.
def _front_pt(y, z):
    x = surface_x(y, z, 1)
    if x is None:
        x = _nx - 0.10 * (y / 0.5) ** 2
    return (x + 0.004, y, z)


_ram_pts = []
for _i in range(21):            # horni hrana
    _ram_pts.append(_front_pt(-0.48 + _i * 0.048, 0.690))
for _i in range(1, 6):          # pravy bok dolu
    _ram_pts.append(_front_pt(0.48, 0.690 - _i * 0.034))
for _i in range(1, 21):         # dolni hrana
    _ram_pts.append(_front_pt(0.48 - _i * 0.048, 0.520))
for _i in range(1, 5):          # levy bok nahoru
    _ram_pts.append(_front_pt(-0.48, 0.520 + _i * 0.034))
_ram_segs = [(_ram_pts[_i], _ram_pts[(_i + 1) % len(_ram_pts)])
             for _i in range(len(_ram_pts))]
tube_segments("v17_celni-ram", _ram_segs, 0.0055, CHROME)
text_mesh("v17_napis-skoda", "Š K O D A", 0.098, CHROME, (_nx + 0.008, 0, 0.632),
          rot=(math.pi / 2, 0, math.pi / 2), extrude=0.0025)
_sip_pts = [_front_pt(-0.30 + _i * 0.05, 0.590) for _i in range(13)]
tube_segments("v17_napis-sip",
              [(_sip_pts[_i], _sip_pts[_i + 1]) for _i in range(12)],
              0.0035, CHROME)
# znak pod napisem: chromovy krouzek + tmavy stred
bpy.ops.mesh.primitive_torus_add(major_radius=0.028, minor_radius=0.006,
    major_segments=40, minor_segments=10, location=(_nx + 0.010, 0, 0.555),
    rotation=(0, math.pi / 2, 0))
_zn = bpy.context.object
_zn.name = "v17_znak-celni-krouzek"
for _c in list(_zn.users_collection):
    _c.objects.unlink(_zn)
link(_zn, CHROME)
box("v17_znak-celni-stred", (_nx + 0.008, 0, 0.555), (0.006, 0.042, 0.042),
    make_mat("znak-modry-celni", (0.02, 0.10, 0.35), 0.25), bevel=0.012)
# svetlomety: chromovy krouzek + cocka podle fotky
for _tag, _sy in (("L", 1), ("P", -1)):
    _hx = surface_x(_sy * 0.60, 0.70, 1)
    if _hx is None:
        _hx = 1.98
    print("SVETLOMET", _tag, "POVRCH X", _hx)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.077, minor_radius=0.013,  # vnejsi prumer 0,180 dle prodejcu dilu
        major_segments=48, minor_segments=12, location=(_hx + 0.004, _sy * 0.60, 0.70),
        rotation=(0, math.pi / 2, 0))
    _hr = bpy.context.object
    _hr.name = "v17_svetlomet-%s-krouzek" % _tag
    for _c in list(_hr.users_collection):
        _c.objects.unlink(_hr)
    link(_hr, CHROME)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=0.074,
        location=(_hx - 0.018, _sy * 0.60, 0.70))
    _hl = bpy.context.object
    _hl.name = "v17_svetlomet-%s-cocka" % _tag
    _hl.scale = (0.45, 1.0, 1.0)
    for _c in list(_hl.users_collection):
        _c.objects.unlink(_hl)
    link(_hl, make_mat("cocka-svetlometu", (0.85, 0.88, 0.86), 0.12))

# --- sterace na celnim skle ---
for _tag, _y0 in (("L", 0.28), ("P", -0.28)):
    cyl_between("v17_sterac-%s-rameno" % _tag, (0.74, _y0, 0.95),
                (0.72, _y0 + 0.05, 0.97), 0.0022, DARK)
    box("v17_sterac-%s-list" % _tag, (0.715, _y0 + 0.02, 0.972),
        (0.008, 0.34, 0.012), DARK, rot=(0, math.radians(-18), 0), bevel=0.003)

# --- skla ze skutecnych otvoru: raycast scan otvoru, zadne desky ---
# Mrizka pres oblast okna; bod je v otvoru, kdyz paprsek zvenku nezasahne
# plech/sloupek v rovine okna, ale projde dovnitr kabiny. Quady jen
# uvnitr otvoru, tesneni trubkami po hranicnich hranach mrizky.
def glass_from_scan(name, grid_pts, inside):
    """grid_pts[i][j] = bod mrizky; inside[i][j] = bod v otvoru.

    v34: bunky skla = nejvetsi souvisla slozka + vyplnene diry, odlehle
    vybezky pryc. Tesneni je PLOCHY PASEK v rovine skla (ven z hranice
    skla o 20 mm), ne trubky po hranach mrizky - ty ve v33 couhaly
    klikate pres sloupky a strechu.
    """
    ni, nj = len(grid_pts), len(grid_pts[0])
    cells = set()
    for i in range(ni - 1):
        for j in range(nj - 1):
            if (inside[i][j] and inside[i + 1][j]
                    and inside[i + 1][j + 1] and inside[i][j + 1]):
                cells.add((i, j))
    if len(cells) < 6:
        print("SKLO SCAN MALO BUNEK", name, len(cells), "- sklo se nepridava")
        return None
    # nejvetsi souvisla slozka (4-sousedstvi)
    seen, best = set(), set()
    for seed in cells:
        if seed in seen:
            continue
        stack, comp = [seed], set()
        while stack:
            c = stack.pop()
            if c in comp or c not in cells:
                continue
            comp.add(c)
            stack += [(c[0] + 1, c[1]), (c[0] - 1, c[1]),
                      (c[0], c[1] + 1), (c[0], c[1] - 1)]
        seen |= comp
        if len(comp) > len(best):
            best = comp
    cells = best
    # vyplnit diry uvnitr (paprsek prosel protilehlym oknem ven)
    outside, stack = set(), [(0, 0), (ni - 2, 0), (0, nj - 2), (ni - 2, nj - 2)]
    while stack:
        c = stack.pop()
        if c in outside or c in cells:
            continue
        if not (0 <= c[0] < ni - 1 and 0 <= c[1] < nj - 1):
            continue
        outside.add(c)
        stack += [(c[0] + 1, c[1]), (c[0] - 1, c[1]),
                  (c[0], c[1] + 1), (c[0], c[1] - 1)]
    for i in range(ni - 1):
        for j in range(nj - 1):
            if (i, j) not in outside:
                cells.add((i, j))
    # odlehle vybezky pryc: bunka s mene nez 2 sousedy neni soucast otvoru
    for _ in range(3):
        cells = {c for c in cells
                 if sum((c[0] + di, c[1] + dj) in cells
                        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 2}
    if len(cells) < 6:
        print("SKLO SCAN PO CISTENI MALO", name, len(cells))
        return None
    # v40 ZAKLAD SKEL: hladka kontura otvoru (Chaikin) + triangulace,
    # zadne schodovite quady scanu. Tesneni trubka po konture, chrom ram.
    def gpt(i, j):
        i = min(max(i, 0), ni - 1)
        j = min(max(j, 0), nj - 1)
        return Vector(grid_pts[i][j])
    _edges = {}
    for (i, j) in cells:
        for (di, dj), (a, b) in (
                ((0, -1), ((i, j), (i + 1, j))),
                ((0, 1), ((i + 1, j + 1), (i, j + 1))),
                ((-1, 0), ((i, j + 1), (i, j))),
                ((1, 0), ((i + 1, j), (i + 1, j + 1)))):
            if (i + di, j + dj) not in cells:
                _edges.setdefault(a, []).append(b)
    _loop = []
    for _start in list(_edges):
        _cand, _cur, _prev = [], _start, None
        for _ in range(len(_edges) + 2):
            _cand.append(_cur)
            _nxt = [n for n in _edges.get(_cur, []) if n != _prev]
            if not _nxt:
                break
            _prev, _cur = _cur, _nxt[0]
            if _cur == _start:
                if len(_cand) > len(_loop):
                    _loop = _cand
                break
    if len(_loop) < 8:
        print("SKLO KONTOURA MALA", name, len(_loop))
        return None
    _pts = [gpt(*q) for q in _loop]
    # zredit na max ~140 bodu, pak Chaikin 3x = hladka kontura bez schodu
    if len(_pts) > 140:
        _step = len(_pts) / 140.0
        _pts = [_pts[int(k * _step)] for k in range(140)]
    for _ in range(3):
        _np = []
        for _i in range(len(_pts)):
            _p0, _p1 = _pts[_i], _pts[(_i + 1) % len(_pts)]
            _np.append(_p0 * 0.75 + _p1 * 0.25)
            _np.append(_p0 * 0.25 + _p1 * 0.75)
        _pts = _np
    if len(_pts) > 320:
        _step = len(_pts) / 320.0
        _pts = [_pts[int(k * _step)] for k in range(320)]
    _cen = sum(_pts, Vector()) / len(_pts)
    # sklo mirne dovnitr od kontury, triangulace kontury
    _gpts = [_cen + (_q - _cen) * 0.985 for _q in _pts]
    faces = []
    try:
        from mathutils.geometry import tessellate_polygon
        _tris = tessellate_polygon([_gpts])
        faces = [tuple(t) for t in _tris if len(t) == 3]
    except Exception as _e:
        print("SKLO TESSELATE FAIL", name, _e)
    if not faces:
        _verts = [tuple(_cen)] + [tuple(_q) for _q in _gpts]
        faces = [(0, 1 + (_i + 1) % len(_gpts), 1 + _i)
                 for _i in range(len(_gpts))]
        mesh_obj(name, _verts, faces, GLASS, smooth=True, recalc=False)
    else:
        mesh_obj(name, [tuple(_q) for _q in _gpts], faces, GLASS,
                 smooth=True, recalc=False)
    print("SKLO KONTOURA", name, "bodu", len(_pts), "ploch", len(faces))
    _segs = [(_pts[_i], _pts[(_i + 1) % len(_pts)])
             for _i in range(len(_pts))]
    tube_segments(name + "-tesneni", _segs, 0.004, SEAL)
    _cpts = [_cen + (_q - _cen) * 1.035 for _q in _pts]
    _csegs = [(_cpts[_i], _cpts[(_i + 1) % len(_cpts)])
              for _i in range(len(_cpts))]
    tube_segments(name + "-chrom-ram", _csegs, 0.0032, CHROME)
    return faces


def side_window(name, sy, x0, x1):
    step = 0.0075
    xs = [x0 + i * step for i in range(int((x1 - x0) / step) + 1)]
    zs = [0.94 + j * step for j in range(int((1.29 - 0.94) / step) + 1)]
    grid, inside = [], []
    for x in xs:
        # silueta sloupce: nejvyssi plech v tomto x (strecha/ram okna)
        plech_top = 0.94
        for zz in [0.94 + k * 0.01 for k in range(41)]:
            h2, l2, _n2, _i2 = body.ray_cast(Vector((x, sy * 1.5, zz)),
                                             Vector((0, -sy, 0)))
            if h2 and sy * l2.y > 0.55:
                plech_top = zz
        grow, irow = [], []
        for z in zs:
            hit, loc, _n, _i = body.ray_cast(Vector((x, sy * 1.5, z)),
                                             Vector((0, -sy, 0)))
            # v35: paprsek bocnim oknem projde protilehlym oknem ven bez
            # zasahu (v34 proto bocni skla chybela), ale no-hit mimo
            # siluetu sloupce otvor neni (v33 klikate trubky). Otvor =
            # (no-hit nebo zasah az v kabine) A uvnitr siluety sloupce.
            is_open = ((not hit) or (sy * loc.y < 0.50)) \
                and 0.965 < z < plech_top - 0.005
            y = sy * (0.625 - max(0.0, z - 1.08) * 0.28)
            grow.append((x, y, z))
            irow.append(is_open)
        grid.append(grow)
        inside.append(irow)
    return glass_from_scan(name, grid, inside)


def sloped_window(name, sx, x_base, slope):
    """Celni (sx=1) / zadni (sx=-1) sklo: rovina x = x_base + slope*(z-0.95),
    zakriveni pres sirku; scan paprskem kolmo na rovinu."""
    step = 0.006
    ys = [-0.62 + i * step for i in range(int(1.24 / step) + 1)]
    zs = [0.94 + j * step for j in range(int((1.29 - 0.94) / step) + 1)]
    normal = Vector((sx, 0, -slope * sx)).normalized()
    grid, inside = [], []
    for y in ys:
        grow, irow = [], []
        for z in zs:
            x = x_base + slope * (z - 0.95) - sx * 0.055 * (y / 0.62) ** 2
            pt = Vector((x, y, z))
            hit, loc, _n, _i = body.ray_cast(pt + normal * 1.2, -normal)
            # v34: jako u bocnich - bez zasahu neni otvor (mimo siluetu)
            is_open = hit and ((loc - pt).dot(normal) < -0.05)
            grow.append(tuple(pt - normal * 0.008))
            irow.append(is_open)
        grid.append(grow)
        inside.append(irow)
    return glass_from_scan(name, grid, inside)


sloped_window("v17_sklo-celni", 1, 0.80, -0.82)
sloped_window("v17_sklo-zadni", -1, -1.14, 0.72)
for _tag, _sy in (("L", 1), ("P", -1)):
    side_window("v17_sklo-predni-%s" % _tag, _sy, -0.02, 0.56)
    side_window("v17_sklo-zadni-%s" % _tag, _sy, -0.84, -0.10)
    # vetraci deleni: tenky plochy sloupek v rovine skla, ne tycka
    box("v17_sloupek-vetraci-%s" % _tag,
        (0.37, _sy * 0.606, 1.11), (0.008, 0.006, 0.30), SEAL,
        rot=(0, math.radians(-10), 0), bevel=0.003)
    box("v17_sloupek-b-%s" % _tag,
        (-0.06, _sy * 0.608, 1.11), (0.014, 0.007, 0.31), SEAL, bevel=0.003)

# ================= INTERIER (samostatne pojmenovane dily) =================
I = True  # interior=True
# koberec + stredovy tunel + zebrovani
box("v17_int_koberec", (-0.05, 0, 0.295), (1.85, 1.24, 0.03), CARPET,
    interior=I, bevel=0.01)
box("v17_int_tunel", (0.15, 0, 0.345), (1.15, 0.24, 0.09), CARPET,
    interior=I, bevel=0.03)
for i in range(9):
    box("v17_int_koberec-zebro-%d" % i, (-0.75 + i * 0.18, 0, 0.312),
        (0.02, 1.20, 0.006), DARK, interior=I)
# strop a zadni plato
for _i, (_y, _z, _r) in enumerate(((-0.28, 1.305, 0.26), (0.0, 1.34, 0.0), (0.28, 1.305, -0.26))):
    box("v17_int_strop-%d" % _i, (-0.15, _y, _z), (0.85, 0.30, 0.010),
        HEADLINER, rot=(_r, 0, 0), interior=I, bevel=0.008)
box("v17_int_zadni-plato", (-1.02, 0, 0.86), (0.14, 1.08, 0.025), DOORCARD,
    interior=I, bevel=0.01)


def seat(tag, y, x=0.02, width=0.56):
    # v40: sedadlo z bocniho profilu (sedak+operadlo jeden tvar), ne kvadry
    prof = [(x + 0.27, 0.40), (x + 0.29, 0.48), (x + 0.20, 0.53),
            (x - 0.05, 0.54), (x - 0.20, 0.56), (x - 0.26, 0.72),
            (x - 0.30, 0.88), (x - 0.36, 0.90), (x - 0.40, 0.72),
            (x - 0.38, 0.50), (x - 0.30, 0.38), (x + 0.10, 0.36)]
    extrude_profile_y("v17_int_sedadlo-%s" % tag, prof,
                      y - width / 2, y + width / 2, VINYL,
                      interior=I, bevel=0.035)
    for i, dy in enumerate((-0.16, -0.08, 0.0, 0.08, 0.16)):
        if abs(dy) < width / 2 - 0.04:
            box("v17_int_sedadlo-%s-svy-%d" % (tag, i), (x + 0.02, y + dy, 0.545),
                (0.42, 0.010, 0.005), VINYL_D, interior=I)
            box("v17_int_sedadlo-%s-operadlo-svy-%d" % (tag, i),
                (x - 0.245, y + dy, 0.72), (0.010, 0.010, 0.30),
                VINYL_D, rot=(0, math.radians(10), 0), interior=I)
    box("v17_int_sedadlo-%s-podstavec" % tag, (x, y, 0.345),
        (0.40, width - 0.14, 0.07), DARK, interior=I)


seat("predni-L", 0.34, width=0.52)
seat("predni-P", -0.34, width=0.52)
# zadni lavice
extrude_profile_y("v17_int_sedadlo-zadni",
                  [(-0.43, 0.42), (-0.42, 0.52), (-0.60, 0.55),
                   (-0.82, 0.57), (-0.92, 0.74), (-0.96, 0.88),
                   (-1.02, 0.88), (-1.04, 0.60), (-0.98, 0.40),
                   (-0.65, 0.38)],
                  -0.59, 0.59, VINYL, interior=I, bevel=0.035)
# bezpecnostni pasy prednich sedadel (popruh + spona)
for tag, y in (("L", 0.34), ("P", -0.34)):
    box("v17_int_pas-%s" % tag, (-0.24, y + (0.24 if y > 0 else -0.24), 0.62),
        (0.05, 0.012, 0.34), DARK, interior=I)
    box("v17_int_pas-%s-spona" % tag, (-0.05, y - 0.28 if y > 0 else y + 0.28, 0.52),
        (0.07, 0.03, 0.09), CHROME, interior=I, bevel=0.008)

# palubka: horni polstrovani, svetly panel, schranka, budiky pred ridicem
extrude_profile_y("v17_int_palubka-horni",
                  [(0.44, 0.88), (0.50, 0.95), (0.64, 0.96),
                   (0.68, 0.90), (0.62, 0.86), (0.46, 0.85)],
                  -0.59, 0.59, DASH_TOP, interior=I, bevel=0.03)
extrude_profile_y("v17_int_palubka-panel",
                  [(0.44, 0.72), (0.46, 0.86), (0.60, 0.87),
                   (0.62, 0.74), (0.56, 0.70), (0.46, 0.70)],
                  -0.59, 0.59, DASH_LOW, interior=I, bevel=0.025)
extrude_profile_y("v17_int_palubka-spodni",
                  [(0.45, 0.62), (0.47, 0.72), (0.58, 0.72),
                   (0.58, 0.62), (0.50, 0.60)],
                  -0.59, 0.59, DASH_TOP, interior=I, bevel=0.02)
box("v17_int_prepazka", (0.66, 0, 0.52), (0.04, 1.30, 0.42), CARPET,
    interior=I, bevel=0.01)
box("v17_int_schranka", (0.488, -0.36, 0.83), (0.008, 0.48, 0.15), DASH_LOW,
    interior=I, bevel=0.02, subsurf=2)
ellipsoid("v17_int_schranka-knoflik", (0.442, -0.36, 0.86),
          (0.012, 0.016, 0.016), BAKELITE, interior=I)
cyl_between("v17_int_schranka-klika", (0.45, -0.36, 0.86),
            (0.45, -0.29, 0.86), 0.008, BAKELITE, interior=I)
box("v17_int_budiky-pouzdro", (0.49, STEER_Y, 0.855), (0.07, 0.44, 0.15),
    BAKELITE, interior=I, bevel=0.025)
box("v17_int_budiky-cifernik", (0.452, STEER_Y, 0.855), (0.012, 0.40, 0.12),
    GAUGE, interior=I, bevel=0.01)
text_mesh("v17_int_budiky-cisla", "20  40  60  80  100  120  140", 0.021,
          WHITE, (0.443, STEER_Y, 0.885), rot=(math.pi / 2, 0, -math.pi / 2),
          extrude=0.0008, interior=I)
for i in range(13):  # rysky tachometru
    box("v17_int_budiky-ryska-%02d" % i,
        (0.444, STEER_Y - 0.18 + i * 0.030, 0.852),
        (0.004, 0.003, 0.020 if i % 2 == 0 else 0.012), WHITE, interior=I)
box("v17_int_budiky-rucicka", (0.441, STEER_Y - 0.06, 0.855),
    (0.004, 0.13, 0.004), ORANGELENS, rot=(math.radians(35), 0, 0), interior=I)
text_mesh("v17_int_budiky-pocitadlo", "29870", 0.016, WHITE,
          (0.443, STEER_Y, 0.820), rot=(math.pi / 2, 0, -math.pi / 2),
          extrude=0.0008, interior=I)

# volant prumer 0,40: venec, dve ramena, stred, sloupek
bpy.ops.mesh.primitive_torus_add(
    major_radius=0.182, minor_radius=0.013,  # prumer 0,39 odhad major_segments=64, minor_segments=12,
    location=(0.36, STEER_Y, 0.85), rotation=(0, math.radians(72), 0))
wheel = bpy.context.object
wheel.name = "v17_int_volant-venec"
for c in list(wheel.users_collection):
    c.objects.unlink(wheel)
link(wheel, BAKELITE, interior=I)
cyl_between("v17_int_volant-sloupek", (0.36, STEER_Y, 0.85),
            (0.54, STEER_Y, 0.76), 0.022, BAKELITE, interior=I)
box("v17_int_volant-rameno", (0.355, STEER_Y, 0.835), (0.03, 0.38, 0.035),
    BAKELITE, rot=(0, math.radians(-22), 0), interior=I, bevel=0.01)
bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.045,
                                     location=(0.345, STEER_Y, 0.845))
hub = bpy.context.object
hub.name = "v17_int_volant-stred"
hub.scale = (0.55, 1.0, 1.0)
for c in list(hub.users_collection):
    c.objects.unlink(hub)
link(hub, BAKELITE, interior=I)
cyl_between("v17_int_volant-rameno-l", (0.36, STEER_Y, 0.85),
            (0.40, STEER_Y + 0.17, 0.78), 0.009, BAKELITE, interior=I)
cyl_between("v17_int_volant-rameno-p", (0.36, STEER_Y, 0.85),
            (0.40, STEER_Y - 0.17, 0.78), 0.009, BAKELITE, interior=I)
disc_y("v17_int_volant-znak", 0.02, CHROME, (0, 0, 0), seg=32,
       interior=I).location = (0.318, STEER_Y, 0.845)
bpy.data.objects["v17_int_volant-znak"].rotation_euler = (0, 0, math.pi / 2)

# radici paka s hlavici + rucni brzda
cyl_between("v17_int_paka", (0.22, 0, 0.40), (0.16, 0, 0.66), 0.005, DARK,
            interior=I)
bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.019,
                                     location=(0.155, 0, 0.675))
knob = bpy.context.object
knob.name = "v17_int_paka-hlavice"
knob.scale = (1.0, 1.0, 0.9)
for c in list(knob.users_collection):
    c.objects.unlink(knob)
link(knob, BAKELITE, interior=I)
bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.055, radius2=0.02,
                                depth=0.10, location=(0.20, 0, 0.45))
_boot = bpy.context.object
_boot.name = "v17_int_paka-manzeta"
for c in list(_boot.users_collection):
    c.objects.unlink(_boot)
link(_boot, DARK, interior=I)
cyl_between("v17_int_rucni-brzda", (-0.02, 0, 0.40), (-0.14, 0, 0.50), 0.010,
            BAKELITE, interior=I)

# pedaly: spojka, brzda, plyn
for tag, y, wdt in (("spojka", 0.47, 0.055), ("brzda", 0.34, 0.055),
                    ("plyn", 0.20, 0.045)):
    cyl_between("v17_int_pedal-%s-rameno" % tag, (0.78, y, 0.52),
                (0.70, y, 0.38), 0.008, DARK, interior=I)
    box("v17_int_pedal-%s" % tag, (0.695, y, 0.37), (0.015, wdt, 0.09), DARK,
        rot=(0, math.radians(-25), 0), interior=I, bevel=0.005)

# tapecirunek vsech dveri + zebrovani + vnitrni klika + okenni klicka
for tag, x in (("predni", 0.32), ("zadni", -0.42)):
    for stag, sy in (("L", 1), ("P", -1)):
        box("v17_int_tapecirunek-%s-%s" % (tag, stag), (x, sy * 0.600, 0.64),
            (0.62, 0.020, 0.36), DOORCARD, interior=I, bevel=0.02)
        box("v17_int_tapecirunek-%s-%s-horni" % (tag, stag), (x, sy * 0.598, 0.845),
            (0.62, 0.022, 0.055), VINYL_D, interior=I, bevel=0.010)
        for i in range(3):
            box("v17_int_tapecirunek-%s-%s-zebro-%d" % (tag, stag, i),
                (x, sy * 0.586, 0.53 + i * 0.11), (0.56, 0.008, 0.018),
                VINYL_D, interior=I)
        cyl_between("v17_int_klika-%s-%s" % (tag, stag),
                    (x - 0.24, sy * 0.580, 0.79), (x - 0.10, sy * 0.580, 0.79),
                    0.009, CHROME, interior=I)
        cyl_between("v17_int_klicka-%s-%s-osicka" % (tag, stag),
                    (x + 0.18, sy * 0.600, 0.75), (x + 0.18, sy * 0.565, 0.75),
                    0.010, CHROME, interior=I)
        cyl_between("v17_int_klicka-%s-%s-rameno" % (tag, stag),
                    (x + 0.18, sy * 0.562, 0.75), (x + 0.25, sy * 0.562, 0.69),
                    0.006, CHROME, interior=I)
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=20, ring_count=10, radius=0.016,
            location=(x + 0.255, sy * 0.558, 0.685))
        grip = bpy.context.object
        grip.name = "v17_int_klicka-%s-%s-rukojet" % (tag, stag)
        for c in list(grip.users_collection):
            c.objects.unlink(grip)
        link(grip, BAKELITE, interior=I)

# vnitrni oblozeni sloupku (roztrhane hrany meshe nesmi byt videt)
for _tag, _sy in (("L", 1), ("P", -1)):
    box("v17_int_sloupek-a-%s" % _tag, (0.50, _sy * 0.485, 1.08),
        (0.040, 0.006, 0.32), DASH_TOP, rot=(0, math.radians(38), 0),
        interior=I, bevel=0.006, subsurf=1)
    box("v17_int_sloupek-b-%s" % _tag, (-0.06, _sy * 0.560, 1.09),
        (0.070, 0.014, 0.32), HEADLINER, interior=I, bevel=0.006, subsurf=1)
    box("v17_int_sloupek-c-%s" % _tag, (-0.80, _sy * 0.520, 1.06),
        (0.110, 0.014, 0.32), HEADLINER, rot=(0, math.radians(-32), 0),
        interior=I, bevel=0.006, subsurf=1)

# vnitrni zrcatko + slunecni clony
cyl_between("v17_int_zrcatko-nozka", (0.42, 0, 1.26), (0.41, 0, 1.20), 0.006,
            DARK, interior=I)
box("v17_int_zrcatko", (0.405, 0, 1.185), (0.012, 0.15, 0.048), BAKELITE,
    interior=I, bevel=0.008)
box("v17_int_zrcatko-sklo", (0.397, 0, 1.185), (0.004, 0.138, 0.038),
    MIRRORGLASS, interior=I)
for tag, sy in (("L", 1), ("P", -1)):
    box("v17_int_clona-%s" % tag, (0.38, sy * 0.26, 1.285), (0.008, 0.26, 0.055),
        HEADLINER, rot=(0, math.radians(24), 0), interior=I, bevel=0.006)


# ================= V40 CHECKLIST ORIGINAALU =================
def _top_z(x, y=0.0):
    hit, loc, _n, _i = body.ray_cast(Vector((x, y, 3.0)), Vector((0, 0, -1)))
    return loc.z if hit else None


def _fin(name, x0, x1):
    """Stredova ploutev/hrana kapoty podle originalu: tenky hreben
    po stredu vika, vyska ~20 mm, konce se ztraceji do plechu."""
    verts, faces = [], []
    n = 25
    for i in range(n):
        t = i / (n - 1)
        x = x0 + (x1 - x0) * t
        z = _top_z(x)
        if z is None:
            z = 0.85
        h = 0.020 * (math.sin(math.pi * min(max(t, 0.02), 0.98)) ** 0.7)
        verts += [(x, -0.014, z - 0.006), (x, 0.0, z + h),
                  (x, 0.014, z - 0.006)]
    for i in range(n - 1):
        a = i * 3
        faces += [(a, a + 3, a + 4, a + 1), (a + 1, a + 4, a + 5, a + 2)]
    mesh_obj(name, verts, faces, LAK, smooth=True, recalc=False)
    print("PLOUTEV", name, x0, x1)


_fin("v17_ploutev-zadniho-vika", -1.28, -1.97)   # Jan: zadni kapota
_fin("v17_ploutev-predni-kapoty", 0.78, 1.82)

# spary dveri jako geometrie (textura uz je pryc) + chromove kliky
for _tag, _sy in (("L", 1), ("P", -1)):
    for _dtag, _xa, _xb in (("predni", 0.60, -0.06), ("zadni", -0.09, -0.84)):
        _pts = []
        for _i in range(13):
            _x = _xa + (_xb - _xa) * _i / 12
            _y = surface_y(_x, 0.93, _sy)
            _pts.append((_x, (_y + _sy * 0.004) if _y else _sy * 0.72, 0.93))
        for _i in range(1, 9):
            _z = 0.93 - 0.57 * _i / 8
            _y = surface_y(_xb, _z, _sy)
            _pts.append((_xb, (_y + _sy * 0.004) if _y else _sy * 0.76, _z))
        for _i in range(1, 13):
            _x = _xb + (_xa - _xb) * _i / 12
            _y = surface_y(_x, 0.36, _sy)
            _pts.append((_x, (_y + _sy * 0.004) if _y else _sy * 0.74, 0.36))
        tube_segments("v17_spara-dveri-%s-%s" % (_dtag, _tag),
                      [(_pts[_i], _pts[_i + 1]) for _i in range(len(_pts) - 1)],
                      0.0032, DARK)
        _hx2 = _xb + 0.10
        _hy = surface_y(_hx2, 0.82, _sy)
        box("v17_klika-%s-%s" % (_dtag, _tag),
            (_hx2, (_hy + _sy * 0.012) if _hy else _sy * 0.77, 0.82),
            (0.17, 0.026, 0.032), CHROME, bevel=0.010)
    # chromova lista horni hrany predniho blatniku + sip se znakem
    _pts = []
    for _i in range(17):
        _x = 1.55 - 0.93 * _i / 16
        _y = surface_y(_x, 0.90, _sy)
        if _y is not None:
            _pts.append((_x, _y + _sy * 0.005, 0.90))
    tube_segments("v17_lista-blatniku-%s" % _tag,
                  [(_pts[_i], _pts[_i + 1]) for _i in range(len(_pts) - 1)],
                  0.004, CHROME)
    _syy = surface_y(1.30, 0.72, _sy)
    ellipsoid("v17_sip-blatniku-%s" % _tag,
              (1.30, (_syy + _sy * 0.008) if _syy else _sy * 0.76, 0.72),
              (0.23, 0.009, 0.015), CHROME)
    disc_y("v17_sip-znak-%s" % _tag, 0.026, CHROME,
           (1.42, ((_syy + _sy * 0.014) if _syy else _sy * 0.77), 0.72), seg=32)
    # lamely: tmava dutina + lamely v laku
    _ly = surface_y(-1.18, 0.72, _sy)
    _ly = (_ly - _sy * 0.012) if _ly else _sy * 0.73
    box("v17_lamely-dutina-%s" % _tag, (-1.18, _ly, 0.72),
        (0.36, 0.030, 0.21), CAVITY, bevel=0.02)
    for _i in range(5):
        box("v17_lamela-%s-%d" % (_tag, _i),
            (-1.18, _ly + _sy * 0.016, 0.645 + _i * 0.038),
            (0.32, 0.012, 0.020), LAK, rot=(math.radians(-25), 0, 0),
            bevel=0.004)
    # okapova lista strechy + cerveny znak C-sloupku
    _pts = []
    for _i in range(17):
        _x = 0.52 - 1.50 * _i / 16
        _y = surface_y(_x, 1.25, _sy)
        _pts.append((_x, (_y + _sy * 0.004) if _y else _sy * 0.61, 1.27))
    tube_segments("v17_okapova-lista-%s" % _tag,
                  [(_pts[_i], _pts[_i + 1]) for _i in range(len(_pts) - 1)],
                  0.004, CHROME)
    disc_y("v17_znak-c-sloupku-%s" % _tag, 0.016,
           make_mat("znak-cerveny", (0.55, 0.02, 0.02), 0.3),
           (-0.88, _sy * 0.672, 1.04), seg=28)
    # logo na zasterce
    disc_y("v17_zasterka-logo-%s" % _tag, 0.030, WHITE,
           (-1.468, _sy * 0.62, 0.13), seg=28)
    disc_y("v17_zasterka-logo-cervene-%s" % _tag, 0.018, REDLENS,
           (-1.472, _sy * 0.62, 0.13), seg=28)

# chromove narazniky s rohy (mesh naraznik je ted v laku, prekryje se)
for _tag, _sx in (("predni", 1), ("zadni", -1)):
    _pts = []
    for _i in range(25):
        _y = -0.74 + 1.48 * _i / 24
        _x = _sx * (2.048 - 0.17 * (_y / 0.74) ** 2)
        _pts.append((_x, _y, 0.40))
    tube_segments("v17_naraznik-%s" % _tag,
                  [(_pts[_i], _pts[_i + 1]) for _i in range(len(_pts) - 1)],
                  0.030, CHROME)
    for _sy in (1, -1):
        box("v17_naraznik-%s-rozek-%s" % (_tag, "L" if _sy > 0 else "P"),
            (_sx * 2.030, _sy * 0.42, 0.42), (0.075, 0.075, 0.17),
            CHROME, bevel=0.02)
        box("v17_naraznik-%s-guma-%s" % (_tag, "L" if _sy > 0 else "P"),
            (_sx * 2.068, _sy * 0.42, 0.42), (0.018, 0.055, 0.13),
            RUBBER, bevel=0.008)

# zadek podle originalu: spara vika, napis, lista, mrizka, svetla, vyfuk
_pts = []
for _sy in (1, -1):
    for _i in range(15):
        _x = -1.30 - 0.66 * _i / 14
        _z = _top_z(_x, _sy * 0.52)
        _pts.append((_x, _sy * 0.52, (_z + 0.004) if _z else 0.86))
    tube_segments("v17_spara-vika-%s" % ("L" if _sy > 0 else "P"),
                  [(_pts[_i], _pts[_i + 1]) for _i in range(len(_pts) - 1)],
                  0.0035, DARK)
    _pts = []
_rx2 = surface_x(0.0, 0.76, -1) or -2.02
tube_segments("v17_lista-zadni", [((_rx2 - 0.012, -0.62, 0.76),
                                   (_rx2 - 0.012, 0.62, 0.76))], 0.006, CHROME)
text_mesh("v17_napis-1000mb", "1000 MB", 0.038, CHROME,
          ((surface_x(-0.33, 0.84, -1) or -1.98) - 0.012, -0.33, 0.84),
          rot=(math.pi / 2, 0, -math.pi / 2), extrude=0.002)
box("v17_mrizka-dutina", (_rx2 - 0.006, 0, 0.585), (0.020, 1.08, 0.23),
    CAVITY, bevel=0.015)
for _i, _z in enumerate((0.505, 0.550, 0.595, 0.640, 0.685)):
    for _sy in (1, -1):
        tube_segments("v17_mrizka-lamela-%d-%s" % (_i, "L" if _sy > 0 else "P"),
                      [((_rx2 - 0.022, _sy * 0.235, _z),
                        (_rx2 - 0.022, _sy * 0.52, _z))], 0.005, CHROME)
for _tag, _sy in (("L", 1), ("P", -1)):
    _lx = surface_x(_sy * 0.685, 0.72, -1) or -2.0
    box("v17_zadni-svetlo-%s-pouzdro" % _tag, (_lx - 0.010, _sy * 0.685, 0.72),
        (0.030, 0.095, 0.32), CHROME, bevel=0.018)
    ellipsoid("v17_zadni-svetlo-%s-horni" % _tag,
              (_lx - 0.026, _sy * 0.685, 0.825), (0.016, 0.036, 0.045),
              ORANGELENS)
    ellipsoid("v17_zadni-svetlo-%s-stredni" % _tag,
              (_lx - 0.026, _sy * 0.685, 0.725), (0.016, 0.036, 0.055),
              REDLENS)
    ellipsoid("v17_zadni-svetlo-%s-dolni" % _tag,
              (_lx - 0.026, _sy * 0.685, 0.615), (0.016, 0.036, 0.040),
              REDLENS)
cyl_between("v17_vyfuk", (-1.80, 0.42, 0.22), (-1.97, 0.42, 0.21), 0.022, DARK)
cyl_between("v17_vyfuk-koncovka", (-1.97, 0.42, 0.21), (-2.00, 0.42, 0.21),
            0.028, CHROME)

# svetlomety: jasny reflektor za cockou
for _tag, _sy in (("L", 1), ("P", -1)):
    _hx = surface_x(_sy * 0.60, 0.70, 1) or 1.98
    _d = disc_y("v17_svetlomet-%s-reflektor" % _tag, 0.062,
                make_mat("reflektor", (0.95, 0.96, 0.94), 0.08, 0.6),
                (0, 0, 0), seg=40)
    _d.location = (_hx + 0.016, _sy * 0.60, 0.70)
    _d.rotation_euler = (0, 0, math.pi / 2)

# ================= kontrola a rendery =================
names = [o.name for o in bpy.data.objects]
assert len(names) == len(set(names)), "DUPLICITNI JMENA DILU"
for tag in ("PL", "PP", "ZL", "ZP"):
    for part, want in (("pneu", 2 * TYRE_R), ("poklice", 2 * HUBCAP_R),
                       ("znak", 2 * EMBLEM_R)):
        o = bpy.data.objects["v17_kolo-%s-%s" % (tag, part)]
        got = max(o.dimensions.x, o.dimensions.z)
        print("KONTROLA kolo %s %s prumer %.3f (ma byt %.3f)" % (tag, part, got, want))
        assert abs(got - want) < 0.002, (tag, part, got, want)
print("KONTROLA rozvor %.3f rozchody %.3f %.3f pneu %.3f x %.3f dezen_r %.3f"
      % (WHEEL_X[0] - WHEEL_X[1], 2 * WHEEL_Y_FRONT, 2 * WHEEL_Y_REAR,
         2 * TYRE_R, TYRE_W, TYRE_R))
print("KONTROLA dilu exterier", len(COL_EXT.objects),
      "interier", len(COL_INT.objects), "celkem objektu", len(names))

scene = bpy.context.scene
try:
    scene.render.engine = "BLENDER_EEVEE_NEXT"
except TypeError:
    scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 2560
scene.render.resolution_y = 1600
scene.render.resolution_percentage = 100
world = bpy.data.worlds.new("svet")
world.use_nodes = True
# kontrastni prostredi: tmavy horizont, svetla obloha -> chrom ma odraz
_wn = world.node_tree.nodes
_wl = world.node_tree.links
_bg = _wn["Background"]
_bg.inputs[1].default_value = 1.0
_tc = _wn.new("ShaderNodeTexCoord")
_sep = _wn.new("ShaderNodeSeparateXYZ")
_ramp = _wn.new("ShaderNodeValToRGB")
# v34: chrom odrazi prostredi - sede prostredi = seda poklice (v33).
# Tmavy horizont/zeme a jasna obloha davaji chromu tmavy pruh a jasny
# odraz jako na zavazne fotce.
# v35: v34 mela pod horizontem cernou -> cerna poklice a cerne pozadi.
# Sedy horizont + jasna obloha + tmava zem az dole.
_ramp.color_ramp.elements[0].position = 0.28
_ramp.color_ramp.elements[0].color = (0.03, 0.03, 0.04, 1)
_ramp.color_ramp.elements[1].position = 0.62
_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
_mid = _ramp.color_ramp.elements.new(0.47)
_mid.color = (0.10, 0.10, 0.12, 1)
_wl.new(_tc.outputs["Generated"], _sep.inputs["Vector"])
_wl.new(_sep.outputs["Z"], _ramp.inputs["Fac"])
_bg.inputs[0].default_value = (0.75, 0.75, 0.75, 1)  # presne v28
scene.world = world
# odrazove pruhy jen pro rendery, pred exportem se smazou
_refl = []
for _i, (_loc, _rot, _e) in enumerate((((0, -4.5, 2.2), (1.1, 0, 0), 6.0),
                                       ((0, 4.5, 2.2), (-1.1, 0, 0), 6.0),
                                       ((4.5, 0, 2.0), (0, -1.1, 0), 4.0),
                                       ((0, -3.2, 0.55), (1.5708, 0, 0), 3.5),
                                       ((0, 3.2, 0.55), (1.5708, 0, 0), 3.5))):
    bpy.ops.mesh.primitive_plane_add(size=1, location=_loc, rotation=_rot)
    _p = bpy.context.object
    _p.name = "render-odraz-%d" % _i
    _p.dimensions = (8.0, 3.2, 0)
    _m = bpy.data.materials.new("render-odraz-mat-%d" % _i)
    _m.use_nodes = True
    _em = _m.node_tree.nodes.new("ShaderNodeEmission")
    _em.inputs[0].default_value = (1, 1, 1, 1)
    _em.inputs[1].default_value = _e
    _m.node_tree.links.new(_em.outputs[0],
                           _m.node_tree.nodes["Material Output"].inputs[0])
    _p.data.materials.append(_m)
    _p.visible_camera = False
    _p.visible_diffuse = False
    _p.visible_shadow = False
    _p.visible_glossy = False  # v42 jako v28 bez odrazovych ploch
    _refl.append(_p)
bpy.ops.object.light_add(type="SUN", location=(4, -4, 6))
sun = bpy.context.object
sun.data.energy = 3.0
# v42 sun bez rotace jako v28
bpy.ops.object.light_add(type="AREA", location=(3, -5, 4))
_fill = bpy.context.object
_fill.data.energy = 0  # v42 jako v28 jen sun
_fill.data.shape = "RECTANGLE"
_fill.data.size = 6
_fill.data.size_y = 3
_fill.rotation_euler = (Vector((0, 0, 0.6)) - Vector((3, -5, 4))).to_track_quat("-Z", "Y").to_euler()
bpy.ops.object.camera_add()
cam = bpy.context.object
scene.camera = cam
views = {
    "predni": ((4.6, -4.6, 1.8), (0, 0, 0.65)),
    "bok": ((0.0, -6.4, 0.9), (0, 0, 0.65)),
    "bok-leva": ((0.0, 6.4, 0.9), (0, 0, 0.65)),
    "zadni": ((-4.6, -4.6, 1.8), (0, 0, 0.65)),
    "kolo": ((1.9, -2.0, 0.55), (WHEEL_X[0], -WHEEL_Y_FRONT, WHEEL_Z)),
    "interier": ((-0.72, 0, 1.12), (0.70, 0.05, 0.72)),
}
for name, (loc, target) in views.items():
    cam.data.lens = 24 if name == "interier" else 50
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat(
        "-Z", "Y").to_euler()
    scene.render.filepath = PREFIX + "-" + name + ".png"
    bpy.ops.render.render(write_still=True)
    print("RENDER", scene.render.filepath)

for _p in _refl:
    bpy.data.objects.remove(_p, do_unlink=True)
bpy.data.objects.remove(cam, do_unlink=True)
bpy.data.objects.remove(sun, do_unlink=True)
bpy.data.objects.remove(_fill, do_unlink=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_apply=True)
print("HOTOVO v42", OUT)
