#!/usr/bin/env python3
# ==============================================================================
# SF2 All-in-One Studio V3.1 Pro — 3D Model Editor Module (mdl_editor.py)
# Handles: Official 67-Bone SF2 Skeleton, WebGL 3D Editor, .xml/.obj Importer,
#          Per-Capsule Editor, 3x Anti-Stretch Cloth Physics & presets.json.
# ==============================================================================
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from collections import deque
from xml.dom import minidom

sys.dont_write_bytecode = True

BASE_DIR = "/sdcard/SF2"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
PRESETS_CACHE = {"path": "", "mtime": 0.0, "data": None}


def configure(base_dir, script_dir=None):
    global BASE_DIR, SCRIPT_DIR
    BASE_DIR = base_dir
    if script_dir:
        SCRIPT_DIR = script_dir


def find_presets_json():
    candidates = [
        os.path.join(BASE_DIR, "presets.json"),
        os.path.join(SCRIPT_DIR, "presets.json"),
        "/sdcard/SF2/presets.json",
        "/sdcard/Bundle CE/presets.json",
        "/sdcard/Download/presets.json",
        os.path.join(os.getcwd(), "presets.json"),
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return None


def load_presets_data():
    p = find_presets_json()
    if not p:
        return None, None
    try:
        mt = os.path.getmtime(p)
        if PRESETS_CACHE["data"] is not None and PRESETS_CACHE["path"] == p and PRESETS_CACHE["mtime"] == mt:
            return PRESETS_CACHE["data"], p
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        PRESETS_CACHE.update({"path": p, "mtime": mt, "data": data})
        return data, p
    except Exception:
        return None, p


def get_presets_summary():
    data, p = load_presets_data()
    if not data:
        return {"found": False, "path": "", "weapon_count": 0, "ranged_count": 0, "subtypes": {"Weapon": [], "Ranged": []}}
    kb_sub = data.get("KB", {}).get("subtypes", {})
    out_subs = {}
    for cat in ("Weapon", "Ranged"):
        items = []
        for sname, sinfo in sorted((kb_sub.get(cat) or {}).items()):
            fams = sinfo.get("fam") or []
            f0 = fams[0] if fams else {}
            items.append({
                "name": sname,
                "paired": bool(sinfo.get("pair")),
                "ref": f0.get("ref", ""),
                "edge_names": f0.get("names", []),
                "family_count": len(fams),
            })
        out_subs[cat] = items
    return {
        "found": True,
        "path": p,
        "weapon_count": len(out_subs["Weapon"]),
        "ranged_count": len(out_subs["Ranged"]),
        "subtypes": out_subs,
    }


def apply_preset_attack_edges(model, category, subtype, family_index=0):
    data, _ = load_presets_data()
    if not data:
        raise FileNotFoundError("presets.json nahi mila!")
    sinfo = (data.get("KB", {}).get("subtypes", {}).get(category) or {}).get(subtype)
    if not sinfo:
        raise ValueError(f"Subtype nahi mila: {category}/{subtype}")
    fams = sinfo.get("fam") or []
    if not fams or not fams[min(family_index, len(fams) - 1)].get("edges"):
        raise ValueError(f"{subtype} ke liye presets.json mein koi attack edges nahi hain.")
    fam = fams[min(family_index, len(fams) - 1)]
    edges_def = fam.get("edges") or []

    nodes = list(model.get("nodes") or [])
    edges = list(model.get("edges") or [])
    if not nodes:
        raise ValueError("Model mein koi nodes nahi hain.")

    xs = [float(n["x"]) for n in nodes]
    ys = [float(n["y"]) for n in nodes]
    zs = [float(n["z"]) for n in nodes]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)
    span_x = max(1.0, max_x - min_x)
    span_y = max(1.0, max_y - min_y)
    span_z = max(1.0, max_z - min_z)

    existing_names = {n["name"] for n in nodes}
    part_label = f"Atk_{subtype}"
    rig_default = "WEAPON_1" if category == "Weapon" else "CHEST"

    # Remove old edges with the exact same attack edge names to avoid duplicates
    new_edge_names = {ed["name"] for ed in edges_def if ed.get("name")}
    edges = [e for e in edges if e.get("name") not in new_edge_names]

    def _map_norm_pt(pnorm):
        return (
            min_x + float(pnorm[0]) * span_x,
            min_y + float(pnorm[1]) * span_y,
            min_z + float(pnorm[2]) * span_z,
        )

    def _find_or_create_node(pt, tag_hint, rig_ov):
        best_nm, best_d = None, 3.0
        for n in nodes:
            d = math.dist((float(n["x"]), float(n["y"]), float(n["z"])), pt)
            if d < best_d:
                best_d = d
                best_nm = n["name"]
        if best_nm:
            return best_nm
        nm = tag_hint
        k = 1
        while nm in existing_names:
            k += 1
            nm = f"{tag_hint}_{k}"
        existing_names.add(nm)
        nodes.append({
            "name": nm, "type": "MacroNode",
            "x": pt[0], "y": pt[1], "z": pt[2],
            "mass": 1.0, "fixed": False, "cloth": False, "attenuation": 0.35,
            "children": [], "lcc": [], "part": part_label, "rig_override": rig_ov,
        })
        return nm

    added = 0
    for idx, ed in enumerate(edges_def, start=1):
        ename = ed.get("name") or f"AtkEdge_{idx}"
        p0 = ed.get("p0") or [0.5, 0.2, 0.5]
        p1 = ed.get("p1") or [0.5, 0.9, 0.5]
        rig_ov = "WEAPON_2" if ename.endswith("_2") else rig_default
        pt0 = _map_norm_pt(p0)
        pt1 = _map_norm_pt(p1)
        n0 = _find_or_create_node(pt0, f"AtkN_{idx}a", rig_ov)
        n1 = _find_or_create_node(pt1, f"AtkN_{idx}b", rig_ov)
        if n0 == n1:
            n1 = _find_or_create_node((pt1[0], pt1[1] + 2.0, pt1[2]), f"AtkN_{idx}b", rig_ov)
        attrs = dict(ed.get("attrs") or {})
        edges.append({
            "name": ename,
            "end1": n0,
            "end2": n1,
            "collisible": str(attrs.get("Collisible", "0")) == "1",
            "attrs": attrs,
        })
        added += 1

    out_model = dict(model)
    out_model["nodes"] = nodes
    out_model["edges"] = edges
    return out_model, added


EMBEDDED_SF2 = json.loads(r"""{"official_bones":{"NTop":[-20.52,283.478,7.33],"NNeck":[-18.988,240.86,-1.024],"NShoulder_2":[-39.427,237.589,2.517],"NShoulder_1":[1.419,237.23,2.349],"NElbow_2":[-63.082,212.981,31.84],"NElbow_1":[27.825,200.801,3.186],"NWrist_2":[-57.85,255.753,44.808],"NWrist_1":[29.289,214.65,45.977],"NFingertipsSS_2":[-49.455,257.448,57.93],"NFingertipsSS_1":[23.188,216.704,50.666],"NHip_2":[-26.71,167.866,-0.756],"NHip_1":[-4.953,171.105,-0.4],"NKnee_2":[-41.686,143.071,51.789],"NKnee_1":[19.139,187.199,52.141],"NAnkle_2":[-32.412,90.294,24.798],"NAnkle_1":[6.19,130.312,38.135],"NToe_2":[-27.233,72.746,35.106],"NToe_1":[4.861,112.889,49.784],"NPivot":[-15.831,169.484,-0.578],"Weapon-Node1_1":[44.711,305.636,84.673],"Weapon-Node2_1":[29.309,214.683,46.069],"Weapon-Node3_1":[22.137,196.384,92.044],"Weapon-Node4_1":[78.189,204.833,49.774],"Weapon-Node1_2":[17.088,320.166,29.104],"Weapon-Node2_2":[-57.799,255.8,44.881],"Weapon-Node3_2":[-34.779,239.097,86.004],"Weapon-Node4_2":[-81.633,290.227,72.206],"NStomach":[-18.751,190.156,-10.23],"NChest":[-17.862,215.113,-9.07],"NToeTip_2":[-24.879,70.745,44.617],"NHeel_2":[-33.514,81.634,12.599],"NHeel_1":[4.929,121.272,26.231],"NToeS_2":[-37.848,70.933,37.352],"NToeTip_1":[4.565,107.175,57.985],"NToeS_1":[15.804,111.822,49.436],"NKnuckles_2":[-54.898,256.459,51.068],"NKnucklesS_2":[-50.851,259.65,48.876],"NKnuckles_1":[26.042,214.251,52.116],"NKnucklesS_1":[27.102,219.66,53.107],"NFingertips_2":[-52.872,256.721,54.997],"NFingertips_1":[22.414,214.578,54.627],"NFingertipsS_2":[-50.399,258.639,53.412],"NFingertipsS_1":[23.36,217.895,55.278],"NHead":[-21.088,261.511,6.264],"NChestS_2":[-28.805,214.981,-10.184],"NChestS_1":[-6.919,215.241,-7.953],"NStomachS_2":[-29.741,190.534,-9.963],"NStomachS_1":[-7.761,189.776,-10.495],"NChestF":[-18.887,211.805,1.372],"NStomachF":[-18.503,189.636,0.755],"NPelvisF":[-16.671,174.027,9.405],"NHeadS_2":[-32.084,261.798,6.203],"NHeadS_1":[-10.091,261.224,6.324],"NHeadF":[-21.162,260.979,17.25],"COM":[-15.743,186.633,14.441],"MacroNode1_2":[-52.485,259.471,44.381],"MacroNode2_2":[-60.079,253.63,47.788],"MacroNode3_2":[-56.863,254.845,52.449],"MacroNode4_2":[-54.506,255.409,55.972],"MacroNode5_2":[-48.597,258.84,55.443],"MacroNode6_2":[-52.741,255.723,57.843],"MacroNode1_1":[29.427,220.45,48.998],"MacroNode2_1":[27.797,210.692,46.653],"MacroNode3_1":[25.364,211.45,51.853],"MacroNode4_1":[21.911,212.351,54.263],"MacroNode5_1":[23.718,218.783,52.73],"MacroNode6_1":[22.159,213.348,51.882]},"standing_bones":{"NHip_1":[11.0,137.022,-0.0],"NHip_2":[-11.0,137.022,-0.0],"NPelvisF":[-0.0,137.021,11.0],"NStomach":[0.0,160.022,0.0],"NPivot":[-0.0,137.021,-0.0],"COM":[2.856,146.12,20.705],"NStomachS_1":[11.0,160.021,0.001],"NStomachS_2":[-11.0,160.021,0.001],"NStomachF":[0.0,160.021,11.001],"NChest":[0.0,185.021,0.0],"NChestS_1":[11.0,185.02,0.001],"NChestS_2":[-11.0,185.02,0.001],"NChestF":[-0.0,185.021,11.001],"NNeck":[0.0,212.02,0.0],"NShoulder_1":[20.599,208.712,2.392],"NShoulder_2":[-20.012,210.808,6.249],"NHead":[-1.301,233.748,3.193],"NTop":[-0.0,255.475,-0.0],"NHeadF":[-1.206,235.34,14.076],"NHeadS_1":[9.679,233.089,3.192],"NHeadS_2":[-12.282,234.405,3.192],"NElbow_1":[30.504,164.815,2.392],"NWrist_1":[36.805,120.707,8.693],"NKnuckles_1":[37.75,113.824,8.337],"NKnucklesS_1":[43.305,114.52,8.237],"NFingertips_1":[38.353,109.876,10.24],"NFingertipsS_1":[41.804,110.424,9.909],"NFingertipsSS_1":[39.385,113.946,12.02],"Weapon-Node1_1":[136.027,112.884,-1.685],"Weapon-Node2_1":[36.864,120.646,8.639],"Weapon-Node3_1":[31.175,75.485,-12.052],"Weapon-Node4_1":[33.808,141.751,-36.586],"NElbow_2":[-29.917,166.911,6.249],"NWrist_2":[-36.218,122.802,12.55],"NKnuckles_2":[-37.179,115.962,13.376],"NKnucklesS_2":[-42.735,116.66,13.277],"NFingertips_2":[-37.812,111.647,14.144],"NFingertipsS_2":[-41.255,112.313,14.122],"NFingertipsSS_2":[-40.057,107.88,15.401],"Weapon-Node1_2":[-135.319,111.203,5.078],"Weapon-Node2_2":[-36.264,122.714,12.538],"Weapon-Node3_2":[-33.103,79.429,37.365],"Weapon-Node4_2":[-30.177,98.358,-30.702],"NKnee_1":[15.202,77.181,1.2],"NAnkle_1":[17.002,17.22,-0.0],"NHeel_1":[17.002,4.647,-8.18],"NToe_1":[17.002,4.647,16.82],"NToeS_1":[28.002,4.647,16.82],"NToeTip_1":[17.002,2.0,26.463],"NKnee_2":[-15.202,77.182,1.2],"NAnkle_2":[-17.002,17.221,-0.0],"NHeel_2":[-17.002,4.648,-8.18],"NToe_2":[-17.002,4.648,16.82],"NToeS_2":[-28.002,4.648,16.82],"NToeTip_2":[-17.002,6.285,26.685],"MacroNode1_2":[-42.608,121.41,12.701],"MacroNode2_2":[-32.461,120.76,12.808],"MacroNode3_2":[-34.357,115.327,13.461],"MacroNode4_2":[-35.53,111.281,14.199],"MacroNode5_2":[-42.201,109.884,14.906],"MacroNode6_2":[-36.557,109.002,14.879],"MacroNode1_1":[43.19,119.3,8.472],"MacroNode2_1":[33.045,118.655,8.684],"MacroNode3_1":[34.926,113.187,8.374],"MacroNode4_1":[36.07,109.517,10.315],"MacroNode5_1":[41.994,112.883,11.059],"MacroNode6_1":[36.398,111.8,11.502]},"skel_edges":{"EHead":["NHead","NTop"],"ENeck":["NNeck","NHead"],"EPelvis_1":["NStomach","NHip_1"],"EPelvis_2":["NStomach","NHip_2"],"EGroin":["NHip_1","NHip_2"],"EStomach":["NChest","NStomach"],"EChest":["NNeck","NChest"],"EThigh_2":["NKnee_2","NHip_2"],"EThigh_1":["NKnee_1","NHip_1"],"ECalf_2":["NAnkle_2","NKnee_2"],"ECalf_1":["NAnkle_1","NKnee_1"],"EInstep_2":["NToe_2","NAnkle_2"],"EInstep_1":["NToe_1","NAnkle_1"],"EClavicle_2":["NShoulder_2","NNeck"],"EClavicle_1":["NShoulder_1","NNeck"],"EHeel_2":["NHeel_2","NAnkle_2"],"EFoot_2":["NHeel_2","NToe_2"],"EToe_2":["NToe_2","NToeTip_2"],"EToeC_2":["NToe_2","NToeS_2"],"EToeS_2":["NToeTip_2","NToeS_2"],"EFootS_2":["NHeel_2","NToeS_2"],"EInstepS_2":["NAnkle_2","NToeS_2"],"EHeep_1":["NHeel_1","NAnkle_1"],"EFoot_1":["NToe_1","NHeel_1"],"EToe_1":["NToeTip_1","NToe_1"],"EToeC_1":["NToe_1","NToeS_1"],"EToeS_1":["NToeTip_1","NToeS_1"],"EFootS_1":["NToeS_1","NHeel_1"],"EInstepS_1":["NToeS_1","NAnkle_1"],"EArm_2":["NElbow_2","NShoulder_2"],"EForearm_2":["NWrist_2","NElbow_2"],"EHand_2":["NKnuckles_2","NWrist_2"],"EFingers_2":["NFingertips_2","NKnuckles_2"],"EHandC_2":["NKnuckles_2","NKnucklesS_2"],"EHandS_2":["NKnucklesS_2","NWrist_2"],"EFingersS_2":["NFingertips_2","NKnucklesS_2"],"EArm_1":["NElbow_1","NShoulder_1"],"EForearm_1":["NWrist_1","NElbow_1"],"EHand_1":["NKnuckles_1","NWrist_1"],"EFingers_1":["NFingertips_1","NKnuckles_1"],"EHandC_1":["NKnuckles_1","NKnucklesS_1"],"EHandS_1":["NKnucklesS_1","NWrist_1"],"EFingersS_1":["NFingertips_1","NKnucklesS_1"],"EChestHS_2":["NChest","NChestS_2"],"EChestHS_1":["NChestS_1","NChest"],"EStomachHS_2":["NStomach","NStomachS_2"],"EStomachHS_1":["NStomach","NStomachS_1"],"EChestS_2":["NNeck","NChestS_2"],"EChestS_1":["NChestS_1","NNeck"],"EStomachS_2":["NStomachS_2","NChest"],"EStomachS_1":["NStomachS_1","NChest"],"EChestH":["NChestS_1","NChestS_2"],"EStomachH":["NStomachS_1","NStomachS_2"],"EChestHD_2":["NChestS_2","NChestF"],"EChestHD_1":["NChestS_1","NChestF"],"EStomachHD_2":["NStomachF","NStomachS_2"],"EStomachHD_1":["NStomachF","NStomachS_1"],"EChestF":["NChestF","NNeck"],"EStomachF":["NStomachF","NChest"],"EChestHF":["NChest","NChestF"],"EStomachHF":["NStomach","NStomachF"],"EPelvisHD_2":["NPelvisF","NHip_2"],"EPelvisHD_1":["NHip_1","NPelvisF"],"EPelvisF":["NStomach","NPelvisF"],"EHeadHS_2":["NHead","NHeadS_2"],"EHeadHS_1":["NHeadS_1","NHead"],"EHeadS_2":["NTop","NHeadS_2"],"EHeadS_1":["NHeadS_1","NTop"],"EHeadH":["NHeadS_2","NHeadS_1"],"EHeadHF":["NHeadF","NHead"],"EHeadHD_2":["NHeadF","NHeadS_2"],"EHeadHD_1":["NHeadS_1","NHeadF"],"EHeadF":["NHeadF","NTop"],"Weapon-Edge4_1":["Weapon-Node3_1","Weapon-Node2_1"],"Weapon-Edge5_1":["Weapon-Node3_1","Weapon-Node1_1"],"Weapon-Edge6_1":["Weapon-Node2_1","Weapon-Node1_1"],"Weapon-Edge21_1":["Weapon-Node3_1","Weapon-Node4_1"],"Weapon-Edge22_1":["Weapon-Node1_1","Weapon-Node4_1"],"Weapon-Edge23_1":["Weapon-Node4_1","Weapon-Node2_1"],"Weapon-Edge4_2":["Weapon-Node3_2","Weapon-Node2_2"],"Weapon-Edge5_2":["Weapon-Node3_2","Weapon-Node1_2"],"Weapon-Edge6_2":["Weapon-Node2_2","Weapon-Node1_2"],"Weapon-Edge21_2":["Weapon-Node3_2","Weapon-Node4_2"],"Weapon-Edge22_2":["Weapon-Node1_2","Weapon-Node4_2"],"Weapon-Edge23_2":["Weapon-Node4_2","Weapon-Node2_2"],"Edge129":["NWrist_1","Weapon-Node2_1"],"Edge130":["NWrist_2","Weapon-Node2_2"],"Muscle115":["NChestS_1","NShoulder_1"],"Muscle116":["NStomachS_1","NChestS_1"],"Muscle117":["NHip_1","NStomachS_1"],"Muscle118":["NChestS_2","NShoulder_2"],"Muscle119":["NStomachS_2","NChestS_2"],"Muscle120":["NHip_2","NStomachS_2"],"EPelvisM":["NStomach","NPivot"],"EPelvisB":["NPelvisF","NPivot"],"EPelvisHS_2":["NHip_1","NPivot"],"EPelvisHS_1":["NHip_2","NPivot"],"Muscle130":["NKnee_2","NToe_2"],"Muscle131":["NKnee_1","NToe_1"],"Muscle132":["NKnee_2","NKnee_1"],"Muscle133":["NHip_2","NKnee_1"],"Muscle134":["NHip_1","NKnee_2"],"Muscle141":["NHip_2","NToe_2"],"Muscle142":["NHip_1","NToe_2"],"Muscle143":["NNeck","NToe_2"],"Muscle144":["NHip_1","NToe_1"],"Muscle145":["NHip_2","NToe_1"],"Muscle146":["NNeck","NToe_1"],"Muscle147":["NHeel_1","NToeTip_1"],"Muscle148":["NHeel_2","NToeTip_2"],"Muscle149":["NHip_1","NAnkle_1"],"Muscle150":["NHip_2","NAnkle_1"],"Muscle151":["NNeck","NAnkle_1"],"Muscle152":["NHip_2","NAnkle_2"],"Muscle153":["NHip_1","NAnkle_2"],"Muscle154":["NNeck","NAnkle_2"],"Muscle155":["NShoulder_1","NKnee_1"],"Muscle156":["NNeck","NKnee_1"],"Muscle157":["NKnee_2","NNeck"],"Muscle158":["NKnee_2","NShoulder_2"],"Muscle159":["NKnee_1","NHeel_1"],"Muscle160":["NKnee_2","NHeel_2"],"Muscle161":["NKnee_2","NToeS_2"],"Muscle162":["NKnee_1","NToeS_1"],"Muscle163":["NKnee_1","NToeTip_1"],"Muscle164":["NKnee_2","NToeTip_2"],"Muscle159-":["NNeck","NElbow_1"],"Muscle160-":["NShoulder_2","NElbow_1"],"Muscle161-":["NHip_1","NElbow_1"],"Muscle162-":["NElbow_2","NShoulder_1"],"Muscle163-":["NElbow_2","NNeck"],"Muscle164-":["NHip_2","NElbow_2"],"Muscle165":["NShoulder_2","NHip_2"],"Muscle166":["NHip_1","NShoulder_1"],"Muscle167":["NNeck","NHip_1"],"Muscle168":["NNeck","NHip_2"],"Muscle169":["NNeck","NPivot"],"Muscle170":["NTop","NShoulder_1"],"Muscle171":["NShoulder_2","NTop"],"Muscle172":["NHead","NShoulder_1"],"Muscle173":["NShoulder_2","NHead"],"Muscle174":["NPivot","NHead"],"Muscle175":["NTop","NNeck"],"Muscle176":["NHeadF","NNeck"],"Muscle177":["NShoulder_1","NWrist_1"],"Muscle178":["NWrist_2","NShoulder_2"],"Muscle179":["NHip_2","NWrist_2"],"Muscle180":["NHip_1","NWrist_1"],"Muscle181":["NWrist_2","NFingertips_2"],"Muscle182":["NWrist_1","NFingertips_1"],"Muscle183":["NElbow_1","NKnucklesS_1"],"Muscle184":["NElbow_1","NKnuckles_1"],"Muscle185":["NKnucklesS_2","NElbow_2"],"Muscle186":["NKnuckles_2","NElbow_2"],"Muscle187":["NStomachF","NPelvisF"],"Muscle188":["NChestF","NStomachF"],"Muscle189":["NChestF","NHeadF"],"Muscle190":["NStomach","NKnee_1"],"Muscle191":["NStomach","NKnee_2"],"Muscle192":["NChest","NKnee_1"],"Muscle193":["NChest","NKnee_2"],"Edge7_2":["NFingertipsS_2","NFingertips_2"],"Edge9_2":["NFingertipsS_2","NKnucklesS_2"],"Edge12_2":["NFingertipsSS_2","NFingertips_2"],"Edge15_2":["NFingertipsSS_2","NFingertipsS_2"],"Edge16_2":["NKnucklesS_2","MacroNode1_2"],"Edge17_2":["NWrist_2","MacroNode1_2"],"Edge18_2":["NKnuckles_2","NFingertipsS_2"],"Edge19_2":["NWrist_2","MacroNode2_2"],"Edge20_2":["MacroNode2_2","MacroNode3_2"],"Edge21_2":["MacroNode3_2","NKnuckles_2"],"Edge22_2":["MacroNode3_2","MacroNode4_2"],"Edge23_2":["MacroNode4_2","NFingertips_2"],"Edge24_2":["MacroNode4_2","MacroNode6_2"],"Edge25_2":["MacroNode6_2","NFingertipsSS_2"],"Edge26_2":["MacroNode5_2","NFingertipsSS_2"],"Edge27_2":["NFingertipsS_2","MacroNode5_2"],"Edge7_1":["NFingertipsS_1","NFingertips_1"],"Edge9_1":["NFingertipsS_1","NKnucklesS_1"],"Edge12_1":["NFingertipsSS_1","NFingertips_1"],"Edge15_1":["NFingertipsSS_1","NFingertipsS_1"],"Edge16_1":["NKnucklesS_1","MacroNode1_1"],"Edge17_1":["NWrist_1","MacroNode1_1"],"Edge18_1":["NKnuckles_1","NFingertipsS_1"],"Edge19_1":["NWrist_1","MacroNode2_1"],"Edge20_1":["MacroNode2_1","MacroNode3_1"],"Edge21_1":["MacroNode3_1","NKnuckles_1"],"Edge22_1":["MacroNode3_1","MacroNode4_1"],"Edge23_1":["MacroNode4_1","NFingertips_1"],"Edge24_1":["MacroNode4_1","MacroNode6_1"],"Edge25_1":["MacroNode6_1","NFingertipsSS_1"],"Edge26_1":["MacroNode5_1","NFingertipsSS_1"],"Edge27_1":["NFingertipsS_1","MacroNode5_1"]},"default_body":{"nodes":[{"n":"BODY-Node3","t":"Node","p":[-44.379,158.193,21.167],"cl":1},{"n":"BODY-Node5","t":"Node","p":[-25.167,154.365,39.793],"cl":1},{"n":"BODY-Node6","t":"Node","p":[6.754,167.341,39.091],"cl":1},{"n":"BODY-Node8","t":"Node","p":[11.374,193.202,18.082],"cl":1},{"n":"BODY-Node10","t":"Node","p":[-3.369,166.003,-7.391],"cl":1},{"n":"BODY-Node11","t":"Node","p":[26.106,169.505,42.43],"cl":1},{"n":"BODY-Node12","t":"Node","p":[-29.863,133.99,38.917],"cl":1},{"n":"BODY-Node13","t":"Node","p":[-27.538,144.185,39.336],"cl":1},{"n":"BODY-Node14","t":"Node","p":[16.643,167.005,40.438],"cl":1},{"n":"BODY-Node15","t":"Node","p":[-15.802,97.155,32.292],"cl":1},{"n":"BODY-Node16","t":"Node","p":[21.965,129.727,41.837],"cl":1},{"n":"BODY-Node17","t":"Node","p":[-26.855,129.726,47.94],"cl":1},{"n":"BODY-Node18","t":"Node","p":[-40.47,97.79,28.105],"cl":1},{"n":"BODY-Node19","t":"Node","p":[5.634,173.265,44.304],"cl":1},{"n":"BODY-Node20","t":"Node","p":[-1.747,134.166,48.398],"cl":1},{"n":"BODY-MacroNode1","t":"MacroNode","p":[-34.231,169.211,-2.332],"cl":0,"ch":["NStomach","NHip_1","NPelvisF","NHip_2"],"w":[0.30489,-0.40124,-0.22159,1.31793]},{"n":"BODY-MacroNode2","t":"MacroNode","p":[2.771,183.25,-7.0],"cl":0,"ch":["NStomach","NHip_1","NPelvisF","NHip_2"],"w":[0.34427,1.25392,0.03593,-0.63412]},{"n":"BODY-MacroNode3","t":"MacroNode","p":[-8.324,156.038,6.756],"cl":0,"ch":["NStomach","NHip_1","NPelvisF","NHip_2"],"w":[-0.73104,0.81949,0.0678,0.84375]},{"n":"BODY-MacroNode4","t":"MacroNode","p":[-17.899,172.92,-15.455],"cl":0,"ch":["NStomach","NHip_1","NPelvisF","NHip_2"],"w":[0.4204,0.83194,-1.11044,0.8581]}],"caps":[["Capsule_EFootS_1","EFootS_1",4.0,4.0,0.0,0.0],["Capsule_EFoot_1","EFoot_1",4.0,4.0,0.0,0.0],["Capsule_EFootS_2","EFootS_2",4.0,4.0,0.0,0.0],["Capsule_EToeC_1","EToeC_1",4.0,4.0,0.0,0.0],["Capsule_EFoot_2","EFoot_2",4.0,4.0,0.0,0.0],["Capsule_EHeel_2","EHeel_2",4.0,4.0,0.0,0.0],["Capsule_EToeS_1","EToeS_1",4.0,4.0,0.0,0.0],["Capsule_EHeep_1","EHeep_1",4.0,4.0,0.0,0.0],["Capsule_EInstepS_1","EInstepS_1",4.0,4.0,0.0,0.0],["Capsule_EToe_1","EToe_1",4.0,4.0,0.0,0.0],["Capsule_EInstep_1","EInstep_1",4.0,4.0,0.0,0.0],["Capsule_EToeC_2","EToeC_2",4.0,4.0,0.0,0.0],["Capsule_EInstepS_2","EInstepS_2",4.0,4.0,0.0,0.0],["Capsule_EInstep_2","EInstep_2",4.0,4.0,0.0,0.0],["Capsule_EToeS_2","EToeS_2",4.0,4.0,0.0,0.0],["Capsule_EToe_2","EToe_2",4.0,4.0,0.0,0.0],["Capsule_ECalf_1","ECalf_1",8.0,8.0,0.0,0.7],["Capsule_ECalf_2","ECalf_2",8.0,8.0,0.0,0.7],["Capsule-1_ECalf_1","ECalf_1",12.0,12.0,0.5,0.0],["Capsule-1_ECalf_2","ECalf_2",12.0,12.0,0.5,0.0],["Capsule_EThigh_1","EThigh_1",12.0,12.0,0.0,0.7],["Capsule_EThigh_2","EThigh_2",12.0,12.0,0.0,0.7],["Capsule-1_EThigh_1","EThigh_1",15.0,15.0,0.4,0.0],["Capsule-1_EThigh_2","EThigh_2",15.0,15.0,0.4,0.0],["Capsule_EGroin","EGroin",15.0,15.0,0.0,0.0],["Capsule_Muscle120","Muscle120",10.0,10.0,0.0,0.0],["Capsule_EPelvisM","EPelvisM",13.0,13.0,0.0,0.0],["Capsule_Muscle117","Muscle117",10.0,10.0,0.0,0.0],["Capsule_Muscle119","Muscle119",12.0,12.0,0.0,0.0],["Capsule_EStomach","EStomach",18.0,18.0,0.0,0.0],["Capsule_EArm_1","EArm_1",9.0,9.0,0.0,0.7],["Capsule-1_EForearm_1","EForearm_1",9.0,9.0,0.5,0.0],["Capsule_Muscle116","Muscle116",12.0,12.0,0.0,0.0],["Capsule_Edge20_2","Edge20_2",5.0,5.0,0.0,0.0],["Capsule_Edge24_2","Edge24_2",5.0,5.0,0.0,0.0],["Capsule_Edge22_2","Edge22_2",5.0,5.0,0.0,0.0],["Capsule_Edge19_2","Edge19_2",5.0,5.0,0.0,0.0],["Capsule_Edge25_2","Edge25_2",5.0,5.0,0.0,0.0],["Capsule_Edge23_2","Edge23_2",5.0,5.0,0.0,0.0],["Capsule_Edge21_2","Edge21_2",5.0,5.0,0.0,0.0],["Capsule-1_EForearm_2","EForearm_2",9.0,9.0,0.5,0.0],["Capsule_Edge12_2","Edge12_2",5.0,5.0,0.0,0.0],["Capsule_EFingers_2","EFingers_2",5.0,5.0,0.0,0.0],["Capsule_EForearm_2","EForearm_2",5.0,5.0,0.0,0.7],["Capsule_EHand_2","EHand_2",4.0,4.0,0.0,0.0],["Capsule_Edge26_2","Edge26_2",5.0,5.0,0.0,0.0],["Capsule_Edge7_2","Edge7_2",5.0,5.0,0.0,0.0],["Capsule_EForearm_1","EForearm_1",5.0,5.0,0.0,0.7],["Capsule_EFingersS_2","EFingersS_2",5.0,5.0,0.0,0.0],["Capsule_Edge27_2","Edge27_2",5.0,5.0,0.0,0.0],["Capsule_EHandS_2","EHandS_2",4.0,4.0,0.0,0.0],["Capsule_EHandC_2","EHandC_2",5.0,5.0,0.0,0.0],["Capsule_Edge17_2","Edge17_2",5.0,5.0,0.0,0.0],["Capsule_Edge20_1","Edge20_1",5.0,5.0,0.0,0.0],["Capsule_EArm_2","EArm_2",9.0,9.0,0.0,0.7],["Capsule_Edge19_1","Edge19_1",5.0,5.0,0.0,0.0],["Capsule_Edge9_2","Edge9_2",5.0,5.0,0.0,0.0],["Capsule_Edge16_2","Edge16_2",5.0,5.0,0.0,0.0],["Capsule_Edge22_1","Edge22_1",5.0,5.0,0.0,0.0],["Capsule_Edge21_1","Edge21_1",5.0,5.0,0.0,0.0],["Capsule_EHand_1","EHand_1",4.0,4.0,0.0,0.0],["Capsule_Edge24_1","Edge24_1",5.0,5.0,0.0,0.0],["Capsule_Muscle118","Muscle118",12.0,12.0,0.0,0.0],["Capsule_Edge23_1","Edge23_1",5.0,5.0,0.0,0.0],["Capsule_Edge25_1","Edge25_1",5.0,5.0,0.0,0.0],["Capsule_EFingers_1","EFingers_1",5.0,5.0,0.0,0.0],["Capsule_Edge17_1","Edge17_1",5.0,5.0,0.0,0.0],["Capsule-1_EArm_1","EArm_1",12.0,12.0,0.5,0.0],["Capsule_EChest","EChest",18.0,18.0,0.2,0.0],["Capsule_EHandS_1","EHandS_1",4.0,4.0,0.0,0.0],["Capsule_Edge12_1","Edge12_1",5.0,5.0,0.0,0.0],["Capsule_EHandC_1","EHandC_1",5.0,5.0,0.0,0.0],["Capsule_Edge7_1","Edge7_1",5.0,5.0,0.0,0.0],["Capsule_Edge26_1","Edge26_1",5.0,5.0,0.0,0.0],["Capsule_EFingersS_1","EFingersS_1",5.0,5.0,0.0,0.0],["Capsule_Muscle115","Muscle115",12.0,12.0,0.0,0.0],["Capsule_Edge27_1","Edge27_1",5.0,5.0,0.0,0.0],["Capsule_Edge16_1","Edge16_1",5.0,5.0,0.0,0.0],["Capsule_Edge9_1","Edge9_1",5.0,5.0,0.0,0.0],["Capsule-1_EArm_2","EArm_2",12.0,12.0,0.5,0.0],["Capsule_EClavicle_1","EClavicle_1",12.0,12.0,0.0,0.0],["Capsule_EClavicle_2","EClavicle_2",12.0,12.0,0.0,0.0]],"tris":[["NHeel_2","NToe_2","NAnkle_2"],["NHeel_1","NToe_1","NAnkle_1"],["NHeel_2","NToeS_2","NToe_2"],["NFingertipsSS_2","NFingertipsS_2","NFingertips_2"],["NToeS_2","NToe_2","NAnkle_2"],["NToeS_1","NToe_1","NHeel_1"],["NAnkle_2","BODY-Node18","BODY-Node17"],["BODY-Node15","NAnkle_2","BODY-Node12"],["NKnee_2","NAnkle_2","BODY-Node17"],["BODY-Node12","NAnkle_2","NKnee_2"],["BODY-Node13","BODY-Node12","NKnee_2"],["BODY-Node5","BODY-Node13","NKnee_2"],["NHip_2","BODY-Node5","NKnee_2"],["NHip_2","NKnee_2","BODY-Node3"],["NHip_2","BODY-MacroNode1","BODY-Node3"],["NHip_2","BODY-MacroNode3","BODY-Node5"],["NHip_1","BODY-MacroNode3","NHip_2"],["BODY-Node6","BODY-MacroNode3","NHip_1"],["NKnee_1","BODY-Node6","NHip_1"],["NKnee_1","BODY-Node14","BODY-Node6"],["NKnee_1","BODY-Node11","BODY-Node14"],["NAnkle_1","BODY-Node16","BODY-Node11"],["NKnee_1","NAnkle_1","BODY-Node11"],["BODY-Node19","NAnkle_1","NKnee_1"],["BODY-Node19","BODY-Node20","NAnkle_1"],["NHip_1","BODY-Node10","BODY-Node6"],["BODY-MacroNode4","NHip_1","BODY-Node10"],["BODY-Node5","NHip_2","BODY-Node10"],["NHip_2","BODY-Node10","BODY-MacroNode4"]]},"default_head":{"nodes":[{"n":"HEAD-Node111","t":"Node","p":[2.651,227.171,106.201],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.60706,-4.71185,2.47068,2.63411]},{"n":"HEAD-Node112","t":"Node","p":[2.651,227.184,90.039],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.61317,-3.24178,1.72818,1.90043]},{"n":"HEAD-Node117","t":"Node","p":[4.054,222.299,106.199],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.38602,-4.70922,2.51466,2.80854]},{"n":"HEAD-Node118","t":"Node","p":[4.054,222.312,90.037],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.39214,-3.23916,1.77216,2.07486]},{"n":"HEAD-Node123","t":"Node","p":[-4.034,220.348,102.392],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.29625,-4.35717,2.74947,2.31145]},{"n":"HEAD-Node124","t":"Node","p":[-4.034,220.36,88.24],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.30163,-3.06993,2.0993,1.669]},{"n":"HEAD-Node129","t":"Node","p":[-2.943,225.438,102.393],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.52793,-4.36123,2.58761,2.24569]},{"n":"HEAD-Node130","t":"Node","p":[-2.943,225.45,88.242],"cl":1,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.53331,-3.07408,1.93748,1.60329]},{"n":"HEAD-MacroNode1","t":"MacroNode","p":[0.537,204.675,61.962],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.40099,-0.6719,1.03198,1.04091]},{"n":"HEAD-MacroNode2","t":"MacroNode","p":[0.537,235.782,43.419],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.01928,0.99418,-0.50691,-0.50655]},{"n":"HEAD-MacroNode3","t":"MacroNode","p":[0.537,220.036,74.844],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.29284,-1.85377,1.28414,1.2768]},{"n":"HEAD-MacroNode4","t":"MacroNode","p":[12.781,220.279,58.288],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.31318,-0.35478,-0.03647,1.07807]},{"n":"HEAD-MacroNode5","t":"MacroNode","p":[-11.708,220.279,58.288],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.3059,-0.3412,1.07336,-0.03806]},{"n":"HEAD-MacroNode6","t":"MacroNode","p":[0.537,218.534,39.921],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.23652,1.32377,-0.28646,-0.27382]},{"n":"HEAD-MacroNode7","t":"MacroNode","p":[13.137,231.387,53.836],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.8197,0.04264,-0.50248,0.64014]},{"n":"HEAD-MacroNode8","t":"MacroNode","p":[-12.064,231.387,53.836],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.8122,0.05661,0.63959,-0.5084]},{"n":"HEAD-MacroNode9","t":"MacroNode","p":[6.924,230.852,41.661],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.79771,1.1538,-0.76817,-0.18335]},{"n":"HEAD-MacroNode10","t":"MacroNode","p":[-5.85,230.852,41.661],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.79391,1.16089,-0.18928,-0.76552]},{"n":"HEAD-MacroNode11","t":"MacroNode","p":[9.278,233.035,67.756],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.8887,-1.22244,0.27525,1.05849]},{"n":"HEAD-MacroNode12","t":"MacroNode","p":[-8.205,233.035,67.755],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.88349,-1.21273,1.06754,0.26171]},{"n":"HEAD-MacroNode13","t":"MacroNode","p":[9.395,203.736,51.751],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.43754,0.25259,0.18236,1.00259]},{"n":"HEAD-MacroNode14","t":"MacroNode","p":[-8.32,203.734,51.748],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.44288,0.26275,0.98503,0.1951]},{"n":"HEAD-MacroNode15","t":"MacroNode","p":[0.537,236.263,66.786],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.03317,-1.13158,0.55555,0.54286]},{"n":"HEAD-MacroNode16","t":"MacroNode","p":[10.532,214.649,48.629],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.05989,0.52873,-0.25367,0.66505]},{"n":"HEAD-MacroNode17","t":"MacroNode","p":[-9.458,214.649,48.629],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.05395,0.53982,0.65226,-0.24602]},{"n":"HEAD-MacroNode18","t":"MacroNode","p":[0.537,200.091,40.376],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.60196,1.2946,0.14194,0.16542]},{"n":"HEAD-MacroNode19","t":"MacroNode","p":[0.537,226.334,78.332],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.5779,-2.17517,1.30515,1.29212]},{"n":"HEAD-MacroNode20","t":"MacroNode","p":[10.167,219.154,72.055],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.25657,-1.60484,0.73911,1.60916]},{"n":"HEAD-MacroNode21","t":"MacroNode","p":[-9.093,219.154,72.055],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.25084,-1.59415,1.61197,0.73134]},{"n":"HEAD-MacroNode22","t":"MacroNode","p":[10.897,237.073,54.709],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.07719,-0.03934,-0.4865,0.44865]},{"n":"HEAD-MacroNode23","t":"MacroNode","p":[-9.824,237.073,54.709],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.07102,-0.02784,0.45256,-0.49574]},{"n":"HEAD-MacroNode24","t":"MacroNode","p":[8.116,208.733,64.595],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.21517,-0.9183,0.71973,1.41374]},{"n":"HEAD-MacroNode25","t":"MacroNode","p":[7.37,209.298,44.856],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.18296,0.87717,-0.1654,0.47118]},{"n":"HEAD-MacroNode26","t":"MacroNode","p":[-6.296,209.298,44.856],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.18702,0.88475,0.45393,-0.15166]},{"n":"HEAD-MacroNode27","t":"MacroNode","p":[12.89,225.321,67.329],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.53928,-1.18054,0.2624,1.37887]},{"n":"HEAD-MacroNode28","t":"MacroNode","p":[-11.817,225.32,67.329],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.53192,-1.16684,1.38211,0.25282]},{"n":"HEAD-MacroNode29","t":"MacroNode","p":[0.537,199.358,46.295],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.63731,0.75669,0.42997,0.45065]},{"n":"HEAD-MacroNode30","t":"MacroNode","p":[5.687,236.256,73.675],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.032,-1.76101,0.63866,1.09036]},{"n":"HEAD-MacroNode31","t":"MacroNode","p":[-4.584,236.267,73.693],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.02947,-1.75696,1.1047,0.62279]},{"n":"HEAD-MacroNode32","t":"MacroNode","p":[10.016,223.919,47.533],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.48146,0.62257,-0.48542,0.38139]},{"n":"HEAD-MacroNode33","t":"MacroNode","p":[-8.942,223.919,47.533],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.47583,0.63308,0.37371,-0.48261]},{"n":"HEAD-MacroNode34","t":"MacroNode","p":[12.25,215.404,59.658],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.09094,-0.4759,0.15829,1.22667]},{"n":"HEAD-MacroNode35","t":"MacroNode","p":[-11.176,215.404,59.658],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.08397,-0.4629,1.21991,0.15902]},{"n":"HEAD-MacroNode36","t":"MacroNode","p":[0.537,238.94,61.196],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.15675,-0.62483,0.23966,0.22842]},{"n":"HEAD-MacroNode37","t":"MacroNode","p":[11.836,215.115,63.592],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.07634,-0.83334,0.3641,1.3929]},{"n":"HEAD-MacroNode38","t":"MacroNode","p":[-10.762,215.112,63.593],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.06951,-0.82086,1.38828,0.36307]},{"n":"HEAD-MacroNode39","t":"MacroNode","p":[0.537,231.629,40.859],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.83139,1.22982,-0.53273,-0.52847]},{"n":"HEAD-MacroNode40","t":"MacroNode","p":[0.537,224.022,75.151],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.47391,-1.88431,1.21015,1.20025]},{"n":"HEAD-MacroNode41","t":"MacroNode","p":[5.288,220.864,41.138],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.34338,1.2089,-0.49735,-0.05493]},{"n":"HEAD-MacroNode42","t":"MacroNode","p":[-4.214,220.864,41.138],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.34055,1.21417,-0.06672,-0.48799]},{"n":"HEAD-MacroNode43","t":"MacroNode","p":[9.499,227.542,70.629],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.63811,-1.48028,0.51853,1.32364]},{"n":"HEAD-MacroNode44","t":"MacroNode","p":[-8.426,227.542,70.629],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.63278,-1.47036,1.33089,0.50669]},{"n":"HEAD-MacroNode45","t":"MacroNode","p":[0.537,210.182,38.822],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.14278,1.4293,-0.15239,-0.13413]},{"n":"HEAD-MacroNode46","t":"MacroNode","p":[11.132,211.065,54.379],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.1048,0.00775,0.06239,1.03466]},{"n":"HEAD-MacroNode47","t":"MacroNode","p":[-10.058,211.065,54.379],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.1111,0.0195,1.0227,0.0689]},{"n":"HEAD-MacroNode48","t":"MacroNode","p":[9.202,236.932,50.233],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.0718,0.36882,-0.61209,0.17147]},{"n":"HEAD-MacroNode49","t":"MacroNode","p":[-8.127,236.932,50.232],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.06664,0.37859,0.17318,-0.6184]},{"n":"HEAD-MacroNode50","t":"MacroNode","p":[10.901,209.66,58.502],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.17014,-0.36624,0.29325,1.24313]},{"n":"HEAD-MacroNode51","t":"MacroNode","p":[-9.828,209.66,58.502],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.17631,-0.35468,1.23262,0.29838]},{"n":"HEAD-MacroNode52","t":"MacroNode","p":[2.971,217.619,42.384],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.1948,1.09898,-0.26344,-0.03035]},{"n":"HEAD-MacroNode53","t":"MacroNode","p":[-1.897,217.619,42.384],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.19336,1.10168,-0.04282,-0.25222]},{"n":"HEAD-MacroNode54","t":"MacroNode","p":[6.938,224.568,73.451],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.50121,-1.73359,0.82994,1.40245]},{"n":"HEAD-MacroNode55","t":"MacroNode","p":[-5.864,224.568,73.451],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.4974,-1.72651,1.41011,0.819]},{"n":"HEAD-MacroNode56","t":"MacroNode","p":[1.458,212.291,36.531],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.04584,1.63573,-0.34595,-0.24395]},{"n":"HEAD-MacroNode57","t":"MacroNode","p":[13.115,231.153,61.659],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.80639,-0.66884,-0.13702,0.99946]},{"n":"HEAD-MacroNode58","t":"MacroNode","p":[-12.041,231.153,61.659],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.79891,-0.65489,1.00305,-0.14707]},{"n":"HEAD-MacroNode59","t":"MacroNode","p":[0.537,210.974,67.743],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.11665,-1.20187,1.15827,1.16025]},{"n":"HEAD-MacroNode60","t":"MacroNode","p":[6.408,226.767,42.668],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.61154,1.06522,-0.60829,-0.06847]},{"n":"HEAD-MacroNode61","t":"MacroNode","p":[-5.334,226.767,42.668],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.60805,1.07173,-0.07617,-0.60361]},{"n":"HEAD-MacroNode62","t":"MacroNode","p":[-7.042,208.732,64.594],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.21975,-0.90974,1.40665,0.72284]},{"n":"HEAD-MacroNode63","t":"MacroNode","p":[0.537,233.471,77.429],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.9026,-2.0978,1.10601,1.08919]},{"n":"HEAD-MacroNode64","t":"MacroNode","p":[13.09,224.014,55.712],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.48393,-0.12313,-0.25129,0.89049]},{"n":"HEAD-MacroNode65","t":"MacroNode","p":[-12.017,224.014,55.712],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.47646,-0.10921,0.88655,-0.25379]},{"n":"HEAD-MacroNode66","t":"MacroNode","p":[8.401,216.374,44.792],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.13897,0.87776,-0.37142,0.35469]},{"n":"HEAD-MacroNode67","t":"MacroNode","p":[-7.328,216.374,44.792],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.13429,0.88648,0.34139,-0.36216]},{"n":"HEAD-MacroNode68","t":"MacroNode","p":[0.537,237.328,49.114],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.0876,0.47521,-0.27957,-0.28324]},{"n":"HEAD-MacroNode69","t":"MacroNode","p":[9.255,220.205,44.424],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.31351,0.90825,-0.51168,0.28992]},{"n":"HEAD-MacroNode70","t":"MacroNode","p":[-8.181,220.205,44.424],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.30832,0.91792,0.27851,-0.50475]},{"n":"HEAD-MacroNode71","t":"MacroNode","p":[0.537,238.913,54.158],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.15794,0.01533,-0.08295,-0.09033]},{"n":"HEAD-MacroNode72","t":"MacroNode","p":[9.321,204.835,56.929],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.3894,-0.21907,0.3992,1.20927]},{"n":"HEAD-MacroNode73","t":"MacroNode","p":[-8.255,204.844,56.94],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.39421,-0.21035,1.19604,0.40852]},{"n":"HEAD-MacroNode74","t":"MacroNode","p":[5.651,238.603,58.417],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.1439,-0.37466,-0.11229,0.34305]},{"n":"HEAD-MacroNode75","t":"MacroNode","p":[-4.578,238.603,58.416],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.14085,-0.36897,0.35126,-0.12315]},{"n":"HEAD-MacroNode76","t":"MacroNode","p":[6.533,234.936,68.768],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.97396,-1.31428,0.40411,0.9362]},{"n":"HEAD-MacroNode77","t":"MacroNode","p":[-5.46,234.936,68.768],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.97039,-1.30763,0.94764,0.3896]},{"n":"HEAD-MacroNode78","t":"MacroNode","p":[5.918,226.456,76.584],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.58566,-2.01925,0.97831,1.45528]},{"n":"HEAD-MacroNode79","t":"MacroNode","p":[-4.844,226.457,76.584],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.58247,-2.0133,1.46605,0.96477]},{"n":"HEAD-MacroNode80","t":"MacroNode","p":[4.923,200.648,49.057],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.57829,0.50221,0.32951,0.74658]},{"n":"HEAD-MacroNode81","t":"MacroNode","p":[-3.826,200.641,49.073],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.58122,0.50558,0.72692,0.34872]},{"n":"HEAD-MacroNode82","t":"MacroNode","p":[12.99,219.855,62.235],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.2926,-0.71368,0.14476,1.27631]},{"n":"HEAD-MacroNode83","t":"MacroNode","p":[-11.916,219.855,62.235],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.28519,-0.69985,1.27345,0.14121]},{"n":"HEAD-MacroNode84","t":"MacroNode","p":[14.543,216.774,62.254],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.15304,-0.71423,0.1433,1.41789]},{"n":"HEAD-MacroNode85","t":"MacroNode","p":[-13.469,216.774,62.254],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.14471,-0.69869,1.41279,0.1412]},{"n":"HEAD-MacroNode86","t":"MacroNode","p":[12.835,211.386,59.339],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.09139,-0.44454,0.20589,1.33005]},{"n":"HEAD-MacroNode87","t":"MacroNode","p":[-11.761,211.386,59.339],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.09871,-0.43092,1.32057,0.20906]},{"n":"HEAD-MacroNode88","t":"MacroNode","p":[2.992,211.421,40.193],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.08619,1.30242,-0.22808,0.01185]},{"n":"HEAD-MacroNode89","t":"MacroNode","p":[-1.918,211.421,40.193],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.08765,1.30514,-0.00555,-0.21195]},{"n":"HEAD-MacroNode90","t":"MacroNode","p":[9.864,214.926,69.093],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.06529,-1.33247,0.71023,1.55695]},{"n":"HEAD-MacroNode91","t":"MacroNode","p":[-8.791,214.924,69.092],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.05966,-1.32199,1.55565,0.70668]},{"n":"HEAD-MacroNode92","t":"MacroNode","p":[3.646,207.188,40.699],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.27857,1.25881,-0.14095,0.16071]},{"n":"HEAD-MacroNode93","t":"MacroNode","p":[5.544,202.195,43.231],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.5058,1.03073,-0.00034,0.4754]},{"n":"HEAD-MacroNode94","t":"MacroNode","p":[4.32,234.959,43.414],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.98302,0.99315,-0.66044,-0.31573]},{"n":"HEAD-MacroNode95","t":"MacroNode","p":[-3.241,234.959,43.411],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.98078,0.99755,-0.31789,-0.66043]},{"n":"HEAD-MacroNode96","t":"MacroNode","p":[13.88,226.685,59.791],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.60418,-0.49632,-0.15877,1.05091]},{"n":"HEAD-MacroNode97","t":"MacroNode","p":[-12.806,226.685,59.791],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.59624,-0.48152,1.05059,-0.16531]},{"n":"HEAD-MacroNode98","t":"MacroNode","p":[0.537,228.328,40.534],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.68145,1.26156,-0.47472,-0.4683]},{"n":"HEAD-MacroNode99","t":"MacroNode","p":[10.188,236.345,60.255],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.04199,-0.54291,-0.18358,0.6845]},{"n":"HEAD-MacroNode100","t":"MacroNode","p":[-9.114,236.345,60.255],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[1.03625,-0.5322,0.69119,-0.19523]},{"n":"HEAD-MacroNode101","t":"MacroNode","p":[-0.385,212.291,36.531],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.04638,1.63675,-0.26242,-0.32795]},{"n":"HEAD-MacroNode102","t":"MacroNode","p":[0.537,201.438,39.6],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.54049,1.3643,0.07655,0.09964]},{"n":"HEAD-MacroNode103","t":"MacroNode","p":[7.386,234.103,74.53],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.93436,-1.83827,0.6485,1.2554]},{"n":"HEAD-MacroNode104","t":"MacroNode","p":[-6.312,234.103,74.529],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.93027,-1.83061,1.26925,0.63108]},{"n":"HEAD-MacroNode105","t":"MacroNode","p":[-4.47,202.195,43.231],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.50877,1.03629,0.45346,0.01903]},{"n":"HEAD-MacroNode106","t":"MacroNode","p":[0.537,207.24,39.77],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.27682,1.34495,-0.04382,-0.02431]},{"n":"HEAD-MacroNode107","t":"MacroNode","p":[-2.573,207.188,40.699],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[-0.28042,1.26226,0.14088,-0.12272]},{"n":"HEAD-MacroNode108","t":"MacroNode","p":[2.651,227.196,73.877],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.61926,-1.77171,0.98569,1.16675]},{"n":"HEAD-MacroNode109","t":"MacroNode","p":[3.893,224.182,73.979],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.48258,-1.77967,1.00068,1.29642]},{"n":"HEAD-MacroNode110","t":"MacroNode","p":[-3.965,222.661,73.031],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.41141,-1.68807,1.34687,0.92979]},{"n":"HEAD-MacroNode111","t":"MacroNode","p":[-2.943,225.461,74.09],"cl":0,"ch":["NTop","NHeadF","NHeadS_1","NHeadS_2"],"w":[0.53863,-1.78686,1.28735,0.96088]}],"caps":[["Capsule_ENeck","ENeck",10.0,8.0,0.0,0.0],["Capsule_EHead","EHead",13.0,13.0,0.0,0.5]],"tris":[["HEAD-MacroNode20","HEAD-MacroNode27","HEAD-MacroNode37"],["HEAD-MacroNode21","HEAD-MacroNode38","HEAD-MacroNode28"],["HEAD-MacroNode32","HEAD-MacroNode16","HEAD-MacroNode4"],["HEAD-MacroNode33","HEAD-MacroNode5","HEAD-MacroNode17"],["HEAD-MacroNode24","HEAD-MacroNode72","HEAD-MacroNode1"],["HEAD-MacroNode62","HEAD-MacroNode1","HEAD-MacroNode73"],["HEAD-MacroNode1","HEAD-MacroNode72","HEAD-MacroNode80"],["HEAD-MacroNode1","HEAD-MacroNode81","HEAD-MacroNode73"],["HEAD-MacroNode32","HEAD-MacroNode4","HEAD-MacroNode64"],["HEAD-MacroNode57","HEAD-MacroNode11","HEAD-MacroNode99"],["HEAD-MacroNode33","HEAD-MacroNode65","HEAD-MacroNode5"],["HEAD-MacroNode58","HEAD-MacroNode100","HEAD-MacroNode12"],["HEAD-MacroNode7","HEAD-MacroNode48","HEAD-MacroNode9"],["HEAD-MacroNode6","HEAD-MacroNode41","HEAD-MacroNode98"],["HEAD-MacroNode8","HEAD-MacroNode10","HEAD-MacroNode49"],["HEAD-MacroNode6","HEAD-MacroNode98","HEAD-MacroNode42"],["HEAD-MacroNode43","HEAD-MacroNode27","HEAD-MacroNode20"],["HEAD-MacroNode44","HEAD-MacroNode21","HEAD-MacroNode28"],["HEAD-MacroNode31","HEAD-MacroNode30","HEAD-MacroNode63"],["HEAD-MacroNode31","HEAD-MacroNode15","HEAD-MacroNode30"],["HEAD-MacroNode46","HEAD-MacroNode25","HEAD-MacroNode13"],["HEAD-MacroNode37","HEAD-MacroNode50","HEAD-MacroNode24"],["HEAD-MacroNode47","HEAD-MacroNode14","HEAD-MacroNode26"],["HEAD-MacroNode38","HEAD-MacroNode62","HEAD-MacroNode51"],["HEAD-MacroNode95","HEAD-MacroNode49","HEAD-MacroNode10"],["HEAD-MacroNode94","HEAD-MacroNode9","HEAD-MacroNode48"],["HEAD-MacroNode25","HEAD-MacroNode46","HEAD-MacroNode16"],["HEAD-MacroNode52","HEAD-MacroNode66","HEAD-MacroNode41"],["HEAD-MacroNode26","HEAD-MacroNode17","HEAD-MacroNode47"],["HEAD-MacroNode53","HEAD-MacroNode42","HEAD-MacroNode67"],["HEAD-MacroNode107","HEAD-MacroNode67","HEAD-MacroNode26"],["HEAD-MacroNode92","HEAD-MacroNode25","HEAD-MacroNode66"],["HEAD-MacroNode44","HEAD-MacroNode79","HEAD-MacroNode55"],["HEAD-MacroNode43","HEAD-MacroNode54","HEAD-MacroNode78"],["HEAD-MacroNode40","HEAD-MacroNode78","HEAD-MacroNode54"],["HEAD-MacroNode59","HEAD-MacroNode3","HEAD-MacroNode20"],["HEAD-MacroNode20","HEAD-MacroNode90","HEAD-MacroNode59"],["HEAD-MacroNode40","HEAD-MacroNode55","HEAD-MacroNode79"],["HEAD-MacroNode21","HEAD-MacroNode3","HEAD-MacroNode59"],["HEAD-MacroNode59","HEAD-MacroNode91","HEAD-MacroNode21"],["HEAD-MacroNode74","HEAD-MacroNode99","HEAD-MacroNode76"],["HEAD-MacroNode94","HEAD-MacroNode48","HEAD-MacroNode68"],["HEAD-MacroNode75","HEAD-MacroNode77","HEAD-MacroNode100"],["HEAD-MacroNode95","HEAD-MacroNode68","HEAD-MacroNode49"],["HEAD-MacroNode90","HEAD-MacroNode20","HEAD-MacroNode37"],["HEAD-MacroNode91","HEAD-MacroNode38","HEAD-MacroNode21"],["HEAD-MacroNode80","HEAD-MacroNode13","HEAD-MacroNode93"],["HEAD-MacroNode93","HEAD-MacroNode102","HEAD-MacroNode18"],["HEAD-MacroNode105","HEAD-MacroNode14","HEAD-MacroNode81"],["HEAD-MacroNode18","HEAD-MacroNode102","HEAD-MacroNode105"],["HEAD-MacroNode96","HEAD-MacroNode82","HEAD-MacroNode27"],["HEAD-MacroNode57","HEAD-MacroNode22","HEAD-MacroNode7"],["HEAD-MacroNode97","HEAD-MacroNode28","HEAD-MacroNode83"],["HEAD-MacroNode58","HEAD-MacroNode8","HEAD-MacroNode23"],["HEAD-MacroNode15","HEAD-MacroNode76","HEAD-MacroNode30"],["HEAD-MacroNode11","HEAD-MacroNode27","HEAD-MacroNode43"],["HEAD-MacroNode15","HEAD-MacroNode31","HEAD-MacroNode77"],["HEAD-MacroNode12","HEAD-MacroNode44","HEAD-MacroNode28"],["HEAD-MacroNode9","HEAD-MacroNode32","HEAD-MacroNode7"],["HEAD-MacroNode60","HEAD-MacroNode9","HEAD-MacroNode98"],["HEAD-MacroNode10","HEAD-MacroNode8","HEAD-MacroNode33"],["HEAD-MacroNode61","HEAD-MacroNode98","HEAD-MacroNode10"],["HEAD-MacroNode16","HEAD-MacroNode46","HEAD-MacroNode4"],["HEAD-MacroNode27","HEAD-MacroNode82","HEAD-MacroNode37"],["HEAD-MacroNode17","HEAD-MacroNode5","HEAD-MacroNode47"],["HEAD-MacroNode28","HEAD-MacroNode38","HEAD-MacroNode83"],["HEAD-MacroNode77","HEAD-MacroNode75","HEAD-MacroNode36"],["HEAD-MacroNode36","HEAD-MacroNode15","HEAD-MacroNode77"],["HEAD-MacroNode76","HEAD-MacroNode15","HEAD-MacroNode36"],["HEAD-MacroNode36","HEAD-MacroNode74","HEAD-MacroNode76"],["HEAD-MacroNode37","HEAD-MacroNode82","HEAD-MacroNode84"],["HEAD-MacroNode37","HEAD-MacroNode86","HEAD-MacroNode50"],["HEAD-MacroNode38","HEAD-MacroNode85","HEAD-MacroNode83"],["HEAD-MacroNode38","HEAD-MacroNode51","HEAD-MacroNode87"],["HEAD-MacroNode39","HEAD-MacroNode9","HEAD-MacroNode94"],["HEAD-MacroNode39","HEAD-MacroNode95","HEAD-MacroNode10"],["HEAD-MacroNode3","HEAD-MacroNode40","HEAD-MacroNode54"],["HEAD-MacroNode3","HEAD-MacroNode55","HEAD-MacroNode40"],["HEAD-MacroNode98","HEAD-MacroNode41","HEAD-MacroNode60"],["HEAD-MacroNode69","HEAD-MacroNode60","HEAD-MacroNode41"],["HEAD-MacroNode98","HEAD-MacroNode61","HEAD-MacroNode42"],["HEAD-MacroNode70","HEAD-MacroNode42","HEAD-MacroNode61"],["HEAD-MacroNode103","HEAD-MacroNode11","HEAD-MacroNode43"],["HEAD-MacroNode43","HEAD-MacroNode78","HEAD-MacroNode103"],["HEAD-MacroNode104","HEAD-MacroNode79","HEAD-MacroNode44"],["HEAD-MacroNode44","HEAD-MacroNode12","HEAD-MacroNode104"],["HEAD-MacroNode89","HEAD-MacroNode53","HEAD-MacroNode67"],["HEAD-MacroNode88","HEAD-MacroNode66","HEAD-MacroNode52"],["HEAD-MacroNode4","HEAD-MacroNode46","HEAD-MacroNode34"],["HEAD-MacroNode86","HEAD-MacroNode46","HEAD-MacroNode50"],["HEAD-MacroNode5","HEAD-MacroNode35","HEAD-MacroNode47"],["HEAD-MacroNode87","HEAD-MacroNode51","HEAD-MacroNode47"],["HEAD-MacroNode22","HEAD-MacroNode74","HEAD-MacroNode48"],["HEAD-MacroNode48","HEAD-MacroNode7","HEAD-MacroNode22"],["HEAD-MacroNode23","HEAD-MacroNode49","HEAD-MacroNode75"],["HEAD-MacroNode49","HEAD-MacroNode23","HEAD-MacroNode8"],["HEAD-MacroNode50","HEAD-MacroNode46","HEAD-MacroNode13"],["HEAD-MacroNode72","HEAD-MacroNode13","HEAD-MacroNode80"],["HEAD-MacroNode51","HEAD-MacroNode14","HEAD-MacroNode47"],["HEAD-MacroNode73","HEAD-MacroNode81","HEAD-MacroNode14"],["HEAD-MacroNode6","HEAD-MacroNode52","HEAD-MacroNode41"],["HEAD-MacroNode56","HEAD-MacroNode52","HEAD-MacroNode6"],["HEAD-MacroNode6","HEAD-MacroNode42","HEAD-MacroNode53"],["HEAD-MacroNode101","HEAD-MacroNode6","HEAD-MacroNode53"],["HEAD-MacroNode43","HEAD-MacroNode20","HEAD-MacroNode54"],["HEAD-MacroNode54","HEAD-MacroNode20","HEAD-MacroNode3"],["HEAD-MacroNode44","HEAD-MacroNode55","HEAD-MacroNode21"],["HEAD-MacroNode55","HEAD-MacroNode3","HEAD-MacroNode21"],["HEAD-MacroNode52","HEAD-MacroNode56","HEAD-MacroNode88"],["HEAD-MacroNode53","HEAD-MacroNode89","HEAD-MacroNode101"],["HEAD-MacroNode57","HEAD-MacroNode96","HEAD-MacroNode27"],["HEAD-MacroNode57","HEAD-MacroNode27","HEAD-MacroNode11"],["HEAD-MacroNode58","HEAD-MacroNode28","HEAD-MacroNode97"],["HEAD-MacroNode58","HEAD-MacroNode12","HEAD-MacroNode28"],["HEAD-MacroNode59","HEAD-MacroNode1","HEAD-MacroNode62"],["HEAD-MacroNode59","HEAD-MacroNode24","HEAD-MacroNode1"],["HEAD-MacroNode69","HEAD-MacroNode32","HEAD-MacroNode60"],["HEAD-MacroNode9","HEAD-MacroNode60","HEAD-MacroNode32"],["HEAD-MacroNode70","HEAD-MacroNode61","HEAD-MacroNode33"],["HEAD-MacroNode10","HEAD-MacroNode33","HEAD-MacroNode61"],["HEAD-MacroNode90","HEAD-MacroNode24","HEAD-MacroNode59"],["HEAD-MacroNode91","HEAD-MacroNode59","HEAD-MacroNode62"],["HEAD-MacroNode64","HEAD-MacroNode7","HEAD-MacroNode32"],["HEAD-MacroNode7","HEAD-MacroNode96","HEAD-MacroNode57"],["HEAD-MacroNode65","HEAD-MacroNode33","HEAD-MacroNode8"],["HEAD-MacroNode8","HEAD-MacroNode58","HEAD-MacroNode97"],["HEAD-MacroNode63","HEAD-MacroNode103","HEAD-MacroNode78"],["HEAD-MacroNode78","HEAD-MacroNode19","HEAD-MacroNode63"],["HEAD-MacroNode40","HEAD-MacroNode19","HEAD-MacroNode78"],["HEAD-MacroNode40","HEAD-MacroNode79","HEAD-MacroNode19"],["HEAD-MacroNode16","HEAD-MacroNode66","HEAD-MacroNode25"],["HEAD-MacroNode69","HEAD-MacroNode16","HEAD-MacroNode32"],["HEAD-MacroNode17","HEAD-MacroNode26","HEAD-MacroNode67"],["HEAD-MacroNode70","HEAD-MacroNode33","HEAD-MacroNode17"],["HEAD-MacroNode48","HEAD-MacroNode74","HEAD-MacroNode71"],["HEAD-MacroNode71","HEAD-MacroNode68","HEAD-MacroNode48"],["HEAD-MacroNode49","HEAD-MacroNode68","HEAD-MacroNode71"],["HEAD-MacroNode71","HEAD-MacroNode75","HEAD-MacroNode49"],["HEAD-MacroNode66","HEAD-MacroNode16","HEAD-MacroNode69"],["HEAD-MacroNode66","HEAD-MacroNode69","HEAD-MacroNode41"],["HEAD-MacroNode67","HEAD-MacroNode70","HEAD-MacroNode17"],["HEAD-MacroNode67","HEAD-MacroNode42","HEAD-MacroNode70"],["HEAD-MacroNode50","HEAD-MacroNode72","HEAD-MacroNode24"],["HEAD-MacroNode13","HEAD-MacroNode72","HEAD-MacroNode50"],["HEAD-MacroNode51","HEAD-MacroNode62","HEAD-MacroNode73"],["HEAD-MacroNode14","HEAD-MacroNode51","HEAD-MacroNode73"],["HEAD-MacroNode74","HEAD-MacroNode36","HEAD-MacroNode71"],["HEAD-MacroNode75","HEAD-MacroNode71","HEAD-MacroNode36"],["HEAD-MacroNode99","HEAD-MacroNode11","HEAD-MacroNode76"],["HEAD-MacroNode11","HEAD-MacroNode30","HEAD-MacroNode76"],["HEAD-MacroNode100","HEAD-MacroNode77","HEAD-MacroNode12"],["HEAD-MacroNode12","HEAD-MacroNode77","HEAD-MacroNode31"],["HEAD-MacroNode79","HEAD-MacroNode104","HEAD-MacroNode63"],["HEAD-MacroNode63","HEAD-MacroNode19","HEAD-MacroNode79"],["HEAD-MacroNode1","HEAD-MacroNode80","HEAD-MacroNode29"],["HEAD-MacroNode18","HEAD-MacroNode29","HEAD-MacroNode80"],["HEAD-MacroNode81","HEAD-MacroNode1","HEAD-MacroNode29"],["HEAD-MacroNode18","HEAD-MacroNode81","HEAD-MacroNode29"],["HEAD-MacroNode82","HEAD-MacroNode4","HEAD-MacroNode84"],["HEAD-MacroNode82","HEAD-MacroNode64","HEAD-MacroNode4"],["HEAD-MacroNode83","HEAD-MacroNode85","HEAD-MacroNode5"],["HEAD-MacroNode83","HEAD-MacroNode5","HEAD-MacroNode65"],["HEAD-MacroNode86","HEAD-MacroNode37","HEAD-MacroNode84"],["HEAD-MacroNode34","HEAD-MacroNode84","HEAD-MacroNode4"],["HEAD-MacroNode87","HEAD-MacroNode85","HEAD-MacroNode38"],["HEAD-MacroNode35","HEAD-MacroNode5","HEAD-MacroNode85"],["HEAD-MacroNode86","HEAD-MacroNode34","HEAD-MacroNode46"],["HEAD-MacroNode34","HEAD-MacroNode86","HEAD-MacroNode84"],["HEAD-MacroNode87","HEAD-MacroNode47","HEAD-MacroNode35"],["HEAD-MacroNode35","HEAD-MacroNode85","HEAD-MacroNode87"],["HEAD-MacroNode88","HEAD-MacroNode56","HEAD-MacroNode45"],["HEAD-MacroNode92","HEAD-MacroNode106","HEAD-MacroNode102"],["HEAD-MacroNode89","HEAD-MacroNode45","HEAD-MacroNode101"],["HEAD-MacroNode102","HEAD-MacroNode106","HEAD-MacroNode107"],["HEAD-MacroNode90","HEAD-MacroNode37","HEAD-MacroNode24"],["HEAD-MacroNode91","HEAD-MacroNode62","HEAD-MacroNode38"],["HEAD-MacroNode92","HEAD-MacroNode88","HEAD-MacroNode45"],["HEAD-MacroNode88","HEAD-MacroNode92","HEAD-MacroNode66"],["HEAD-MacroNode107","HEAD-MacroNode45","HEAD-MacroNode89"],["HEAD-MacroNode89","HEAD-MacroNode67","HEAD-MacroNode107"],["HEAD-MacroNode92","HEAD-MacroNode93","HEAD-MacroNode25"],["HEAD-MacroNode93","HEAD-MacroNode13","HEAD-MacroNode25"],["HEAD-MacroNode107","HEAD-MacroNode26","HEAD-MacroNode105"],["HEAD-MacroNode105","HEAD-MacroNode26","HEAD-MacroNode14"],["HEAD-MacroNode94","HEAD-MacroNode2","HEAD-MacroNode39"],["HEAD-MacroNode2","HEAD-MacroNode94","HEAD-MacroNode68"],["HEAD-MacroNode95","HEAD-MacroNode39","HEAD-MacroNode2"],["HEAD-MacroNode2","HEAD-MacroNode68","HEAD-MacroNode95"],["HEAD-MacroNode7","HEAD-MacroNode64","HEAD-MacroNode96"],["HEAD-MacroNode64","HEAD-MacroNode82","HEAD-MacroNode96"],["HEAD-MacroNode8","HEAD-MacroNode97","HEAD-MacroNode65"],["HEAD-MacroNode65","HEAD-MacroNode97","HEAD-MacroNode83"],["HEAD-MacroNode39","HEAD-MacroNode10","HEAD-MacroNode98"],["HEAD-MacroNode39","HEAD-MacroNode98","HEAD-MacroNode9"],["HEAD-MacroNode57","HEAD-MacroNode99","HEAD-MacroNode22"],["HEAD-MacroNode99","HEAD-MacroNode74","HEAD-MacroNode22"],["HEAD-MacroNode58","HEAD-MacroNode23","HEAD-MacroNode100"],["HEAD-MacroNode100","HEAD-MacroNode23","HEAD-MacroNode75"],["HEAD-MacroNode101","HEAD-MacroNode45","HEAD-MacroNode56"],["HEAD-MacroNode101","HEAD-MacroNode56","HEAD-MacroNode6"],["HEAD-MacroNode103","HEAD-MacroNode30","HEAD-MacroNode11"],["HEAD-MacroNode103","HEAD-MacroNode63","HEAD-MacroNode30"],["HEAD-MacroNode104","HEAD-MacroNode12","HEAD-MacroNode31"],["HEAD-MacroNode104","HEAD-MacroNode31","HEAD-MacroNode63"],["HEAD-MacroNode93","HEAD-MacroNode92","HEAD-MacroNode102"],["HEAD-MacroNode102","HEAD-MacroNode107","HEAD-MacroNode105"],["HEAD-MacroNode93","HEAD-MacroNode18","HEAD-MacroNode80"],["HEAD-MacroNode81","HEAD-MacroNode18","HEAD-MacroNode105"],["HEAD-MacroNode92","HEAD-MacroNode45","HEAD-MacroNode106"],["HEAD-MacroNode106","HEAD-MacroNode45","HEAD-MacroNode107"],["HEAD-Node111","HEAD-Node112","HEAD-Node118"],["HEAD-Node118","HEAD-Node117","HEAD-Node111"],["HEAD-Node112","HEAD-MacroNode108","HEAD-MacroNode109"],["HEAD-MacroNode109","HEAD-Node118","HEAD-Node112"],["HEAD-Node123","HEAD-Node124","HEAD-Node130"],["HEAD-Node130","HEAD-Node129","HEAD-Node123"],["HEAD-Node124","HEAD-MacroNode110","HEAD-MacroNode111"],["HEAD-MacroNode111","HEAD-Node130","HEAD-Node124"]]}}""")
DEFAULT_BODY_EXPORT = json.loads(r"""{"edges":[{"name":"BODY-Edge132","len":"25","e1":"BODY-Node5","e2":"NKnee_2"},{"name":"BODY-Edge134","len":"35","e1":"BODY-Node3","e2":"NKnee_2"},{"name":"BODY-Edge135","len":"25","e1":"NKnee_1","e2":"BODY-Node6"},{"name":"BODY-Edge137","len":"35","e1":"NKnee_1","e2":"BODY-Node8"},{"name":"BODY-Edge143","len":"45","e1":"NAnkle_2","e2":"BODY-Node12"},{"name":"BODY-Edge144","len":"20","e1":"BODY-Node12","e2":"NKnee_2"},{"name":"BODY-Edge145","len":"20","e1":"NKnee_1","e2":"BODY-Node11"},{"name":"BODY-Edge146","len":"45","e1":"NAnkle_1","e2":"BODY-Node11"},{"name":"BODY-Edge147","len":"40","e1":"BODY-Node12","e2":"BODY-Node15"},{"name":"BODY-Edge148","len":"15","e1":"BODY-Node15","e2":"NAnkle_2"},{"name":"BODY-Edge149","len":"40","e1":"BODY-Node11","e2":"BODY-Node16"},{"name":"BODY-Edge150","len":"15","e1":"BODY-Node16","e2":"NAnkle_1"},{"name":"BODY-Edge151","len":"10","e1":"BODY-Node13","e2":"BODY-Node12"},{"name":"BODY-Edge152","len":"10","e1":"BODY-Node13","e2":"BODY-Node5"},{"name":"BODY-Edge153","len":"10","e1":"BODY-Node14","e2":"BODY-Node6"},{"name":"BODY-Edge154","len":"10","e1":"BODY-Node11","e2":"BODY-Node14"},{"name":"BODY-Edge155","len":"45","e1":"NAnkle_2","e2":"BODY-Node17"},{"name":"BODY-Edge156","len":"20","e1":"BODY-Node17","e2":"NKnee_2"},{"name":"BODY-Edge157","len":"15","e1":"NAnkle_2","e2":"BODY-Node18"},{"name":"BODY-Edge158","len":"40","e1":"BODY-Node18","e2":"BODY-Node17"},{"name":"BODY-Edge159","len":"20","e1":"NKnee_1","e2":"BODY-Node19"},{"name":"BODY-Edge160","len":"45","e1":"BODY-Node19","e2":"NAnkle_1"},{"name":"BODY-Edge161","len":"40","e1":"BODY-Node19","e2":"BODY-Node20"},{"name":"BODY-Edge162","len":"15","e1":"BODY-Node20","e2":"NAnkle_1"},{"name":"BODY-Edge163","len":"40.2627792358398","e1":"NHip_2","e2":"BODY-Node5"},{"name":"BODY-Edge164","len":"30.5329399108887","e1":"NHip_2","e2":"BODY-Node3"},{"name":"BODY-Edge165","len":"26.308708190918","e1":"BODY-MacroNode1","e2":"BODY-Node3"},{"name":"BODY-Edge166","len":"44.1224365234375","e1":"NHip_1","e2":"BODY-Node6"},{"name":"BODY-Edge167","len":"32.3576736450195","e1":"BODY-Node8","e2":"NHip_1"},{"name":"BODY-Edge168","len":"37.7514381408691","e1":"BODY-MacroNode3","e2":"BODY-Node5"},{"name":"BODY-Edge169","len":"36.1531295776367","e1":"BODY-Node6","e2":"BODY-MacroNode3"},{"name":"BODY-Edge170","len":"28.2475738525391","e1":"BODY-MacroNode2","e2":"BODY-Node8"},{"name":"BODY-Edge171","len":"18.0000095367432","e1":"BODY-Node10","e2":"BODY-MacroNode3"},{"name":"BODY-Edge172","len":"17.9999942779541","e1":"BODY-Node10","e2":"BODY-MacroNode4"},{"name":"BODY-Edge173","len":"25","e1":"BODY-Node15","e2":"BODY-Node18"},{"name":"BODY-Edge174","len":"25","e1":"BODY-Node16","e2":"BODY-Node20"}],"nodes_raw":[{"tag":"BODY-Node3","attrib":{"Type":"Node","X":"-44.3791847229004","Y":"158.193313598633","Z":"21.1668758392334","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node5","attrib":{"Type":"Node","X":"-25.1671600341797","Y":"154.36474609375","Z":"39.7934112548828","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node6","attrib":{"Type":"Node","X":"6.75397682189941","Y":"167.3408203125","Z":"39.0912590026855","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node8","attrib":{"Type":"Node","X":"11.3741178512573","Y":"193.202285766602","Z":"18.082160949707","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node10","attrib":{"Type":"Node","X":"-3.36889004707336","Y":"166.002716064453","Z":"-7.39134120941162","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node11","attrib":{"Type":"Node","X":"26.1055030822754","Y":"169.505081176758","Z":"42.430305480957","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node12","attrib":{"Type":"Node","X":"-29.8631324768066","Y":"133.990081787109","Z":"38.9165802001953","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node13","attrib":{"Type":"Node","X":"-27.5376815795898","Y":"144.185150146484","Z":"39.3356018066406","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node14","attrib":{"Type":"Node","X":"16.6425514221191","Y":"167.005432128906","Z":"40.4384765625","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node15","attrib":{"Type":"Node","X":"-15.801682472229","Y":"97.154541015625","Z":"32.2915382385254","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node16","attrib":{"Type":"Node","X":"21.9649810791016","Y":"129.727172851562","Z":"41.8370399475098","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node17","attrib":{"Type":"Node","X":"-26.8547115325928","Y":"129.72575378418","Z":"47.9404411315918","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node18","attrib":{"Type":"Node","X":"-40.470287322998","Y":"97.7904968261719","Z":"28.1047229766846","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node19","attrib":{"Type":"Node","X":"5.63444519042969","Y":"173.264770507813","Z":"44.3038787841797","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-Node20","attrib":{"Type":"Node","X":"-1.74654996395111","Y":"134.166488647461","Z":"48.3983306884766","Mass":"0.00999999977648258","Fixed":"0","PinFixed":"0","Visible":"1","Collisible":"0","Passive":"0","Cloth":"1","Rank":"0"}},{"tag":"BODY-MacroNode1","attrib":{"Type":"MacroNode","X":"-34.2310256958008","Y":"169.211456298828","Z":"-2.33190178871155","Mass":"0.11338759213686","Fixed":"0","Visible":"1","NodesCount":"4","ChildNode1":"NStomach","ChildNode2":"NHip_1","ChildNode3":"NPelvisF","ChildNode4":"NHip_2","LCC1":"0.304892897605896","LCC2":"-0.401235342025757","LCC3":"-0.221589893102646","LCC4":"1.31793236732483"}},{"tag":"BODY-MacroNode2","attrib":{"Type":"MacroNode","X":"2.77133107185364","Y":"183.249771118164","Z":"-7.00026845932007","Mass":"0.109880082309246","Fixed":"0","Visible":"1","NodesCount":"4","ChildNode1":"NStomach","ChildNode2":"NHip_1","ChildNode3":"NPelvisF","ChildNode4":"NHip_2","LCC1":"0.344268083572388","LCC2":"1.25391626358032","LCC3":"0.0359338633716106","LCC4":"-0.63411819934845"}},{"tag":"BODY-MacroNode3","attrib":{"Type":"MacroNode","X":"-8.3238639831543","Y":"156.037673950195","Z":"6.75563764572144","Mass":"0.103472471237183","Fixed":"0","Visible":"1","NodesCount":"4","ChildNode1":"NStomach","ChildNode2":"NHip_1","ChildNode3":"NPelvisF","ChildNode4":"NHip_2","LCC1":"-0.7310391664505","LCC2":"0.819492638111114","LCC3":"0.0678001940250397","LCC4":"0.843746364116669"}},{"tag":"BODY-MacroNode4","attrib":{"Type":"MacroNode","X":"-17.8988418579102","Y":"172.919845581055","Z":"-15.4549560546875","Mass":"0.0770276263356209","Fixed":"0","Visible":"1","NodesCount":"4","ChildNode1":"NStomach","ChildNode2":"NHip_1","ChildNode3":"NPelvisF","ChildNode4":"NHip_2","LCC1":"0.420398950576782","LCC2":"0.831940770149231","LCC3":"-1.11044061183929","LCC4":"0.858100891113281"}}],"base_tris":[{"tag":"BODY-Triangle-1","n1":"NHeel_2","n2":"NToe_2","n3":"NAnkle_2"},{"tag":"BODY-Triangle-2","n1":"NHeel_1","n2":"NToe_1","n3":"NAnkle_1"},{"tag":"BODY-Triangle-3","n1":"NHeel_2","n2":"NToeS_2","n3":"NToe_2"},{"tag":"BODY-Triangle-4","n1":"NFingertipsSS_2","n2":"NFingertipsS_2","n3":"NFingertips_2"},{"tag":"BODY-Triangle-5","n1":"NToeS_2","n2":"NToe_2","n3":"NAnkle_2"},{"tag":"BODY-Triangle-6","n1":"NToeS_1","n2":"NToe_1","n3":"NHeel_1"}],"pants_tris":[{"tag":"BODY-Triangle-7","n1":"NAnkle_2","n2":"BODY-Node18","n3":"BODY-Node17"},{"tag":"BODY-Triangle-8","n1":"BODY-Node15","n2":"NAnkle_2","n3":"BODY-Node12"},{"tag":"BODY-Triangle-9","n1":"NKnee_2","n2":"NAnkle_2","n3":"BODY-Node17"},{"tag":"BODY-Triangle-10","n1":"BODY-Node12","n2":"NAnkle_2","n3":"NKnee_2"},{"tag":"BODY-Triangle-11","n1":"BODY-Node13","n2":"BODY-Node12","n3":"NKnee_2"},{"tag":"BODY-Triangle-12","n1":"BODY-Node5","n2":"BODY-Node13","n3":"NKnee_2"},{"tag":"BODY-Triangle-13","n1":"NHip_2","n2":"BODY-Node5","n3":"NKnee_2"},{"tag":"BODY-Triangle-14","n1":"NHip_2","n2":"NKnee_2","n3":"BODY-Node3"},{"tag":"BODY-Triangle-15","n1":"NHip_2","n2":"BODY-MacroNode1","n3":"BODY-Node3"},{"tag":"BODY-Triangle-16","n1":"NHip_2","n2":"BODY-MacroNode3","n3":"BODY-Node5"},{"tag":"BODY-Triangle-17","n1":"NHip_1","n2":"BODY-MacroNode3","n3":"NHip_2"},{"tag":"BODY-Triangle-18","n1":"BODY-Node6","n2":"BODY-MacroNode3","n3":"NHip_1"},{"tag":"BODY-Triangle-19","n1":"NKnee_1","n2":"BODY-Node6","n3":"NHip_1"},{"tag":"BODY-Triangle-20","n1":"NKnee_1","n2":"BODY-Node14","n3":"BODY-Node6"},{"tag":"BODY-Triangle-21","n1":"NKnee_1","n2":"BODY-Node11","n3":"BODY-Node14"},{"tag":"BODY-Triangle-22","n1":"NAnkle_1","n2":"BODY-Node16","n3":"BODY-Node11"},{"tag":"BODY-Triangle-23","n1":"NKnee_1","n2":"NAnkle_1","n3":"BODY-Node11"},{"tag":"BODY-Triangle-24","n1":"BODY-Node19","n2":"NAnkle_1","n3":"NKnee_1"},{"tag":"BODY-Triangle-25","n1":"BODY-Node19","n2":"BODY-Node20","n3":"NAnkle_1"},{"tag":"BODY-Triangle-26","n1":"NHip_1","n2":"BODY-Node10","n3":"BODY-Node6"},{"tag":"BODY-Triangle-27","n1":"BODY-MacroNode4","n2":"NHip_1","n3":"BODY-Node10"},{"tag":"BODY-Triangle-28","n1":"BODY-Node5","n2":"NHip_2","n3":"BODY-Node10"},{"tag":"BODY-Triangle-29","n1":"NHip_2","n2":"BODY-Node10","n3":"BODY-MacroNode4"}]}""")

OFFICIAL_BONES = EMBEDDED_SF2["official_bones"]
STANDING_BONES = EMBEDDED_SF2["standing_bones"]
SKEL_EDGES = EMBEDDED_SF2["skel_edges"]
DEFAULT_BODY = EMBEDDED_SF2["default_body"]
DEFAULT_HEAD = EMBEDDED_SF2["default_head"]

BONE_LINKS = [
    ("NHip_1", "NHip_2"), ("NHip_1", "NStomach"), ("NHip_2", "NStomach"),
    ("NStomach", "NChest"), ("NChest", "NNeck"), ("NNeck", "NHead"), ("NHead", "NTop"),
    ("NChest", "NChestF"), ("NChest", "NChestS_1"), ("NChest", "NChestS_2"),
    ("NChest", "NShoulder_1"), ("NShoulder_1", "NElbow_1"), ("NElbow_1", "NWrist_1"), ("NWrist_1", "NKnuckles_1"), ("NKnuckles_1", "NFingertips_1"),
    ("NChest", "NShoulder_2"), ("NShoulder_2", "NElbow_2"), ("NElbow_2", "NWrist_2"), ("NWrist_2", "NKnuckles_2"), ("NKnuckles_2", "NFingertips_2"),
    ("NHip_1", "NKnee_1"), ("NKnee_1", "NAnkle_1"), ("NAnkle_1", "NToe_1"), ("NAnkle_1", "NHeel_1"), ("NHeel_1", "NToe_1"),
    ("NHip_2", "NKnee_2"), ("NKnee_2", "NAnkle_2"), ("NAnkle_2", "NToe_2"), ("NAnkle_2", "NHeel_2"), ("NHeel_2", "NToe_2"),
]

RIG_PROFILES = {
    "CHEST":      ["NChestS_1", "NChestF", "NChestS_2", "NNeck"],
    "STOMACH":    ["NStomachS_1", "NStomachF", "NStomachS_2", "NChest"],
    "HIP":        ["NPelvisF", "NHip_1", "NHip_2", "NStomach"],
    "HELMET":     ["NTop", "NHeadS_2", "NHeadS_1", "NHeadF"],
    "UPPERARM_1": ["NShoulder_1", "NElbow_1", "NChestF", "NNeck"],
    "FOREARM_1":  ["NElbow_1", "NWrist_1", "NKnuckles_1", "NKnucklesS_1"],
    "UPPERARM_2": ["NShoulder_2", "NElbow_2", "NChestF", "NNeck"],
    "FOREARM_2":  ["NElbow_2", "NWrist_2", "NKnuckles_2", "NKnucklesS_2"],
    "THIGH_1":    ["NHip_1", "NKnee_1", "NPelvisF", "NStomach"],
    "SHIN_1":     ["NKnee_1", "NAnkle_1", "NHeel_1", "NToe_1"],
    "FOOT_1":     ["NToeS_1", "NToe_1", "NHeel_1", "NAnkle_1"],
    "THIGH_2":    ["NHip_2", "NKnee_2", "NPelvisF", "NStomach"],
    "SHIN_2":     ["NKnee_2", "NAnkle_2", "NHeel_2", "NToe_2"],
    "FOOT_2":     ["NToeS_2", "NToe_2", "NHeel_2", "NAnkle_2"],
    "WEAPON_1":   ["Weapon-Node4_1", "Weapon-Node3_1", "Weapon-Node2_1", "Weapon-Node1_1"],
    "WEAPON_2":   ["Weapon-Node4_2", "Weapon-Node3_2", "Weapon-Node2_2", "Weapon-Node1_2"],
}

BONE_TO_PROFILE = {
    "NTop": "HELMET", "NHead": "HELMET", "NHeadF": "HELMET", "NHeadS_1": "HELMET", "NHeadS_2": "HELMET",
    "NNeck": "CHEST", "NChest": "CHEST", "NChestF": "CHEST", "NChestS_1": "CHEST", "NChestS_2": "CHEST",
    "NStomach": "STOMACH", "NStomachF": "STOMACH", "NStomachS_1": "STOMACH", "NStomachS_2": "STOMACH",
    "NPelvisF": "HIP", "NHip_1": "HIP", "NHip_2": "HIP",
    "NShoulder_1": "UPPERARM_1", "NElbow_1": "FOREARM_1", "NWrist_1": "FOREARM_1",
    "NShoulder_2": "UPPERARM_2", "NElbow_2": "FOREARM_2", "NWrist_2": "FOREARM_2",
    "NKnee_1": "THIGH_1", "NAnkle_1": "SHIN_1", "NToe_1": "FOOT_1",
    "NKnee_2": "THIGH_2", "NAnkle_2": "SHIN_2", "NToe_2": "FOOT_2",
}


def classify_body_capsule(edge):
    if edge not in SKEL_EDGES:
        return "custom"
    if edge in ("EChest", "EClavicle_1", "EClavicle_2", "Muscle115", "Muscle116", "Muscle118", "Muscle119"):
        return "chest"
    if edge in ("EStomach", "EPelvisM", "EGroin", "Muscle117", "Muscle120"):
        return "stomach"
    if edge.endswith("_1"):
        if any(k in edge for k in ("Thigh", "Calf", "Foot", "Toe", "Heel", "Heep", "Instep")):
            return "leg_1"
        return "arm_1"
    if edge.endswith("_2"):
        if any(k in edge for k in ("Thigh", "Calf", "Foot", "Toe", "Heel", "Heep", "Instep")):
            return "leg_2"
        return "arm_2"
    return "chest"


def get_pose_bones(pose_name):
    return OFFICIAL_BONES if pose_name == "official" else STANDING_BONES


def tetrahedron_volume(p1, p2, p3, p4):
    ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
    vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
    wx, wy, wz = p4[0] - p1[0], p4[1] - p1[1], p4[2] - p1[2]
    return (
        ux * (vy * wz - vz * wy)
        - uy * (vx * wz - vz * wx)
        + uz * (vx * wy - vy * wx)
    ) / 6.0


def calculate_normalized_lcc(pos, p1, p2, p3, p4):
    vol = tetrahedron_volume(p1, p2, p3, p4)
    if abs(vol) < 1e-6:
        return [0.25, 0.25, 0.25, 0.25], False
    lcc = [
        tetrahedron_volume(pos, p2, p3, p4) / vol,
        tetrahedron_volume(p1, pos, p3, p4) / vol,
        tetrahedron_volume(p1, p2, pos, p4) / vol,
        tetrahedron_volume(p1, p2, p3, pos) / vol,
    ]
    total = sum(lcc)
    if abs(total) < 1e-6:
        return [0.25, 0.25, 0.25, 0.25], False
    res = [c / total for c in lcc]
    if any(abs(c) > 25.0 or math.isnan(c) or math.isinf(c) for c in res):
        return [0.25, 0.25, 0.25, 0.25], False
    return res, True


def dist_point_to_segment(p, a, b):
    abx, aby, abz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    apx, apy, apz = p[0] - a[0], p[1] - a[1], p[2] - a[2]
    ab2 = abx * abx + aby * aby + abz * abz
    if ab2 < 1e-9:
        return math.dist(p, a)
    t = max(0.0, min(1.0, (apx * abx + apy * aby + apz * abz) / ab2))
    return math.dist(p, (a[0] + t * abx, a[1] + t * aby, a[2] + t * abz))


def pick_torso_zone(pos, bones):
    chest_y = bones["NChest"][1]
    stomach_y = bones["NStomach"][1]
    if pos[1] >= chest_y - 6.0:
        return "CHEST"
    if pos[1] >= stomach_y - 8.0:
        return "STOMACH"
    return "HIP"


def pick_full_body_profile(pos, bones):
    segments = [
        ("CHEST",      bones["NChest"],      bones["NNeck"]),
        ("STOMACH",    bones["NStomach"],    bones["NChest"]),
        ("HIP",        bones["NHip_1"],      bones["NHip_2"]),
        ("UPPERARM_1", bones["NShoulder_1"], bones["NElbow_1"]),
        ("FOREARM_1",  bones["NElbow_1"],    bones["NWrist_1"]),
        ("UPPERARM_2", bones["NShoulder_2"], bones["NElbow_2"]),
        ("FOREARM_2",  bones["NElbow_2"],    bones["NWrist_2"]),
        ("THIGH_1",    bones["NHip_1"],      bones["NKnee_1"]),
        ("SHIN_1",     bones["NKnee_1"],     bones["NAnkle_1"]),
        ("FOOT_1",     bones["NHeel_1"],     bones["NToe_1"]),
        ("THIGH_2",    bones["NHip_2"],      bones["NKnee_2"]),
        ("SHIN_2",     bones["NKnee_2"],     bones["NAnkle_2"]),
        ("FOOT_2",     bones["NHeel_2"],     bones["NToe_2"]),
    ]
    best_k, best_d = "CHEST", 1e18
    for key, a, b in segments:
        d = dist_point_to_segment(pos, a, b)
        if key in ("CHEST", "STOMACH", "HIP"):
            d *= 0.88
        if d < best_d:
            best_d, best_k = d, key
    return best_k


def parse_sf2_xml(xml_text, resolve_lcc=True, pose_name="standing", part_name="ImportedXML"):
    clean_xml = xml_text.strip()
    if clean_xml.startswith("<?xml"):
        end_decl = clean_xml.find("?>")
        if end_decl != -1:
            clean_xml = clean_xml[end_decl + 2:].strip()
    root = ET.fromstring(clean_xml)
    bones = get_pose_bones(pose_name)
    pos_lookup = dict(bones)

    nodes, edges, tris, capsules = [], [], [], []
    nodes_el = root.find("Nodes")
    if nodes_el is not None:
        raw_nodes = list(nodes_el)
        for el in raw_nodes:
            a = el.attrib
            pos_lookup[el.tag] = [float(a.get("X", 0.0)), float(a.get("Y", 0.0)), float(a.get("Z", 0.0))]
        for el in raw_nodes:
            a = el.attrib
            ntype = a.get("Type", "Node")
            x, y, z = float(a.get("X", 0.0)), float(a.get("Y", 0.0)), float(a.get("Z", 0.0))
            ch = [a.get(f"ChildNode{i}", "") for i in range(1, 5)] if ntype == "MacroNode" else []
            lcc = [float(a.get(f"LCC{i}", 0.25)) for i in range(1, 5)] if ntype == "MacroNode" else []
            if resolve_lcc and ntype == "MacroNode" and len(ch) == 4 and all(c and c != "Null" and c in pos_lookup for c in ch):
                ax = ay = az = 0.0
                for c, w in zip(ch, lcc):
                    cp = pos_lookup[c]
                    ax += cp[0] * w; ay += cp[1] * w; az += cp[2] * w
                x, y, z = ax, ay, az
            nodes.append({
                "name": el.tag, "type": ntype, "x": x, "y": y, "z": z,
                "mass": float(a.get("Mass", 1.0)),
                "fixed": a.get("Fixed", "0") == "1",
                "cloth": a.get("Cloth", "0") == "1",
                "attenuation": float(a.get("Attenuation", 0.35)),
                "children": ch, "lcc": lcc, "part": part_name, "rig_override": "",
            })

    edges_el = root.find("Edges")
    if edges_el is not None:
        for el in edges_el:
            a = el.attrib
            edges.append({
                "name": el.tag, "end1": a.get("End1", ""), "end2": a.get("End2", ""),
                "collisible": a.get("Collisible", "0") == "1",
            })

    figs_el = root.find("Figures")
    if figs_el is not None:
        for el in figs_el:
            a = el.attrib
            ft = a.get("Type", "Triangle")
            if ft == "Triangle":
                tris.append({"name": el.tag, "n1": a.get("Node1", ""), "n2": a.get("Node2", ""), "n3": a.get("Node3", "")})
            elif ft == "Capsule":
                capsules.append({
                    "name": el.tag, "edge": a.get("Edge", ""),
                    "r1": float(a.get("Radius1", 6.0)),
                    "r2": float(a.get("Radius2", a.get("Radius1", 6.0))),
                    "m1": float(a.get("Margin1", 0.0)),
                    "m2": float(a.get("Margin2", 0.0)),
                })

    return {"nodes": nodes, "edges": edges, "tris": tris, "capsules": capsules}


def parse_obj_mesh(obj_text, prefix="kl", part_name="OBJ_Mesh"):
    verts, faces = [], []
    for line in obj_text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("v "):
            parts = s.split()
            if len(parts) >= 4:
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif s.startswith("f "):
            parts = s.split()[1:]
            idxs = []
            for p in parts:
                v_str = p.split("/")[0]
                if not v_str: continue
                vi = int(v_str)
                vi = vi - 1 if vi > 0 else len(verts) + vi
                if 0 <= vi < len(verts): idxs.append(vi)
            for k in range(1, len(idxs) - 1):
                faces.append((idxs[0], idxs[k], idxs[k + 1]))

    nodes = [
        {"name": f"{prefix}Node-{i}", "type": "MacroNode", "x": vx, "y": vy, "z": vz,
         "mass": 1.0, "fixed": False, "cloth": False, "attenuation": 0.35,
         "children": [], "lcc": [], "part": part_name, "rig_override": ""}
        for i, (vx, vy, vz) in enumerate(verts, start=1)
    ]
    tris = [
        {"name": f"{prefix}Triangle-{i}", "n1": nodes[a]["name"], "n2": nodes[b]["name"], "n3": nodes[c]["name"]}
        for i, (a, b, c) in enumerate(faces, start=1)
    ]
    return {"nodes": nodes, "edges": [], "tris": tris, "capsules": []}


def sanitize_cloth_nodes(model, auto_root_pin=True):
    nodes = model.get("nodes", [])
    tris = model.get("tris", [])
    raw_cloth = {n["name"] for n in nodes if n.get("cloth")}
    if not raw_cloth:
        return set(), 0

    adj = {n["name"]: set() for n in nodes}
    tri_deg = {n["name"]: 0 for n in nodes}
    for t in tris:
        a, b, c = t["n1"], t["n2"], t["n3"]
        if a in adj and b in adj and c in adj:
            adj[a].add(b); adj[a].add(c); adj[b].add(a); adj[b].add(c); adj[c].add(a); adj[c].add(b)
            tri_deg[a] += 1; tri_deg[b] += 1; tri_deg[c] += 1
    for e in model.get("edges", []):
        a, b = e["end1"], e["end2"]
        if a in adj and b in adj:
            adj[a].add(b); adj[b].add(a)

    cloth_set = set(raw_cloth)
    for cname in list(cloth_set):
        if len(adj.get(cname, ())) == 0:
            cloth_set.discard(cname)

    visited = set()
    pos_y = {n["name"]: float(n["y"]) for n in nodes}
    for cname in list(cloth_set):
        if cname in visited: continue
        comp, q, touches_rigid = [], deque([cname]), False
        visited.add(cname)
        while q:
            u = q.popleft(); comp.append(u)
            for v in adj.get(u, ()):
                if v not in cloth_set: touches_rigid = True
                elif v not in visited: visited.add(v); q.append(v)
        if not touches_rigid and auto_root_pin and comp:
            comp.sort(key=lambda nm: pos_y.get(nm, 0.0), reverse=True)
            for nm in comp[:max(2, int(len(comp) * 0.2))]:
                cloth_set.discard(nm)

    rigid_anchors = {n["name"] for n in nodes if n["name"] not in cloth_set}
    reachable = set()
    q = deque()
    for r in rigid_anchors:
        for nb in adj.get(r, ()):
            if nb in cloth_set and nb not in reachable:
                reachable.add(nb); q.append(nb)
    while q:
        u = q.popleft()
        for nb in adj.get(u, ()):
            if nb in cloth_set and nb not in reachable:
                reachable.add(nb); q.append(nb)

    return reachable, len(raw_cloth) - len(reachable)


def build_sf2_xml(model, pose_name="standing", rig_mode="AUTO_ARMOR", cloth_opts=None, body_parts=None, body_capsules=None, compact=False, head_opts=None):
    bones = get_pose_bones(pose_name)
    root = ET.Element("Scene")
    nodes_el = ET.SubElement(root, "Nodes")
    edges_el = ET.SubElement(root, "Edges")
    figs_el = ET.SubElement(root, "Figures")

    cloth_opts = cloth_opts or {}
    default_mass = max(0.02, min(0.5, float(cloth_opts.get("mass", 0.08))))
    default_atten = max(0.10, min(0.95, float(cloth_opts.get("attenuation", 0.35))))
    auto_edges = bool(cloth_opts.get("auto_edges", True))
    auto_root_pin = bool(cloth_opts.get("auto_root_pin", True))
    edge_repeats = max(1, min(3, int(cloth_opts.get("edge_repeats", 3))))
    export_capsules = bool(cloth_opts.get("export_capsules", True))
    merge_default_body = bool(cloth_opts.get("merge_default_body", rig_mode in ("AUTO_ARMOR", "AUTO_FULL_BODY", "CHEST", "STOMACH", "HIP")))
    merge_default_pants = bool(cloth_opts.get("merge_default_pants", False))

    bp = body_parts or {}
    bp_on = {
        "chest":   bool(bp.get("chest", True)),
        "stomach": bool(bp.get("stomach", True)),
        "arm_1":   bool(bp.get("arm_1", True)),
        "arm_2":   bool(bp.get("arm_2", True)),
        "leg_1":   bool(bp.get("leg_1", True)),
        "leg_2":   bool(bp.get("leg_2", True)),
        "custom":  True,
    }
    g_scale = max(0.25, min(3.5, float(bp.get("global_scale", 1.0))))
    bp_scale = {
        "chest":   max(0.25, min(3.5, float(bp.get("chest_scale", 1.0)) * g_scale)),
        "stomach": max(0.25, min(3.5, float(bp.get("stomach_scale", 1.0)) * g_scale)),
        "arm_1":   max(0.25, min(3.5, float(bp.get("arm_scale", 1.0)) * g_scale)),
        "arm_2":   max(0.25, min(3.5, float(bp.get("arm_scale", 1.0)) * g_scale)),
        "leg_1":   max(0.25, min(3.5, float(bp.get("leg_scale", 1.0)) * g_scale)),
        "leg_2":   max(0.25, min(3.5, float(bp.get("leg_scale", 1.0)) * g_scale)),
        "custom":  g_scale,
    }

    used_names = set()
    for t in model.get("tris", []):
        used_names.add(t["n1"]); used_names.add(t["n2"]); used_names.add(t["n3"])
    for e in model.get("edges", []):
        used_names.add(e["end1"]); used_names.add(e["end2"])
    active_nodes = [n for n in model.get("nodes", []) if (not used_names) or (n["name"] in used_names)]
    clean_model = {"nodes": active_nodes, "edges": model.get("edges", []), "tris": model.get("tris", []), "capsules": model.get("capsules", [])}

    safe_cloth, auto_pinned = sanitize_cloth_nodes(clean_model, auto_root_pin=auto_root_pin)

    node_pos_pose = dict(bones)
    node_pos_official = dict(OFFICIAL_BONES)
    rigid_info = {}

    for n in active_nodes:
        name = n["name"]
        pos = (float(n["x"]), float(n["y"]), float(n["z"]))
        node_pos_pose[name] = pos
        if name in safe_cloth:
            continue

        override = n.get("rig_override", "")
        if rig_mode == "KEEP" and not override and n.get("type") == "MacroNode" and len(n.get("children", [])) == 4 and all(n["children"]):
            ch = n["children"]
            lcc = n.get("lcc", [0.25, 0.25, 0.25, 0.25])
            ox = sum(OFFICIAL_BONES[c][0] * w for c, w in zip(ch, lcc)) if all(c in OFFICIAL_BONES for c in ch) else pos[0]
            oy = sum(OFFICIAL_BONES[c][1] * w for c, w in zip(ch, lcc)) if all(c in OFFICIAL_BONES for c in ch) else pos[1]
            oz = sum(OFFICIAL_BONES[c][2] * w for c, w in zip(ch, lcc)) if all(c in OFFICIAL_BONES for c in ch) else pos[2]
            rigid_info[name] = (ch, lcc, (ox, oy, oz))
            node_pos_official[name] = (ox, oy, oz)
            continue

        if override in RIG_PROFILES:
            prof = override
        elif override in BONE_TO_PROFILE:
            prof = BONE_TO_PROFILE[override]
        elif rig_mode == "AUTO_FULL_BODY":
            prof = pick_full_body_profile(pos, bones)
        elif rig_mode in RIG_PROFILES:
            prof = rig_mode
        else:
            prof = pick_torso_zone(pos, bones)

        ch = RIG_PROFILES[prof]
        lcc, ok = calculate_normalized_lcc(pos, *[bones[c] for c in ch])
        if not ok:
            prof = pick_torso_zone(pos, bones)
            ch = RIG_PROFILES[prof]
            lcc, _ = calculate_normalized_lcc(pos, *[bones[c] for c in ch])

        ox = sum(OFFICIAL_BONES[c][0] * w for c, w in zip(ch, lcc))
        oy = sum(OFFICIAL_BONES[c][1] * w for c, w in zip(ch, lcc))
        oz = sum(OFFICIAL_BONES[c][2] * w for c, w in zip(ch, lcc))
        rigid_info[name] = (ch, lcc, (ox, oy, oz))
        node_pos_official[name] = (ox, oy, oz)

    for n in active_nodes:
        name = n["name"]
        pos = node_pos_pose[name]
        fixed = "1" if n.get("fixed") else "0"

        if name in safe_cloth:
            nmass = float(n.get("mass", default_mass))
            if nmass >= 0.8: nmass = default_mass
            nmass = max(0.02, min(0.5, nmass))
            natten = max(0.10, min(0.95, float(n.get("attenuation", default_atten))))
            cl_ov = n.get("rig_override", "")
            if cl_ov in RIG_PROFILES:
                prof = cl_ov
            elif cl_ov in BONE_TO_PROFILE:
                prof = BONE_TO_PROFILE[cl_ov]
            elif rig_mode == "HELMET":
                prof = "HELMET"
            elif rig_mode == "AUTO_FULL_BODY":
                prof = pick_full_body_profile(pos, bones)
            else:
                prof = pick_torso_zone(pos, bones)
            ch = RIG_PROFILES[prof]
            lcc, ok = calculate_normalized_lcc(pos, *[bones[c] for c in ch])
            if ok:
                cx = sum(OFFICIAL_BONES[c][0] * w for c, w in zip(ch, lcc))
                cy = sum(OFFICIAL_BONES[c][1] * w for c, w in zip(ch, lcc))
                cz = sum(OFFICIAL_BONES[c][2] * w for c, w in zip(ch, lcc))
            else:
                cx, cy, cz = pos
            node_pos_official[name] = (cx, cy, cz)
            ET.SubElement(
                nodes_el, name, Type="Node",
                X=str(cx), Y=str(cy), Z=str(cz),
                Mass=f"{nmass:.3f}", Fixed="0", PinFixed="0", Visible="1",
                Collisible="0", Passive="0", Cloth="1", Attenuation=f"{natten:.2f}", Rank="0"
            )
            continue

        ch, lcc, (ox, oy, oz) = rigid_info[name]
        ET.SubElement(
            nodes_el, name, Type="MacroNode",
            X=str(ox), Y=str(oy), Z=str(oz),
            Mass="1.0", Fixed=fixed, Visible="1", NodesCount="4",
            ChildNode1=ch[0], ChildNode2=ch[1], ChildNode3=ch[2], ChildNode4=ch[3],
            LCC1=str(lcc[0]), LCC2=str(lcc[1]), LCC3=str(lcc[2]), LCC4=str(lcc[3])
        )

    edge_pairs, final_edges, cloth_edge_keys = set(), [], set()
    for e in clean_model["edges"]:
        a, b = e["end1"], e["end2"]
        if a not in node_pos_pose or b not in node_pos_pose or a == b:
            continue
        key = (a, b) if a < b else (b, a)
        if key not in edge_pairs:
            edge_pairs.add(key); final_edges.append(e)

    if auto_edges and safe_cloth:
        for t in clean_model["tris"]:
            tn = (t["n1"], t["n2"], t["n3"])
            if any(x in safe_cloth for x in tn):
                for a, b in ((tn[0], tn[1]), (tn[1], tn[2]), (tn[2], tn[0])):
                    key = (a, b) if a < b else (b, a)
                    cloth_edge_keys.add(key)
                    if key not in edge_pairs and a in node_pos_pose and b in node_pos_pose:
                        edge_pairs.add(key)
                        final_edges.append({"name": "", "end1": a, "end2": b, "collisible": False})

    written_edges = 0
    for i, e in enumerate(final_edges, start=1):
        a, b = e["end1"], e["end2"]
        dist = str(math.dist(node_pos_pose.get(a, (0, 0, 0)), node_pos_pose.get(b, (0, 0, 0))))
        base_name = e.get("name") or f"Edge-{i}"
        key = (a, b) if a < b else (b, a)
        reps = edge_repeats if (key in cloth_edge_keys or a in safe_cloth or b in safe_cloth) else 1
        for r in range(reps):
            ename = base_name if r == 0 else f"{base_name}-{r + 1}"
            e_attrs = {
                "Type": "Edge", "Length": dist, "WithSign": "0", "Fixed": "0",
                "Visible": "1", "Collisible": "1" if e.get("collisible") else "0",
                "SubNodesCount": "0", "End1": a, "End2": b,
            }
            extra_a = e.get("attrs")
            if isinstance(extra_a, dict):
                for ek, ev in extra_a.items():
                    if ek in ("Radius", "Margin1", "Margin2", "Width", "Selectable", "Force", "Visible", "Collisible"):
                        e_attrs[ek] = str(ev)
            ET.SubElement(edges_el, ename, **e_attrs)
            written_edges += 1

    existing_node_names = {n["name"] for n in active_nodes}
    existing_edge_names = {e.get("name", "") for e in final_edges}
    if merge_default_body and merge_default_pants:
        for bn in DEFAULT_BODY_EXPORT["nodes_raw"]:
            if bn["tag"] not in existing_node_names:
                ET.SubElement(nodes_el, bn["tag"], **bn["attrib"])
                existing_node_names.add(bn["tag"])
        for be in DEFAULT_BODY_EXPORT["edges"]:
            if be["name"] not in existing_edge_names:
                ET.SubElement(
                    edges_el, be["name"], Type="Edge", Length=str(be["len"]),
                    WithSign="0", Fixed="0", Visible="1", Collisible="0",
                    SubNodesCount="0", End1=be["e1"], End2=be["e2"]
                )
                existing_edge_names.add(be["name"])
                written_edges += 1

    # Write Per-Capsule Edited Body Capsules (exact individual R1, R2, M1, M2, enabled state!)
    cap_written = 0
    written_cap_names = set()
    if merge_default_body:
        if isinstance(body_capsules, list) and body_capsules:
            for c in body_capsules:
                if not c.get("on", True):
                    continue
                cedge = c.get("edge", "")
                if not cedge:
                    continue
                cat = classify_body_capsule(cedge)
                if not bp_on.get(cat, True):
                    continue
                sc = bp_scale.get(cat, 1.0)
                cname = c.get("name") or f"Capsule_{cedge}"
                r1 = max(0.5, float(c.get("r1", 6.0)) * sc)
                r2 = max(0.5, float(c.get("r2", c.get("r1", 6.0))) * sc)
                m1 = max(0.0, min(0.95, float(c.get("m1", 0.0))))
                m2 = max(0.0, min(0.95, float(c.get("m2", 0.0))))
                ET.SubElement(
                    figs_el, cname, Type="Capsule", Edge=cedge,
                    Radius1=f"{r1:.2f}", Radius2=f"{r2:.2f}",
                    Margin1=f"{m1:.4f}", Margin2=f"{m2:.4f}"
                )
                written_cap_names.add(cname)
                cap_written += 1
        else:
            for cname, cedge, cr1, cr2, cm1, cm2 in DEFAULT_BODY["caps"]:
                cat = classify_body_capsule(cedge)
                if not bp_on.get(cat, True):
                    continue
                sc = bp_scale.get(cat, 1.0)
                ET.SubElement(
                    figs_el, cname, Type="Capsule", Edge=cedge,
                    Radius1=f"{float(cr1) * sc:.2f}", Radius2=f"{float(cr2) * sc:.2f}",
                    Margin1=f"{float(cm1):.4f}", Margin2=f"{float(cm2):.4f}"
                )
                written_cap_names.add(cname)
                cap_written += 1

    if export_capsules:
        for i, c in enumerate(clean_model["capsules"], start=1):
            if not c.get("edge"): continue
            cname = c.get("name") or f"Capsule_{c['edge']}_{i}"
            if cname in written_cap_names: continue
            ET.SubElement(
                figs_el, cname, Type="Capsule", Edge=c["edge"],
                Radius1=f"{float(c.get('r1', 6.0)):.2f}",
                Radius2=f"{float(c.get('r2', c.get('r1', 6.0))):.2f}",
                Margin1=f"{float(c.get('m1', 0.0)):.4f}", Margin2=f"{float(c.get('m2', 0.0)):.4f}"
            )
            written_cap_names.add(cname)
            cap_written += 1

    written_tri_sigs = set()
    if merge_default_body:
        for bt in DEFAULT_BODY_EXPORT["base_tris"]:
            ns = (bt["n1"], bt["n2"], bt["n3"])
            if any("_1" in x for x in ns) and not bp_on["leg_1"] and any("Toe" in x or "Heel" in x for x in ns):
                continue
            if any("_2" in x for x in ns) and not bp_on["leg_2"] and any("Toe" in x or "Heel" in x for x in ns):
                continue
            if any("Finger" in x for x in ns) and not bp_on["arm_2"]:
                continue
            sig = tuple(sorted(ns))
            if sig not in written_tri_sigs:
                ET.SubElement(figs_el, bt["tag"], Type="Triangle", DoubleSided="-1", Node1=bt["n1"], Node2=bt["n2"], Node3=bt["n3"])
                written_tri_sigs.add(sig)
        if merge_default_pants:
            for pt in DEFAULT_BODY_EXPORT["pants_tris"]:
                sig = tuple(sorted((pt["n1"], pt["n2"], pt["n3"])))
                if sig not in written_tri_sigs:
                    ET.SubElement(figs_el, pt["tag"], Type="Triangle", DoubleSided="-1", Node1=pt["n1"], Node2=pt["n2"], Node3=pt["n3"])
                    written_tri_sigs.add(sig)

    for i, t in enumerate(clean_model["tris"], start=1):
        a, b, c = t["n1"], t["n2"], t["n3"]
        if a == b or b == c or a == c:
            continue
        if a not in node_pos_pose or b not in node_pos_pose or c not in node_pos_pose:
            continue
        sig = tuple(sorted((a, b, c)))
        if sig in written_tri_sigs:
            continue
        written_tri_sigs.add(sig)
        ET.SubElement(
            figs_el, t.get("name") or f"Triangle-{i}", Type="Triangle", DoubleSided="-1",
            Node1=a, Node2=b, Node3=c
        )

    # v17: Independent Default Head & Waving Tail Customizer Export (Body logic untouched!)
    ho = head_opts or {}
    if bool(ho.get("export_head", False)):
        hd_caps_on = bool(ho.get("caps_on", True))
        hd_mesh_on = bool(ho.get("mesh_on", True))
        hd_tail_on = bool(ho.get("tail_on", True))
        hd_head_r = max(4.0, min(30.0, float(ho.get("head_r", 13.0))))
        hd_neck_r = max(3.0, min(24.0, float(ho.get("neck_r", 9.0))))
        hd_top_m2 = max(0.0, min(0.90, float(ho.get("top_m2", 0.5))))
        hd_tail_len = max(0.3, min(3.0, float(ho.get("tail_len", 1.0))))
        hd_tail_wid = max(0.4, min(2.5, float(ho.get("tail_wid", 1.0))))
        hd_tail_mass = max(0.02, min(0.5, float(ho.get("tail_mass", 0.08))))
        hd_tail_atten = max(0.10, min(0.95, float(ho.get("tail_atten", 0.30))))

        # 3a. Head Capsules (Capsule_ENeck & Capsule_EHead)
        if hd_caps_on:
            for cname, cedge, cr1, cr2, cm1, cm2 in DEFAULT_HEAD.get("caps", []):
                if cname in written_cap_names:
                    continue
                if cedge == "EHead":
                    r1_v, r2_v, m1_v, m2_v = hd_head_r, hd_head_r, float(cm1), hd_top_m2
                elif cedge == "ENeck":
                    r1_v, r2_v, m1_v, m2_v = hd_neck_r * 1.11, hd_neck_r * 0.89, float(cm1), float(cm2)
                else:
                    r1_v, r2_v, m1_v, m2_v = float(cr1), float(cr2), float(cm1), float(cm2)
                ET.SubElement(
                    figs_el, cname, Type="Capsule", Edge=cedge,
                    Radius1=f"{r1_v:.2f}", Radius2=f"{r2_v:.2f}",
                    Margin1=f"{m1_v:.4f}", Margin2=f"{m2_v:.4f}"
                )
                written_cap_names.add(cname)
                cap_written += 1

        # 3b. Head Mesh & Waving Tail Nodes/Tris/3x Anti-Stretch Edges
        if hd_mesh_on or hd_tail_on:
            dh_nodes = DEFAULT_HEAD.get("nodes", [])
            dh_tris = DEFAULT_HEAD.get("tris", [])
            dh_cloth_names = {nd["n"] for nd in dh_nodes if nd.get("cl")}
            dh_node_map = {nd["n"]: nd for nd in dh_nodes}

            selected_tris = []
            needed_nodes = set()
            tail_tris_sel = []
            for a, b, c in dh_tris:
                is_tail_t = (a in dh_cloth_names) or (b in dh_cloth_names) or (c in dh_cloth_names)
                if is_tail_t and hd_tail_on:
                    selected_tris.append((a, b, c))
                    tail_tris_sel.append((a, b, c))
                    needed_nodes.update((a, b, c))
                elif (not is_tail_t) and hd_mesh_on:
                    selected_tris.append((a, b, c))
                    needed_nodes.update((a, b, c))

            # Compute official world positions for selected head nodes (with tail len/width scaling)
            tail_roots = []
            for a, b, c in tail_tris_sel:
                for v in (a, b, c):
                    if v not in dh_cloth_names and v in dh_node_map:
                        tail_roots.append(dh_node_map[v])
            if tail_roots:
                root_off = [0.0, 0.0, 0.0]
                for rnd in tail_roots:
                    ch_r, w_r = rnd.get("ch", []), rnd.get("w", [])
                    if len(ch_r) == 4 and all(cn in OFFICIAL_BONES for cn in ch_r):
                        px = sum(OFFICIAL_BONES[ch_r[k]][0] * w_r[k] for k in range(4))
                        py = sum(OFFICIAL_BONES[ch_r[k]][1] * w_r[k] for k in range(4))
                        pz = sum(OFFICIAL_BONES[ch_r[k]][2] * w_r[k] for k in range(4))
                    else:
                        px, py, pz = rnd["p"]
                    root_off[0] += px; root_off[1] += py; root_off[2] += pz
                root_off = [c / len(tail_roots) for c in root_off]
            else:
                root_off = list(OFFICIAL_BONES["NHead"])

            head_off_pos = {}
            for nd in dh_nodes:
                nm = nd["n"]
                if nm not in needed_nodes:
                    continue
                ch_n, w_n = nd.get("ch", []), nd.get("w", [])
                if len(ch_n) == 4 and all(cn in OFFICIAL_BONES for cn in ch_n):
                    ox = sum(OFFICIAL_BONES[ch_n[k]][0] * w_n[k] for k in range(4))
                    oy = sum(OFFICIAL_BONES[ch_n[k]][1] * w_n[k] for k in range(4))
                    oz = sum(OFFICIAL_BONES[ch_n[k]][2] * w_n[k] for k in range(4))
                else:
                    ox, oy, oz = float(nd["p"][0]), float(nd["p"][1]), float(nd["p"][2])
                if nm in dh_cloth_names:
                    dx, dy, dz = ox - root_off[0], oy - root_off[1], oz - root_off[2]
                    ox = root_off[0] + dx * hd_tail_wid
                    oy = root_off[1] + dy * hd_tail_wid
                    oz = root_off[2] + dz * hd_tail_len
                head_off_pos[nm] = (ox, oy, oz)

                if nm in existing_node_names:
                    continue
                existing_node_names.add(nm)
                if nm in dh_cloth_names:
                    ET.SubElement(
                        nodes_el, nm, Type="Node",
                        X=f"{ox:.3f}", Y=f"{oy:.3f}", Z=f"{oz:.3f}",
                        Mass=f"{hd_tail_mass:.2f}", Fixed="0", Visible="1",
                        Collisible="0", Passive="0", Cloth="1",
                        Attenuation=f"{hd_tail_atten:.2f}"
                    )
                else:
                    # Rigid head/root MacroNode with exact official LCC weights
                    if len(ch_n) == 4 and len(w_n) == 4:
                        ET.SubElement(
                            nodes_el, nm, Type="MacroNode",
                            X=f"{ox:.3f}", Y=f"{oy:.3f}", Z=f"{oz:.3f}",
                            Mass="1", Fixed="0", Visible="1", Collisible="0",
                            Passive="0", Cloth="0", Attenuation="0.35",
                            Child1=ch_n[0], Child2=ch_n[1], Child3=ch_n[2], Child4=ch_n[3],
                            LCC1=f"{float(w_n[0]):.5f}", LCC2=f"{float(w_n[1]):.5f}",
                            LCC3=f"{float(w_n[2]):.5f}", LCC4=f"{float(w_n[3]):.5f}"
                        )
                    else:
                        ET.SubElement(
                            nodes_el, nm, Type="Node",
                            X=f"{ox:.3f}", Y=f"{oy:.3f}", Z=f"{oz:.3f}",
                            Mass="1", Fixed="0", Visible="1", Collisible="0",
                            Passive="0", Cloth="0", Attenuation="0.35"
                        )

            # Write 3x Anti-Stretch Structural + Cross-Brace Edges for Waving Tail
            if hd_tail_on and tail_tris_sel:
                tail_pairs = set()
                for a, b, c in tail_tris_sel:
                    for u, v in ((a, b), (b, c), (c, a)):
                        if u in dh_cloth_names or v in dh_cloth_names:
                            tail_pairs.add((u, v) if u < v else (v, u))
                # Add diagonal cross-brace for tail quads sharing an edge
                t_edge_opp = {}
                for a, b, c in tail_tris_sel:
                    for u, v, opp in ((a, b, c), (b, c, a), (c, a, b)):
                        ek = (u, v) if u < v else (v, u)
                        if ek not in t_edge_opp:
                            t_edge_opp[ek] = opp
                        else:
                            o2 = t_edge_opp[ek]
                            if o2 and o2 != opp and (opp in dh_cloth_names or o2 in dh_cloth_names):
                                tail_pairs.add((opp, o2) if opp < o2 else (o2, opp))
                t_eidx = 1
                for u, v in sorted(tail_pairs):
                    pu, pv = head_off_pos.get(u), head_off_pos.get(v)
                    if not pu or not pv:
                        continue
                    elen = math.sqrt((pu[0]-pv[0])**2 + (pu[1]-pv[1])**2 + (pu[2]-pv[2])**2)
                    for rep in range(edge_repeats):
                        enm = f"HEAD-TailEdge{t_eidx}" + ("" if rep == 0 else f"_r{rep}")
                        if enm not in existing_edge_names:
                            ET.SubElement(
                                edges_el, enm, Type="Edge", Length=f"{elen:.3f}",
                                WithSign="0", Fixed="0", Visible="1", Collisible="0",
                                SubNodesCount="0", End1=u, End2=v
                            )
                            existing_edge_names.add(enm)
                            written_edges += 1
                    t_eidx += 1

            # Write Head & Tail Triangles
            for ti_h, (a, b, c) in enumerate(selected_tris, start=1):
                sig = tuple(sorted((a, b, c)))
                if sig in written_tri_sigs:
                    continue
                written_tri_sigs.add(sig)
                ET.SubElement(
                    figs_el, f"HEAD-Tri{ti_h}", Type="Triangle", DoubleSided="-1",
                    Node1=a, Node2=b, Node3=c
                )

    raw = ET.tostring(root, encoding="unicode")
    xml_out = ('<?xml version="1.0" encoding="utf-8"?>\n' + raw) if compact else minidom.parseString(raw).toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    return xml_out, len(safe_cloth), auto_pinned, written_edges, cap_written




def run_sf2_safety_check(model, pose_name="standing", rig_mode="AUTO_ARMOR", cloth_opts=None):
    bones = get_pose_bones(pose_name)
    nodes = model.get("nodes") or []
    edges = model.get("edges") or []
    tris = model.get("tris") or []
    caps = model.get("capsules") or []
    cloth_opts = cloth_opts or {}

    issues = []
    node_map = {n["name"]: n for n in nodes}
    cloth_nodes = [n for n in nodes if n.get("cloth")]

    if len(tris) > 1500:
        issues.append({"level": "warn", "code": "HIGH_TRIS", "msg": f"Triangle count high ({len(tris)} tris). SF2 smooth FPS ke liye ~400-1200 tris best rehte hain (Optimize use karein)."})
    elif len(nodes) == 0 and len(caps) == 0:
        issues.append({"level": "warn", "code": "EMPTY", "msg": "Abhi koi custom mesh/capsule nahi hai — sirf Default Body export hogi."})

    bad_coords = 0
    for n in nodes:
        for ax in ("x", "y", "z"):
            v = float(n.get(ax, 0.0))
            if math.isnan(v) or math.isinf(v) or abs(v) > 2000.0:
                bad_coords += 1
                break
    if bad_coords:
        issues.append({"level": "error", "code": "BAD_COORDS", "msg": f"{bad_coords} dots mein NaN ya extreme (>2000) coordinates hain!"})

    broken_tris = 0
    degen_tris = 0
    for t in tris:
        a, b, c = t.get("n1"), t.get("n2"), t.get("n3")
        if a not in node_map or b not in node_map or c not in node_map:
            broken_tris += 1
        elif a == b or b == c or a == c:
            degen_tris += 1
    if broken_tris:
        issues.append({"level": "error", "code": "BROKEN_TRIS", "msg": f"{broken_tris} triangles missing nodes ko point kar rahe hain (Auto-Fix se saaf hoga)."})
    if degen_tris:
        issues.append({"level": "warn", "code": "DEGEN_TRIS", "msg": f"{degen_tris} degenerate (zero-area) triangles mile."})

    edge_names = set(SKEL_EDGES.keys()) | {e.get("name", "") for e in edges if e.get("name")}
    broken_caps = [c.get("name", "?") for c in caps if not c.get("edge") or c.get("edge") not in edge_names]
    if broken_caps:
        issues.append({"level": "error", "code": "BROKEN_CAPS", "msg": f"{len(broken_caps)} custom capsule(s) ka Edge missing hai: {', '.join(broken_caps[:4])}"})

    safe_cloth, auto_pinned = sanitize_cloth_nodes(model, auto_root_pin=bool(cloth_opts.get("auto_root_pin", True)))
    if cloth_nodes:
        if auto_pinned > 0:
            issues.append({"level": "warn", "code": "CLOTH_UNPINNED", "msg": f"{auto_pinned} floating cloth dots bina rigid anchor ke the — Export mein auto-pin ho jayenge."})
        if int(cloth_opts.get("edge_repeats", 3)) < 2:
            issues.append({"level": "warn", "code": "CLOTH_STIFFNESS", "msg": "Cloth Edge Stiffness 1x hai — SF2 mein stretch rokne ke liye 3x recommended hai."})

    if rig_mode in ("AUTO_ARMOR", "AUTO_FULL_BODY", "CHEST") and "NNeck" in bones:
        neck_y = bones["NNeck"][1]
        high_non_helmet = [
            n for n in nodes
            if float(n.get("y", 0)) > neck_y + 4.0
            and n.get("rig_override") != "HELMET"
            and not n.get("cloth")
            and not any(tag in str(n.get("part", "")) for tag in ("FloatingOrbs", "BackWeapon", "HangProp", "KasaHat", "DefaultHead"))
        ]
        if len(high_non_helmet) > 8:
            issues.append({"level": "warn", "code": "NECK_TOUCH", "msg": f"{len(high_non_helmet)} non-helmet dots NNeck se upar hain — agar helmet/head touch ho to 'Fix Head Touch' ya HELMET rig use karein."})

    errors = sum(1 for x in issues if x["level"] == "error")
    warns = sum(1 for x in issues if x["level"] == "warn")
    return {
        "ok": errors == 0,
        "summary": {
            "nodes": len(nodes),
            "tris": len(tris),
            "edges": len(edges),
            "custom_capsules": len(caps),
            "cloth_nodes": len(cloth_nodes),
            "safe_cloth": len(safe_cloth),
            "errors": errors,
            "warnings": warns,
        },
        "issues": issues,
    }


MDL_HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta id="mdlVpMeta" name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
</div>
</div>

<script>
(function(){
  if (window.self === window.top && (localStorage.getItem('sf2_view_mode') || 'desktop') === 'desktop') {
    document.getElementById('mdlVpMeta').setAttribute('content', 'width=1024');
    document.documentElement.classList.add('desktop-mode');
  } else if (window.self !== window.top && (localStorage.getItem('sf2_view_mode') || 'desktop') === 'desktop') {
    document.documentElement.classList.add('desktop-mode');
  }
})();
</script>
<title>MDL Studio Pro v25 — Limb Cloth, Capsule Looks & Dangling Ornaments</title>
<style>
  :root {
    --bg: #090d16; --surface: #111827; --surface-2: #161f33; --border: #243047;
    --text: #f1f5f9; --muted: #94a3b8; --accent: #38bdf8; --primary: #6366f1;
    --success: #10b981; --purple: #a855f7; --warn: #f59e0b; --danger: #ef4444;
  }
  * { box-sizing: border-box; font-family: 'Inter', system-ui, -apple-system, sans-serif; }
  body { margin: 0; background: var(--bg); color: var(--text); min-height: 100vh; display: flex; flex-direction: column; }
  header {
    background: linear-gradient(180deg, #131c2e 0%, #0f1625 100%);
    padding: 8px 12px; border-bottom: 1px solid var(--border);
    display: flex; gap: 6px; flex-wrap: wrap; align-items: center; justify-content: space-between;
  }
  .brand { display: flex; align-items: center; gap: 7px; }
  .logo-dot {
    width: 28px; height: 26px; border-radius: 7px;
    background: linear-gradient(135deg, #f59e0b, #6366f1);
    display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 11px; color: #fff;
  }
  .brand h1 { font-size: 14.5px; margin: 0; color: #fff; }
  .badge { font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; background: rgba(245,158,11,0.18); color: #fbbf24; border: 1px solid rgba(245,158,11,0.45); }
  .btn { background: var(--success); color: #fff; border: none; padding: 6px 9px; border-radius: 7px; font-size: 11.5px; cursor: pointer; font-weight: 600; display: inline-flex; align-items: center; gap: 4px; user-select: none; }
  .btn.sec { background: var(--surface-2); border: 1px solid var(--border); color: #cbd5e1; }
  .btn.blue { background: var(--primary); }
  .btn.purple { background: var(--purple); }
  .btn.warn { background: var(--warn); color: #090d16; }
  .btn.danger { background: rgba(239,68,68,0.16); color: #fca5a5; border: 1px solid rgba(239,68,68,0.45); }
  .btn.tool-on { background: var(--accent); color: #090d16; box-shadow: 0 0 10px rgba(56,189,248,0.45); }
  .btn.sm { padding: 4px 7px; font-size: 11px; }

  #viewportWrap {
    position: relative; width: 100%; height: 44vh; min-height: 210px;
    background: radial-gradient(circle at center, #11192c 0%, #070a12 100%);
    border-bottom: 1px solid var(--border); overflow: hidden; touch-action: none;
    transition: height 0.18s ease;
  }
  .split-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    padding: 4px 10px; background: #0c1322; border-bottom: 1px solid var(--border);
    font-size: 11px; color: #94a3b8; flex-wrap: wrap;
  }
  .split-bar .sb-group { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
  .sb-btn {
    background: #1e293b; color: #cbd5e1; border: 1px solid #334155;
    border-radius: 6px; padding: 2px 7px; font-size: 10.5px; font-weight: 700; cursor: pointer;
  }
  .sb-btn.on { background: #38bdf8; color: #090d16; border-color: #38bdf8; }
  body.side-split #workspaceSplit, body.blender-ui #workspaceSplit {
    display: flex; flex-direction: row; height: calc(100vh - 46px); overflow: hidden;
  }
  body.side-split #viewportWrap, body.blender-ui #viewportWrap {
    width: 63%; height: 100% !important; min-height: 0; border-bottom: none;
    border-right: 1px solid var(--border); flex-shrink: 0;
  }
  body.side-split #controlsWrap, body.blender-ui #controlsWrap {
    width: 37%; height: 100%; overflow-y: auto; flex: 1; background: #0b111e;
  }
  body.blender-ui .tool-bar {
    flex-direction: column; max-width: 72px; top: 8px; left: 6px; bottom: 44px;
    overflow-y: auto; gap: 3px; padding: 4px; background: rgba(9, 13, 22, 0.82);
    border: 1px solid rgba(51, 65, 85, 0.85); border-radius: 10px;
  }
  body.blender-ui .tool-bar .btn { width: 100%; padding: 4px 4px; font-size: 9.5px; text-align: center; }
  body.blender-ui .tool-bar select { width: 100%; font-size: 9.5px; padding: 2px; }
  .timeline-dock {
    position: absolute; left: 82px; right: 8px; bottom: 6px; z-index: 6;
    display: none; align-items: center; gap: 5px; flex-wrap: nowrap; overflow-x: auto;
    padding: 4px 8px; background: rgba(9, 13, 22, 0.88);
    border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 9px; font-size: 10.5px;
  }
  body.blender-ui .timeline-dock { display: flex; }
  .pose-pill { color: #facc15; font-weight: 700; white-space: nowrap; font-size: 10.5px; }
  #glCanvas, #labelCanvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
  #labelCanvas { pointer-events: none; }
  .cam-bar { position: absolute; top: 8px; right: 8px; display: flex; flex-direction: column; gap: 4px; z-index: 5; }
  .tool-bar {
    position: absolute; top: 8px; left: 8px; display: flex; flex-wrap: wrap; gap: 4px; align-items: center; z-index: 5;
    background: rgba(9, 13, 22, 0.88); padding: 5px; border-radius: 8px; border: 1px solid var(--border); max-width: 81%;
  }
  .focus-bar {
    position: absolute; bottom: 8px; right: 8px; display: flex; gap: 4px; z-index: 5;
    background: rgba(9, 13, 22, 0.88); padding: 4px; border-radius: 7px; border: 1px solid var(--border);
  }
  .stats-pill {
    position: absolute; bottom: 8px; left: 8px; font-size: 10.5px; color: #cbd5e1; z-index: 5;
    background: rgba(9, 13, 22, 0.88); padding: 4px 8px; border-radius: 6px; border: 1px solid var(--border);
  }
  #status { font-size: 12px; color: #34d399; padding: 6px 12px; background: #0c1424; border-bottom: 1px solid var(--border); }
  #partsStrip {
    display: flex; align-items: center; gap: 5px; padding: 6px 10px; overflow-x: auto;
    background: #0d1526; border-bottom: 1px solid var(--border); min-height: 36px;
  }
  .pchip {
    display: inline-flex; align-items: center; gap: 4px; padding: 3px 7px; border-radius: 999px;
    background: #162136; border: 1px solid #2b3a55; color: #cbd5e1; font-size: 11px; font-weight: 600;
    white-space: nowrap; cursor: pointer; user-select: none;
  }
  .pchip.active {
    background: rgba(56,189,248,0.20); border-color: #38bdf8; color: #e0f2fe;
    box-shadow: 0 0 8px rgba(56,189,248,0.32);
  }
  .pchip.hidden-part { opacity: 0.48; border-style: dashed; }
  .pchip-act {
    background: rgba(15,23,42,0.75); border: none; color: #94a3b8; border-radius: 50%;
    width: 17px; height: 17px; font-size: 10px; line-height: 1; padding: 0; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .pchip-act:hover { color: #fff; background: #334155; }
  .pchip-act.del:hover { color: #fff; background: #dc2626; }

  .tabs { display: flex; background: var(--surface); border-bottom: 1px solid var(--border); padding: 0 8px; gap: 3px; overflow-x: auto; }
  .tab { padding: 9px 10px; cursor: pointer; font-size: 11.8px; font-weight: 600; color: var(--muted); border-bottom: 2px solid transparent; white-space: nowrap; }
  .tab.active { color: var(--accent); border-bottom-color: var(--accent); }

  .view { display: none; padding: 11px; max-width: 860px; width: 100%; margin: 0 auto; }
  html.desktop-mode .view { max-width: 980px; }
  html.desktop-mode #viewportWrap { height: 52vh; min-height: 360px; }
  .view.active { display: block; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 11px; padding: 11px; margin-bottom: 10px; }
  .row { display: flex; gap: 6px; margin-bottom: 7px; flex-wrap: wrap; align-items: center; }
  .lbl { font-size: 11.5px; width: 110px; color: var(--muted); font-weight: 500; }
  input, select { background: #0b1220; color: var(--text); border: 1px solid var(--border); padding: 6px 8px; border-radius: 7px; font-size: 12px; outline: none; }
  input[type="range"] { padding: 0; accent-color: var(--accent); }
  input[type="checkbox"] { width: 15px; height: 15px; accent-color: var(--accent); }
  .hint { font-size: 11px; color: var(--muted); margin: 0 0 8px 0; line-height: 1.45; }
  pre { font-size: 11px; white-space: pre-wrap; word-break: break-all; color: var(--muted); background: #070b13; padding: 10px; border-radius: 8px; border: 1px solid #1b2538; max-height: 220px; overflow-y: auto; }
  .xf-row { display: flex; align-items: center; gap: 5px; margin-bottom: 6px; background: #0b1220; padding: 5px 8px; border-radius: 8px; border: 1px solid #1e293b; }
  .xf-lbl { font-size: 11px; font-weight: 700; width: 66px; color: #cbd5e1; }
  .xf-val { font-size: 11px; width: 42px; text-align: right; color: #38bdf8; font-weight: 700; }
  .grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 6px; }
  .part-chip { background: #0b1220; border: 1px solid var(--border); padding: 7px 9px; border-radius: 8px; display: flex; flex-direction: column; gap: 4px; }
  #shutdownOverlay { display: none; position: fixed; inset: 0; background: rgba(9,13,22,0.94); z-index: 999; align-items: center; justify-content: center; text-align: center; padding: 24px; }

  /* ===== v21 TRUE BLENDER DARK UI (SIMPLE, CLEAN & LIGHTWEIGHT) ===== */
  body.blender-ui {
    --bg: #1d1d1d; --panel: #242424; --card: #2c2c2c; --border: #3a3a3a;
    background: #1d1d1d !important; color: #e2e2e2 !important;
  }
  body.blender-ui header {
    padding: 3px 8px !important; min-height: 32px !important;
    background: #181818 !important; border-bottom: 1px solid #333 !important;
  }
  body.blender-ui header h1 { font-size: 12.5px !important; color: #f1f5f9 !important; }
  body.blender-ui header .logo-dot { font-size: 10px !important; padding: 2px 6px !important; background: #e87d0d !important; color: #fff !important; }
  body.blender-ui header .btn { padding: 3px 7px !important; font-size: 10.5px !important; border-radius: 4px !important; }
  .bl-menu-btn {
    background: #303030; color: #f1f5f9; border: 1px solid #484848;
    border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: 700; cursor: pointer;
  }
  .bl-menu-btn:hover, .bl-menu-btn.on { background: #4772b3; border-color: #5b8ad1; color: #fff; }
  body.blender-ui #workspaceSplit { height: calc(100vh - 34px) !important; }
  body.blender-ui #viewportWrap {
    width: 72% !important; background: radial-gradient(circle at center, #2d2d2d 0%, #1e1e1e 100%) !important;
    border-right: 1px solid #383838 !important; transition: width 0.16s ease;
  }
  body.blender-ui #controlsWrap {
    width: 28% !important; background: #232323 !important; transition: width 0.16s ease;
  }
  body.blender-ui.panel-collapsed #viewportWrap { width: 100% !important; border-right: none !important; }
  body.blender-ui.panel-collapsed #controlsWrap { display: none !important; }

  /* Slim 38px Blender Icon-Only Left Tool Shelf */
  body.blender-ui .tool-bar {
    flex-direction: column !important; width: 38px !important; max-width: 38px !important;
    top: 6px !important; left: 6px !important; bottom: 38px !important;
    padding: 3px !important; gap: 3px !important;
    background: rgba(30, 30, 30, 0.88) !important; border: 1px solid #3d3d3d !important; border-radius: 6px !important;
  }
  body.blender-ui .tool-bar .btn {
    width: 30px !important; height: 26px !important; padding: 0 !important;
    font-size: 12px !important; line-height: 26px !important; text-align: center !important;
    border-radius: 4px !important; overflow: hidden !important; background: #2c2c2c; color: #d4d4d4; border-color: #3f3f3f;
  }
  body.blender-ui .tool-bar .btn.tool-on { background: #4772b3 !important; color: #fff !important; border-color: #6b96d6 !important; box-shadow: none !important; }
  body.blender-ui .tool-bar #btnPose, body.blender-ui .tool-bar #btnPlay, body.blender-ui .tool-bar #animTypeSel {
    font-size: 9px !important; height: 22px !important; line-height: 20px !important; width: 30px !important; padding: 0 !important;
  }
  body.blender-ui .cam-bar { top: 6px !important; right: 6px !important; flex-direction: row !important; gap: 3px !important; }
  body.blender-ui .cam-bar .btn { padding: 2px 6px !important; font-size: 10px !important; border-radius: 4px !important; background: rgba(34,34,34,0.86); }
  body.blender-ui .focus-bar { bottom: 38px !important; right: 6px !important; gap: 3px !important; }
  body.blender-ui .focus-bar .btn { padding: 2px 5px !important; font-size: 9.5px !important; border-radius: 4px !important; }
  body.blender-ui .stats-pill { display: none !important; }
  body.blender-ui .timeline-dock {
    left: 50px !important; right: 6px !important; bottom: 5px !important;
    padding: 3px 7px !important; background: rgba(24, 24, 24, 0.90) !important;
    border: 1px solid #3a3a3a !important; border-radius: 5px !important;
  }
  body.blender-ui .card { background: #2b2b2b !important; border-color: #3c3c3c !important; padding: 7px !important; margin-bottom: 6px !important; border-radius: 6px !important; }
  body.blender-ui .tabs { background: #1e1e1e !important; padding: 3px !important; gap: 2px !important; }
  body.blender-ui .tab { padding: 4px 6px !important; font-size: 10px !important; border-radius: 4px !important; }
  body.blender-ui .tab.active { background: #4772b3 !important; color: #fff !important; }
  body.blender-ui #status { font-size: 10px !important; padding: 3px 7px !important; background: #1c1c1c !important; }
  body.blender-ui .split-bar { padding: 3px 6px !important; background: #1e1e1e !important; }

  /* Blender Multi-Column Floating Popover Menu (+ Add / Tools) */
  #blenderPopoverBackdrop {
    display: none; position: fixed; inset: 0; z-index: 90; background: rgba(0, 0, 0, 0.35);
  }
  #blenderPopover {
    display: none; position: fixed; top: 38px; left: 48px; right: 12px; max-width: 680px;
    max-height: calc(100vh - 50px); overflow-y: auto; z-index: 95;
    background: #1c1c1c; border: 1px solid #4a4a4a; border-radius: 7px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.72); padding: 10px 12px;
  }
  .bl-pop-grid { display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 10px; }
  .bl-pop-col h5 {
    margin: 0 0 6px 0; padding-bottom: 4px; font-size: 11px; color: #9ca3af;
    border-bottom: 1px solid #333; font-weight: 700; letter-spacing: 0.3px;
  }
  .bl-pop-item {
    display: flex; align-items: center; gap: 6px; width: 100%; text-align: left;
    background: transparent; border: none; color: #e5e7eb; padding: 4px 6px;
    font-size: 11px; border-radius: 4px; cursor: pointer;
  }
  .bl-pop-item:hover { background: #4772b3; color: #fff; }
  .bl-pop-item span.ic { width: 15px; text-align: center; opacity: 0.9; }

  /* ===== v23 UNIFIED ADJUST HUB + BLENDER OUTLINER PART MANAGER ===== */
  body.blender-ui .xf-row { gap: 3px !important; margin-bottom: 5px !important; }
  body.blender-ui .xf-lbl { width: 54px !important; font-size: 10px !important; flex-shrink: 0; }
  body.blender-ui .xf-val { width: 32px !important; font-size: 10px !important; text-align: right; flex-shrink: 0; }
  body.blender-ui .xf-row input[type="range"] { min-width: 0 !important; flex: 1 !important; }
  body.blender-ui .xf-row .btn.sm { padding: 2px 5px !important; font-size: 10px !important; }
  #partsStrip {
    display: flex; flex-direction: column; gap: 4px; max-height: 112px;
    overflow-y: auto; padding: 4px 6px !important; background: #191919 !important;
    border-bottom: 1px solid #333;
  }
  .outliner-row {
    display: flex; align-items: center; justify-content: space-between; gap: 4px;
    padding: 4px 6px; border-radius: 5px; background: #262626; border: 1px solid #383838;
    font-size: 11px; color: #e2e8f0; cursor: pointer;
  }
  .outliner-row.active { background: #1e3a5f; border-color: #38bdf8; color: #fff; font-weight: 700; }
  .outliner-name { flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .outliner-acts { display: flex; gap: 3px; flex-shrink: 0; }
  .ol-btn {
    border: 1px solid #475569; background: #1e293b; color: #e2e8f0;
    border-radius: 4px; padding: 2px 6px; font-size: 11px; cursor: pointer; line-height: 1.2;
  }
  .ol-btn.del { background: #7f1d1d; border-color: #ef4444; color: #fecaca; font-weight: 700; }
  .ol-btn.on { background: #38bdf8; color: #090d16; border-color: #38bdf8; }
</style>
</head>
<body>

<div id="shutdownOverlay">
  <div class="card" style="max-width:360px; padding:22px;">
    <h2 style="margin:0 0 8px 0;">Server Band Ho Gaya</h2>
    <p style="margin:0; font-size:13px; color:#94a3b8;">MDL Studio Pro v25 cleanly close ho gaya hai.</p>
  </div>
</div>

<header>
  <div class="brand">
    <div class="logo-dot">v24</div>
    <h1>SF2 MDL</h1>
    <button class="bl-menu-btn" id="blAddMenuBtn" onclick="toggleBlenderMenu()">+ Add &#9662;</button>
    <button class="bl-menu-btn" style="background:#1e3a5f; border-color:#38bdf8;" onclick="blAction('tab', 'transform')">&#9881; Adjust</button>
    <button class="bl-menu-btn" onclick="blAction('tab', 'capsules')">Armor</button>
    <button class="bl-menu-btn" onclick="blAction('tab', 'build')">Weapons</button>
    <button class="bl-menu-btn" onclick="blAction('tab', 'dots')">Dots</button>
    <button class="bl-menu-btn" onclick="blAction('tab', 'xml')">Physics</button>
    <button class="bl-menu-btn on" id="blPanelToggleBtn" onclick="toggleRightPanel()">Panel &#9704;</button>
  </div>
  <div style="display:flex; gap:5px; flex-wrap:wrap;">
    <button class="btn sec" onclick="undoMesh()">&#8630; Undo</button>
    <button class="btn purple" onclick="exportXml(true)">Save XML</button>
    <button class="btn warn" onclick="exportXml(false)">Export</button>
</div>
</header>

<div id="blenderPopoverBackdrop" onclick="closeBlenderMenu()"></div>
<div id="blenderPopover">
  <div class="bl-pop-grid">
    <div class="bl-pop-col">
      <h5>Armor &amp; Head</h5>
      <button class="bl-pop-item" onclick="blAction('tab', 'capsules')"><span class="ic">🛡</span>Body Capsules</button>
      <button class="bl-pop-item" onclick="blAction('tab', 'capsules')"><span class="ic">👤</span>Head &amp; Waving Tail</button>
      <button class="bl-pop-item" onclick="blAction('tab', 'build')"><span class="ic">👒</span>Samurai Kasa Hat</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'sode_shoulders')"><span class="ic">🥋</span>Sode Shoulders</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'oni_horns')"><span class="ic">👹</span>Oni Demon Horns</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'kabuto_crest')"><span class="ic">🌙</span>Kabuto Moon Crest</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'halo_crown')"><span class="ic">⭕</span>Divine Halo Ring</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'kitsune_ears')"><span class="ic">🦊</span>Kitsune Fox Ears</button>
      <button class="bl-pop-item" onclick="blAction('tab', 'project')"><span class="ic">📂</span>Import XML / OBJ</button>
    </div>
    <div class="bl-pop-col">
      <h5>Back Weapons</h5>
      <button class="bl-pop-item" onclick="blAction('bw', 'quiver_arrows')"><span class="ic">🏹</span>Realistic Quiver</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'bow_quiver')"><span class="ic">🎯</span>Yumi Bow + Quiver</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'dual_katanas')"><span class="ic">⚔</span>Dual Katanas</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'giant_odachi')"><span class="ic">🗡</span>Giant Odachi</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'war_fan')"><span class="ic">🪭</span>Samurai War Fan</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'ninja_scroll')"><span class="ic">📜</span>Ninja Scroll</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'demon_wings')"><span class="ic">🦇</span>Demon Wings</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'dual_axes')"><span class="ic">🪓</span>Twin Battle Axes</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'kanabo_club')"><span class="ic">🏏</span>Oni Kanabo Club</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'sashimono_flag')"><span class="ic">🚩</span>Samurai Back Banner</button>
      <button class="bl-pop-item" onclick="blAction('bw', 'dragon_tail')"><span class="ic">🐉</span>Swinging Dragon Tail</button>
    </div>
    <div class="bl-pop-col">
      <h5>Cloth &amp; Hanging</h5>
      <button class="bl-pop-item" onclick="blAction('sig', 'torn_cape')"><span class="ic">🧥</span>Heavy Battle Cape</button>
      <button class="bl-pop-item" onclick="blAction('sig', 'neck_scarf')"><span class="ic">🧣</span>Flowing Scarf</button>
      <button class="bl-pop-item" onclick="blAction('hp', 'back_pole_matka')"><span class="ic">🏺</span>Pole + Hanging Matka</button>
      <button class="bl-pop-item" onclick="blAction('hp', 'shoulder_lantern')"><span class="ic">🏮</span>Hanging Lantern</button>
      <button class="bl-pop-item" onclick="blAction('hp', 'waist_pouch')"><span class="ic">🎒</span>Swinging Bag/Pouch</button>
      <button class="bl-pop-item" onclick="blAction('limb', 'shin_wraps')"><span class="ic">🦵</span>Shin Leg Wraps</button>
      <button class="bl-pop-item" onclick="blAction('limb', 'kimono_sleeves')"><span class="ic">👘</span>Kimono Sleeves</button>
    </div>
    <div class="bl-pop-col">
      <h5>Dots &amp; Physics</h5>
      <button class="bl-pop-item" onclick="blAction('fn', 'addFreeDot')"><span class="ic">➕</span>Add Free Dot</button>
      <button class="bl-pop-item" onclick="blAction('fn', 'connectSelectedDots')"><span class="ic">🔗</span>Connect Chain (2+)</button>
      <button class="bl-pop-item" onclick="blAction('fn', 'makeTriangleFromDots')"><span class="ic">🔺</span>Make Face (3/4)</button>
      <button class="bl-pop-item" onclick="blAction('fn', 'connectWithPhysicsRope')"><span class="ic">🪢</span>+ Hanging Rope (2)</button>
      <button class="bl-pop-item" onclick="blAction('fn', 'optimizeClothAntiScatter')"><span class="ic">✨</span>Optimize Cloth (3x)</button>
      <button class="bl-pop-item" onclick="blAction('tab', 'xml')"><span class="ic">✅</span>Safety Check &amp; XML</button>
    </div>
  </div>
</div>

<div id="workspaceSplit">
<div id="viewportWrap">
  <canvas id="glCanvas"></canvas>
  <canvas id="labelCanvas"></canvas>
  <div class="tool-bar">
    <button class="btn tool-on" id="modeOrbit" onclick="setTool('orbit')" title="Orbit Camera">&#10227;</button>
    <button class="btn sec" id="modePan" onclick="setTool('pan')" title="Pan Camera">&#10021;</button>
    <button class="btn sec" id="modePickpart" onclick="setTool('pickpart')" title="Pick Part">&#9707;</button>
    <button class="btn sec" id="modePickcap" onclick="setTool('pickcap')" title="Pick Capsule">&#11053;</button>
    <button class="btn sec" id="modeSelect" onclick="setTool('select')" title="Pick Dot">&#9673;</button>
    <button class="btn sec" id="modeGrab" onclick="setTool('grab')" title="Grab Sculpt">&#9995;</button>
    <button class="btn sec" id="modeCut" onclick="setTool('cut')" title="Cut Mesh">&#9986;</button>
    <button class="btn sec" id="modeCloth" onclick="setTool('cloth')" title="Cloth Paint">&#12336;</button>
    <button class="btn sec" id="modePosebone" onclick="setTool('posebone')" title="Pose Bone (Drag Bone)">&#129460;</button>
    <button class="btn sec" id="modeSnapbone" onclick="setTool('snapbone')" title="Snap Armor to Bone">&#129522;</button>
    <button class="btn sec" id="modeErase" onclick="setTool('erase')" title="Erase">&#9003;</button>
    <button class="btn warn" id="btnPose" onclick="togglePose()" title="Toggle Pose (Standing / Official)">&#129485;</button>
    <button class="btn" id="btnPlay" onclick="toggleAnim()" title="Play / Pause Animation">&#9654;</button>
    <select id="animTypeSel" title="Combat Motion Preview" style="padding:4px 6px; font-size:11px; background:#0f172a; color:#38bdf8; border-color:#38bdf8;">
      <option value="idle" selected>Idle</option>
      <option value="kick">Kick</option>
      <option value="jump">Jump</option>
      <option value="slash">Slash</option>
    </select>
  </div>
  <div class="cam-bar">
    <button class="btn sec" onclick="setCam('front')">Front</button>
    <button class="btn sec" onclick="setCam('side')">Side</button>
    <button class="btn sec" onclick="setCam('top')">Top</button>
    <button class="btn warn" onclick="setCam('3d')">3D</button>
    <button class="btn sec" onclick="fitCamera()">Fit</button>
  </div>
  <div class="focus-bar">
    <button class="btn sec sm" onclick="focusZone('head')">Head</button>
    <button class="btn sec sm" onclick="focusZone('chest')">Chest</button>
    <button class="btn sec sm" onclick="focusZone('hip')">Hip</button>
    <button class="btn sec sm" onclick="focusZone('legs')">Legs</button>
  </div>
  <div class="stats-pill" id="statsPill">Default SF2 Body (82 caps) + Head</div>
  <div class="timeline-dock" id="timelineDock">
    <span class="pose-pill" id="poseBonePill">Blender Pose</span>
    <button class="sb-btn" onclick="resetManualBonePose()">Reset Pose</button>
    <button class="sb-btn" id="lockPartBtn" onclick="toggleLockActivePart()">🔓 Unlocked</button>
    <button class="sb-btn" onclick="setTool('posebone')">🦴 Drag Bone</button>
    <button class="sb-btn" onclick="setTool('snapbone')">🧲 Snap Armor</button>
    <button class="sb-btn" id="dockLblBtn" onclick="quickToggleLabels()">🏷 Labels</button>
  </div>
</div>
<div id="controlsWrap">
<div class="split-bar">
  <div class="sb-group">
    <span>3D View:</span>
    <button class="sb-btn" id="sb30" onclick="setViewportLayout('30')">Compact</button>
    <button class="sb-btn on" id="sb44" onclick="setViewportLayout('44')">Balanced</button>
    <button class="sb-btn" id="sb66" onclick="setViewportLayout('66')">Big 3D</button>
    <button class="sb-btn" id="sbSide" onclick="setViewportLayout('blender')">Blender UI</button>
  </div>
  <div class="sb-group">
    <button class="sb-btn on" id="sbHeadBtn" onclick="quickToggleDefHead()">Head: ON</button>
    <button class="sb-btn" onclick="focusZone('head')">Zoom Head</button>
  </div>
</div>

<div id="status">Ready v14 — Tab 4 mein New Capsule Looks lagayein, Tab 5 mein Haath/Pair/Jangh ke Loose Cloth & Head/Limb Ornaments add karein!</div>
<div id="partsStrip"><span style="font-size:11px; color:#64748b;">Parts: Koi custom flag/armor nahi — Tab 1 se import karein ya Tab 5 se banayein.</span></div>

<div class="tabs">
  <div class="tab active" onclick="switchTab('project', this)">1. Import & Fit</div>
  <div class="tab" onclick="switchTab('transform', this)">2. Adjust &amp; Shape</div>
  <div class="tab" onclick="switchTab('dots', this)">3. Dots & Sculpt</div>
  <div class="tab" onclick="switchTab('capsules', this)">4. Per-Capsule & Combo</div>
  <div class="tab" onclick="switchTab('build', this)">5. Scratch & Shapes</div>
  <div class="tab" onclick="switchTab('xml', this)">6. Cloth & XML</div>
</div>

<!-- TAB 1: IMPORT & FIT -->
<div id="tab-project" class="view active">
  <div class="card">
    <div class="row">
      <span class="lbl">SF2 Folder Files:</span>
      <select id="quickFileList" style="flex:1;" onchange="onQuickLoad(this.value)">
        <option value="">Select .xml / .obj from SF2 folder...</option>
      </select>
      <button class="btn sec" onclick="refreshFiles()">&#8635;</button>
    </div>
    <div class="row">
      <span class="lbl" style="color:#34d399;">+ Merge Extra:</span>
      <select id="mergeFileList" style="flex:1;">
        <option value="">Add 2nd Armor / Weapon from SF2 folder...</option>
      </select>
      <button class="btn sm" onclick="onQuickMerge()">+ Merge</button>
    </div>
    <div class="row">
      <span class="lbl">Model Name:</span>
      <input type="text" id="modelName" value="custom_armor" style="flex:1;">
    </div>
    <div class="row">
      <label class="btn blue">Import SF2 .XML<input type="file" id="xmlPicker" accept=".xml,*/*" hidden onchange="onPickXml(false)"></label>
      <label class="btn">+ Add Extra .XML<input type="file" id="xmlAddPicker" accept=".xml,*/*" hidden onchange="onPickXml(true)"></label>
      <label class="btn purple">Import 3D .OBJ<input type="file" id="objPicker" accept=".obj,*/*" hidden onchange="onPickObj(false)"></label>
      <label class="btn sec">+ Add Extra .OBJ<input type="file" id="objAddPicker" accept=".obj,*/*" hidden onchange="onPickObj(true)"></label>
      <button class="btn danger" onclick="clearCustomModel()">Clear</button>
    </div>
    <div class="row">
      <span class="lbl">Export Rig Mode:</span>
      <select id="rigMode" style="flex:1;" onchange="onRigModeChange()">
        <option value="AUTO_ARMOR" selected>Official SF2 Armor (3-Zone Torso: Chest / Stomach / Hip)</option>
        <option value="AUTO_FULL_BODY">Full-Body Armor (Torso + Exact 45/60 Arms & Legs)</option>
        <option value="HELMET">Helmet (Official NTop / NHeadF / NHeadS)</option>
        <option value="WEAPON_1">Weapon 1 (Right Hand)</option>
        <option value="WEAPON_2">Weapon 2 (Left Hand)</option>
        <option value="KEEP">Keep Existing XML MacroNodes</option>
      </select>
    </div>
    <div class="row">
      <span class="lbl" style="color:#38bdf8;">Active Part:</span>
      <select id="activePartSel" style="flex:1;" onchange="onActivePartChange()">
        <option value="ALL">All Parts</option>
      </select>
      <button class="btn sec sm" onclick="duplicateActivePart()">Copy</button>
      <button class="btn danger sm" onclick="deleteActivePart()">Delete</button>
    </div>
    <div class="row" style="margin-bottom:0; background:#0b1220; padding:6px 8px; border-radius:8px; border:1px solid #1e293b;">
      <span style="font-size:11px; color:#fbbf24; font-weight:700;">Snap Part:</span>
      <button class="btn sec sm" onclick="snapActivePartToZone('back')">Back</button>
      <button class="btn sec sm" onclick="snapActivePartToZone('chest')">Chest</button>
      <button class="btn sec sm" onclick="snapActivePartToZone('rhand')">R-Hand</button>
      <button class="btn sec sm" onclick="snapActivePartToZone('lhand')">L-Hand</button>
      <button class="btn sec sm" onclick="snapActivePartToZone('waist')">Waist</button>
      <button class="btn sec sm" onclick="snapActivePartToZone('head')">Head</button>
    </div>
  </div>

  <div class="card" style="border-color:#10b981;">
    <h4 style="margin:0 0 6px 0; color:#34d399;">Smart Armor Fit & Head-Touch Fixers</h4>
    <p class="hint">Agar <b>Nonna ka Head collar se touch</b> ho raha hai to <b>Push Collar Below Neck</b> dabayein! Cut ke baad kinare smooth karne ke liye <b>Smooth Cut Edges</b> aur capsule ke bahar fit karne ke liye <b>Hug Outside Capsules</b> use karein.</p>
    <div class="row">
      <button class="btn" onclick="autoFitFullBody()">1. Auto-Fit Full OBJ</button>
      <button class="btn danger" onclick="trimArmsAndLegs()">2. Cut Extra Arms/Legs</button>
      <button class="btn blue" onclick="autoFitTorso()">Auto-Fit Torso</button>
      <button class="btn purple" onclick="autoFitHelmet()">Auto-Fit Helmet</button>
    </div>
    <div class="row">
      <button class="btn warn" onclick="fixHeadCollarClearance(false)">Fix Head Touch (Push Collar Down)</button>
      <button class="btn danger" onclick="fixHeadCollarClearance(true)">Cut Collar Above Neck</button>
      <span style="font-size:11px; color:#94a3b8;">Gap:</span>
      <input type="number" id="neckGapVal" value="5" min="0" max="25" step="1" style="width:52px; padding:4px;">
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn blue" onclick="hugOutsideCapsules()">Hug Outside Body Capsules</button>
      <button class="btn sec" onclick="smoothCutBorders()">Smooth Cut Borders</button>
      <button class="btn warn" onclick="autoWeldAndClean()">Auto-Weld & Fix Glitches</button>
      <button class="btn sec" onclick="decimateMesh(550)">Optimize (~550)</button>
    </div>
  </div>
</div>

<!-- TAB 2: EASY MOVE, FINE ROTATE & SCALE SLIDERS -->
<div id="tab-transform" class="view">
  <div class="card" id="adjustHubCard" style="border-color:#f59e0b; background:#23201a;">
    <div class="row" style="justify-content:space-between; margin-bottom:5px;">
      <b id="adjPartTitle" style="color:#facc15; font-size:12px;">Active: All Parts</b>
      <button class="btn danger sm" onclick="deleteActivePartConfirm()" style="font-weight:700; padding:4px 9px;">&#128465; Delete Part</button>
    </div>
    <div class="row" style="gap:4px; margin-bottom:5px;">
      <select id="adjQuickBoneSel" style="flex:1; padding:3px 5px; font-size:11px;">
        <option value="NChest">Chest (Peeth/Seena)</option>
        <option value="NHead">Head (Sir/Helmet)</option>
        <option value="NNeck">Neck (Gala)</option>
        <option value="NShoulder_1">Right Shoulder</option>
        <option value="NShoulder_2">Left Shoulder</option>
        <option value="NElbow_1">Right Arm / Elbow</option>
        <option value="NElbow_2">Left Arm / Elbow</option>
        <option value="NHip_1">Waist / Hip</option>
        <option value="NKnee_1">Right Leg / Knee</option>
        <option value="NKnee_2">Left Leg / Knee</option>
      </select>
      <button class="btn blue sm" onclick="snapActivePartToQuickBone()">&#129522; Snap</button>
    </div>
    <div class="row" style="gap:4px; margin-bottom:0;">
      <button class="btn sec sm" onclick="duplicateActivePart()" style="flex:1;">&#128203; Duplicate</button>
      <button class="btn sec sm" onclick="toggleLockActivePart()" style="flex:1;">&#128274; Lock</button>
      <button class="btn sec sm" onclick="toggleHideActivePart()" style="flex:1;">&#128065; Hide</button>
      <button class="btn warn sm" onclick="fitCamera()" style="flex:1;">&#127919; Fit</button>
    </div>
  </div>
  <div class="card" style="border-color:#38bdf8;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#38bdf8;">Easy Fine Transform (Live Sliders + 0.5 / 1° Buttons)</h4>
      <div style="display:flex; gap:5px; align-items:center;">
        <span style="font-size:11px; color:#94a3b8;">Step:</span>
        <select id="fineStep" style="padding:3px 6px; font-size:11px;">
          <option value="0.1">Micro (0.1)</option>
          <option value="0.25">Super Fine (0.25)</option>
          <option value="0.5">Ultra Fine (0.5)</option>
          <option value="1" selected>Fine (1.0)</option>
          <option value="2">Medium (2.0)</option>
          <option value="5">Fast (5.0)</option>
        </select>
        <button class="btn sec sm" onclick="resetXfSliders()">Zero Sliders</button>
      </div>
    </div>
    <p class="hint">Slider pakad kar smoothly aage-peeche / upar-neeche / left-right ghumayein, ya chote <b>- / +</b> buttons se 1-1 degree bariki se set karein!</p>

    <div style="font-size:11px; color:#34d399; font-weight:700; margin-bottom:4px;">POSITION (Move Left/Right, Up/Down, Front/Back)</div>
    <div class="xf-row">
      <span class="xf-lbl">Left/Right X</span>
      <button class="btn sec sm" onclick="stepPos('x', -1)">-</button>
      <input type="range" id="slPosX" min="-50" max="50" step="0.5" value="0" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="stepPos('x', 1)">+</button>
      <span class="xf-val" id="vPosX">0.0</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Up/Down Y</span>
      <button class="btn sec sm" onclick="stepPos('y', -1)">-</button>
      <input type="range" id="slPosY" min="-50" max="50" step="0.5" value="0" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="stepPos('y', 1)">+</button>
      <span class="xf-val" id="vPosY">0.0</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Front/Back Z</span>
      <button class="btn sec sm" onclick="stepPos('z', -1)">-</button>
      <input type="range" id="slPosZ" min="-50" max="50" step="0.5" value="0" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="stepPos('z', 1)">+</button>
      <span class="xf-val" id="vPosZ">0.0</span>
    </div>

    <div style="font-size:11px; color:#fbbf24; font-weight:700; margin:8px 0 4px 0;">ROTATION (Fine 1° Turning — Left/Right, Tilt Front/Back, Roll)</div>
    <div class="xf-row">
      <span class="xf-lbl">Turn L/R (Y)</span>
      <button class="btn sec sm" onclick="stepRot('y', -5)">-5°</button>
      <button class="btn sec sm" onclick="stepRot('y', -1)">-1°</button>
      <input type="range" id="slRotY" min="-180" max="180" step="1" value="0" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="stepRot('y', 1)">+1°</button>
      <button class="btn sec sm" onclick="stepRot('y', 5)">+5°</button>
      <span class="xf-val" id="vRotY">0°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Tilt F/B (X)</span>
      <button class="btn sec sm" onclick="stepRot('x', -5)">-5°</button>
      <button class="btn sec sm" onclick="stepRot('x', -1)">-1°</button>
      <input type="range" id="slRotX" min="-90" max="90" step="1" value="0" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="stepRot('x', 1)">+1°</button>
      <button class="btn sec sm" onclick="stepRot('x', 5)">+5°</button>
      <span class="xf-val" id="vRotX">0°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Roll Side (Z)</span>
      <button class="btn sec sm" onclick="stepRot('z', -5)">-5°</button>
      <button class="btn sec sm" onclick="stepRot('z', -1)">-1°</button>
      <input type="range" id="slRotZ" min="-90" max="90" step="1" value="0" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="stepRot('z', 1)">+1°</button>
      <button class="btn sec sm" onclick="stepRot('z', 5)">+5°</button>
      <span class="xf-val" id="vRotZ">0°</span>
    </div>

    <div style="font-size:11px; color:#c084fc; font-weight:700; margin:8px 0 4px 0;">SCALE (Overall, Width X, Height Y, Depth Z)</div>
    <div class="xf-row">
      <span class="xf-lbl">All Scale</span>
      <button class="btn sec sm" onclick="scaleBy(0.97)">-3%</button>
      <input type="range" id="slScAll" min="50" max="160" step="1" value="100" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="scaleBy(1.03)">+3%</button>
      <span class="xf-val" id="vScAll">100%</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Width X</span>
      <button class="btn sec sm" onclick="scaleAxis('x', 0.97)">-</button>
      <input type="range" id="slScX" min="50" max="160" step="1" value="100" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="scaleAxis('x', 1.03)">+</button>
      <span class="xf-val" id="vScX">100%</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Height Y</span>
      <button class="btn sec sm" onclick="scaleAxis('y', 0.97)">-</button>
      <input type="range" id="slScY" min="50" max="160" step="1" value="100" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="scaleAxis('y', 1.03)">+</button>
      <span class="xf-val" id="vScY">100%</span>
    </div>
    <div class="xf-row" style="margin-bottom:0;">
      <span class="xf-lbl">Depth Z</span>
      <button class="btn sec sm" onclick="scaleAxis('z', 0.97)">-</button>
      <input type="range" id="slScZ" min="50" max="160" step="1" value="100" style="flex:1;" onpointerdown="beginLiveXf()" oninput="applyLiveXf()">
      <button class="btn sec sm" onclick="scaleAxis('z', 1.03)">+</button>
      <span class="xf-val" id="vScZ">100%</span>
    </div>
  </div>
</div>

<!-- TAB 3: DOTS, ATTACH, COMBINE & SCULPT -->
<div id="tab-dots" class="view">
  <div class="card" style="border-color:#38bdf8;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#38bdf8;">1. Precision Per-Point Manual Editor (Barik Dot Sculpting)</h4>
      <div style="display:flex; gap:5px; align-items:center;">
        <span style="font-size:11px; color:#94a3b8;">Dot Step:</span>
        <select id="dotStep" style="padding:3px 6px; font-size:11px;">
          <option value="0.1">0.1 (Micro)</option>
          <option value="0.25">0.25</option>
          <option value="0.5" selected>0.5 (Fine)</option>
          <option value="1">1.0</option>
          <option value="2.5">2.5</option>
          <option value="5">5.0</option>
        </select>
      </div>
    </div>
    <div class="row">
      <button class="btn" onclick="setTool('select')">Pick/Move Dot</button>
      <button class="btn blue sm" onclick="setTool('pickpart')">Pick Part</button>
      <label style="font-size:11.5px; color:#facc15;"><input type="checkbox" id="multiPickChk"> <b>Multi-Pick</b></label>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="softDotDragChk"> Soft Pull</label>
      <button class="btn sec sm" onclick="focusSelectedDot()">Zoom Dot</button>
      <button class="btn sec sm" onclick="clearDotSelection()">Clear</button>
      <button class="btn sec sm" onclick="stepSelectedNode(-1)">&#9664;</button>
      <button class="btn sec sm" onclick="stepSelectedNode(1)">&#9654;</button>
    </div>
    <div class="row">
      <button class="btn sec sm" onclick="selectActivePartDots()">All Part Dots</button>
      <button class="btn sec sm" onclick="growDotSelection()">+ Grow Ring</button>
      <button class="btn sec sm" onclick="selectClothDotsInPart()">Pick Cloth</button>
      <button class="btn purple sm" onclick="splitSelectedEdge()">Split Edge (+Dot)</button>
      <button class="btn warn sm" onclick="smoothSelectedDots()">Smooth Dots</button>
    </div>
    <div class="row">
      <button class="btn sm" onclick="addFreeDot()">+ Free Dot</button>
      <button class="btn blue sm" onclick="connectSelectedDots()">Connect Chain (2+)</button>
      <button class="btn purple sm" onclick="makeTriangleFromDots()">Make Face (3/4)</button>
      <button class="btn warn sm" onclick="connectWithPhysicsRope()">+ Hanging Rope (2)</button>
      <button class="btn sec sm" onclick="disconnectSelectedDots()">Unlink</button>
    </div>
    <div class="row">
      <button class="btn warn sm" onclick="combineSelectedDots()">Weld Dots</button>
      <button class="btn sec sm" onclick="flattenSelectedDots('x')">Flat X</button>
      <button class="btn sec sm" onclick="flattenSelectedDots('y')">Flat Y</button>
      <button class="btn sec sm" onclick="flattenSelectedDots('z')">Flat Z</button>
      <button class="btn danger sm" onclick="deleteSelectedDots()">Delete Dot(s)</button>
    </div>
    <div class="row">
      <span class="lbl">Attach to Bone:</span>
      <select id="attachBoneSel" style="flex:1;">
        <option value="AUTO">Nearest Skeleton Bone (Auto)</option>
        <option value="NChest">NChest (Chhati)</option>
        <option value="NNeck">NNeck (Gardan)</option>
        <option value="NStomach">NStomach (Pet)</option>
        <option value="NHip_1">NHip_1 (Right Hip)</option>
        <option value="NHip_2">NHip_2 (Left Hip)</option>
        <option value="NShoulder_1">NShoulder_1 (Right Shoulder)</option>
        <option value="NShoulder_2">NShoulder_2 (Left Shoulder)</option>
        <option value="WEAPON_1">WEAPON_1 (Right Hand)</option>
        <option value="WEAPON_2">WEAPON_2 (Left Hand)</option>
        <option value="NHead">NHead (Sir / Helmet)</option>
      </select>
      <button class="btn sm" onclick="attachDotsToBone(false)">Lock Rig</button>
      <button class="btn sec sm" onclick="attachDotsToBone(true)">Snap + Lock</button>
    </div>
    <div id="selNodeBox" style="background:#0b1220; border:1px solid #243047; border-radius:9px; padding:9px;">
      <div style="font-size:12px; color:#94a3b8;">Koi dot selected nahi hai — Pick Dot se 3D mein kisi bhi point par tap karein.</div>
    </div>
  </div>

  <div class="card">
    <h4 style="margin:0 0 8px 0; color:#38bdf8;">2. Grab / Cut / Cloth Brush Settings</h4>
    <div class="row">
      <span class="lbl">Brush Radius:</span>
      <input type="range" id="brushRad" min="6" max="60" value="20" style="flex:1;" oninput="document.getElementById('radVal').textContent=this.value">
      <span id="radVal" style="font-size:12px; width:28px;">20</span>
      <label style="font-size:12px; color:#34d399;"><input type="checkbox" id="mirrorX" checked> Mirror X</label>
    </div>
    <div class="row" style="margin-bottom:0;">
      <span class="lbl">Brush Strength:</span>
      <input type="range" id="brushStr" min="15" max="100" value="55" style="flex:1;" oninput="document.getElementById('strVal').textContent=this.value+'%'">
      <span id="strVal" style="font-size:12px; width:36px;">55%</span>
      <select id="axisLock">
        <option value="free" selected>Free Plane</option>
        <option value="x">X Only</option>
        <option value="y">Y Only</option>
        <option value="z">Z Only</option>
      </select>
    </div>
  </div>
</div>

<!-- TAB 4: PER-CAPSULE FINE EDITOR + BODY PARTS + COMBO PREVIEWER -->
<div id="tab-capsules" class="view">
  <div class="card" style="border-color:#f59e0b;">
    <div class="row" style="justify-content:space-between;">
      <h4 style="margin:0; color:#fbbf24;">1. Individual Capsule Part Editor (Chote-Chote Parts Resize)</h4>
      <button class="btn warn sm" onclick="setTool('pickcap')">Tap Capsule in 3D</button>
    </div>
    <p class="hint">Upar <b>Pick Cap</b> dabakar 3D mein kisi bhi chote orange capsule par tap karein (ya niche list se chunein) — phir uska <b>Radius1, Radius2, Start/End Margin</b> ya <b>ON/OFF</b> badlein! <b>Mirror L↔R</b> ON hone par dono haath/pair barabar badlenge.</p>
    <div class="row">
      <select id="capGroupFilter" style="width:125px;" onchange="refreshCapsuleDropdown()">
        <option value="ALL">All 82 Caps</option>
        <option value="chest">Chest / Neck</option>
        <option value="stomach">Stomach / Hip</option>
        <option value="upperarm">Upper Arms</option>
        <option value="forearm">Forearms</option>
        <option value="hand">Hands/Fingers</option>
        <option value="thigh">Thighs</option>
        <option value="calf">Calves/Shins</option>
        <option value="foot">Feet / Toes</option>
        <option value="custom">Custom Armor</option>
      </select>
      <select id="capPickerSel" style="flex:1;" onchange="selectCapsuleByIdx(parseInt(this.value))"></select>
      <button class="btn sec sm" onclick="stepCapsule(-1)">&#9664;</button>
      <button class="btn sec sm" onclick="stepCapsule(1)">&#9654;</button>
    </div>
    <div id="selCapBox" style="background:#0b1220; border:1px solid #334155; border-radius:9px; padding:9px; margin-bottom:8px;">
      <div class="row" style="justify-content:space-between;">
        <b id="capTitle" style="color:#facc15; font-size:12.5px;">Select a Capsule</b>
        <div style="display:flex; gap:8px; align-items:center;">
          <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="capMirrorLR" checked> Mirror L↔R</label>
          <label style="font-size:11.5px; color:#38bdf8;"><input type="checkbox" id="capLinkR" checked> Link R1=R2</label>
          <label style="font-size:11.5px; color:#f87171;"><input type="checkbox" id="capEnabledChk" checked onchange="editSelCap('on', this.checked)"> ON</label>
        </div>
      </div>
      <div class="xf-row">
        <span class="xf-lbl">Radius 1</span>
        <button class="btn sec sm" onclick="bumpSelCap('r1', -0.5)">-</button>
        <input type="range" id="capR1" min="0.5" max="45" step="0.25" value="10" style="flex:1;" oninput="editSelCap('r1', parseFloat(this.value))">
        <button class="btn sec sm" onclick="bumpSelCap('r1', 0.5)">+</button>
        <span class="xf-val" id="vCapR1">10.0</span>
      </div>
      <div class="xf-row">
        <span class="xf-lbl">Radius 2</span>
        <button class="btn sec sm" onclick="bumpSelCap('r2', -0.5)">-</button>
        <input type="range" id="capR2" min="0.5" max="45" step="0.25" value="10" style="flex:1;" oninput="editSelCap('r2', parseFloat(this.value))">
        <button class="btn sec sm" onclick="bumpSelCap('r2', 0.5)">+</button>
        <span class="xf-val" id="vCapR2">10.0</span>
      </div>
      <div class="xf-row">
        <span class="xf-lbl">Start Trim</span>
        <input type="range" id="capM1" min="0" max="0.85" step="0.02" value="0" style="flex:1;" oninput="editSelCap('m1', parseFloat(this.value))">
        <span class="xf-val" id="vCapM1">0.00</span>
      </div>
      <div class="xf-row" style="margin-bottom:0;">
        <span class="xf-lbl">End Trim</span>
        <input type="range" id="capM2" min="0" max="0.85" step="0.02" value="0" style="flex:1;" oninput="editSelCap('m2', parseFloat(this.value))">
        <span class="xf-val" id="vCapM2">0.00</span>
      </div>
    </div>

    <div class="row">
      <label style="font-size:12px;"><input type="checkbox" id="mergeDefBodyChk" checked onchange="renderGL()"> <b>Export Body Capsules</b></label>
      <label style="font-size:12px;"><input type="checkbox" id="mergeDefPantsChk" onchange="renderGL()"> Include Ninja Pants</label>
      <label class="btn blue sm">Load Caps from XML<input type="file" id="capPackPicker" accept=".xml,*/*" hidden onchange="onImportCapsulePack()"></label>
    </div>
    <div class="grid2" style="margin-bottom:8px;">
      <div class="part-chip">
        <label style="font-size:11.5px;"><input type="checkbox" id="bpChest" checked onchange="onBodyPartsChange()"> <b>Chest/Shldr</b> <span id="vChestSc">1.00x</span></label>
        <input type="range" id="bpChestScale" min="0.5" max="1.6" step="0.05" value="1.0" oninput="onBodyPartsChange()">
      </div>
      <div class="part-chip">
        <label style="font-size:11.5px;"><input type="checkbox" id="bpStomach" checked onchange="onBodyPartsChange()"> <b>Stomach/Hip</b> <span id="vStomSc">1.00x</span></label>
        <input type="range" id="bpStomachScale" min="0.5" max="1.6" step="0.05" value="1.0" oninput="onBodyPartsChange()">
      </div>
      <div class="part-chip">
        <label style="font-size:11.5px;"><input type="checkbox" id="bpArm1" checked onchange="onBodyPartsChange()"> R-Arm <input type="checkbox" id="bpArm2" checked onchange="onBodyPartsChange()"> L-Arm <span id="vArmSc">1.00x</span></label>
        <input type="range" id="bpArmScale" min="0.5" max="1.8" step="0.05" value="1.0" oninput="onBodyPartsChange()">
      </div>
      <div class="part-chip">
        <label style="font-size:11.5px;"><input type="checkbox" id="bpLeg1" checked onchange="onBodyPartsChange()"> R-Leg <input type="checkbox" id="bpLeg2" checked onchange="onBodyPartsChange()"> L-Leg <span id="vLegSc">1.00x</span></label>
        <input type="range" id="bpLegScale" min="0.5" max="1.8" step="0.05" value="1.0" oninput="onBodyPartsChange()">
      </div>
    </div>
    <div class="xf-row" style="margin-bottom:7px; border-color:#f59e0b;">
      <span class="xf-lbl" style="color:#fbbf24;">All Caps</span>
      <button class="btn sec sm" onclick="bumpGlobalCapScale(-0.05)">-5%</button>
      <input type="range" id="bpGlobalScale" min="0.40" max="2.20" step="0.05" value="1.00" style="flex:1;" oninput="onBodyPartsChange()">
      <button class="btn sec sm" onclick="bumpGlobalCapScale(0.05)">+5%</button>
      <span class="xf-val" id="vGlobalSc">1.00x</span>
    </div>
    <div class="row">
      <button class="btn sec sm" onclick="scaleCapsuleGroup(0.90)">Group -10%</button>
      <button class="btn sec sm" onclick="scaleCapsuleGroup(1.10)">Group +10%</button>
      <button class="btn danger sm" onclick="toggleCapsuleGroup(false)">Group OFF</button>
      <button class="btn sm" onclick="toggleCapsuleGroup(true)">Group ON</button>
      <button class="btn sec sm" onclick="resetSingleCapsule()">Reset Cap</button>
    </div>
    <div class="row">
      <button class="btn blue sm" onclick="applyBodyPreset('slim')">Slim</button>
      <button class="btn sec sm" onclick="applyBodyPreset('normal')">Normal</button>
      <button class="btn warn sm" onclick="applyBodyPreset('heavy')">Heavy Armor</button>
      <button class="btn purple sm" onclick="applyBodyPreset('titan')">Titan Boss</button>
    </div>
    <div class="row" style="justify-content:space-between; background:#0b1220; padding:6px 8px; border-radius:8px; border:1px solid #1e293b;">
      <span id="capSourceBadge" style="font-size:11px; color:#fbbf24; font-weight:700;">Body: Default SF2 (82 Orange Caps)</span>
      <div style="display:flex; gap:4px; flex-wrap:wrap;">
        <button class="btn blue sm" onclick="restoreLoadedArmorCaps()">Reset Armor Caps</button>
        <button class="btn sec sm" onclick="useDefaultSf2Body()">Use Default Body</button>
      </div>
    </div>
    <div class="row" style="margin-bottom:8px;">
      <button class="btn warn sm" onclick="presetObjChestOnly()">Preset: Remove Default Chest</button>
      <button class="btn sec sm" onclick="resetBodyCapsules()">Reset All Capsules</button>
    </div>

    <div style="background:#0b1220; border:1px solid #a855f7; border-radius:9px; padding:9px;">
      <h4 style="margin:0 0 5px 0; color:#c084fc; font-size:12.5px;">New Capsule Style Looks (Haath, Pair &amp; Body Tapered Looks)</h4>
      <p class="hint" style="margin-bottom:6px;">Ek click mein capsules ka <b>Radius1 ≠ Radius2 tapered armor look</b> lagayein (Samurai, Ninja, Shogun, Oni Demon, Cyber Mecha, Gauntlets+Boots) — bina extra nodes ke SF2 mein 100% smooth dikhega!</p>
      <div class="row">
        <button class="btn purple sm" onclick="applyCapsuleLook('samurai')">Samurai Look</button>
        <button class="btn blue sm" onclick="applyCapsuleLook('ninja')">Shadow Ninja</button>
        <button class="btn warn sm" onclick="applyCapsuleLook('shogun')">Shogun Heavy</button>
        <button class="btn danger sm" onclick="applyCapsuleLook('oni')">Oni Demon</button>
        <button class="btn sm" onclick="applyCapsuleLook('cyber')">Cyber Mecha</button>
        <button class="btn sec sm" onclick="applyCapsuleLook('assassin')">Agile Assassin</button>
        <button class="btn blue sm" onclick="applyCapsuleLook('gauntlets_boots')">Gauntlets+Boots</button>
        <button class="btn sec sm" onclick="applyCapsuleLook('classic')">Classic SF2</button>
      </div>
      <div class="xf-row">
        <span class="xf-lbl" style="width:82px;">Arm Flare</span>
        <input type="range" id="capArmFlare" min="-5" max="10" step="0.5" value="0" style="flex:1;" oninput="applyLimbCapsuleSculpt()">
        <span class="xf-val" id="vCapArmFlare">0.0</span>
      </div>
      <div class="xf-row">
        <span class="xf-lbl" style="width:82px;">Leg Flare</span>
        <input type="range" id="capLegFlare" min="-5" max="12" step="0.5" value="0" style="flex:1;" oninput="applyLimbCapsuleSculpt()">
        <span class="xf-val" id="vCapLegFlare">0.0</span>
      </div>
      <div class="xf-row" style="margin-bottom:0;">
        <span class="xf-lbl" style="width:82px;">Joint Gap</span>
        <input type="range" id="capJointGap" min="0" max="0.22" step="0.02" value="0" style="flex:1;" oninput="applyLimbCapsuleSculpt()">
        <span class="xf-val" id="vCapJointGap">0.00</span>
      </div>
    </div>
  </div>

  <div class="card" style="border-color:#c084fc;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#d8b4fe;">1B. Custom Capsule Builder (Naya Capsule Banayein — Hat Cone, Dome, Bracer, Spike)</h4>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="ccLiveChk" checked> Live Update</label>
    </div>
    <p class="hint">Body ke bahar bilkul <b>naya smooth SF2 Capsule</b> add karein — R1 &amp; R2 alag rakh kar <b>Samurai Hat Cone, Round Dome, Arm Bracer, Shin Boot ya Horn</b> banayein! Mirror ON par dono side ek saath banenge.</p>
    <div class="row">
      <select id="ccZoneSel" style="flex:1;" onchange="onCustomCapPresetZone()">
        <option value="head_top" selected>Head Top / Hat Cone (HELMET)</option>
        <option value="head_front">Head Visor / Mask (HELMET)</option>
        <option value="chest_front">Chest Armor Core (CHEST)</option>
        <option value="chest_back">Back Pack / Spine (CHEST)</option>
        <option value="shoulders">Shoulders / Pauldrons (CHEST)</option>
        <option value="forearms">Forearms / Bracers (FOREARM)</option>
        <option value="shins">Shins / Boots (SHIN)</option>
        <option value="waist">Waist / Belt (HIP)</option>
        <option value="weapon_1">Right Weapon (WEAPON_1)</option>
        <option value="weapon_2">Left Weapon (WEAPON_2)</option>
        <option value="selected_dot">Selected Dot (Exact Point!)</option>
      </select>
      <select id="ccPresetSel" style="width:140px;" onchange="applyCustomCapTemplate()">
        <option value="hat_cone" selected>Style: Hat Cone</option>
        <option value="round_dome">Style: Round Dome</option>
        <option value="bracer">Style: Arm Bracer</option>
        <option value="boot_greave">Style: Shin Boot</option>
        <option value="horn_spike">Style: Tapered Spike</option>
        <option value="cylinder">Style: Solid Cylinder</option>
      </select>
      <label style="font-size:11.5px; color:#fbbf24;"><input type="checkbox" id="ccMirrorChk"> Mirror L↔R</label>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="ccPhysicsChk" onchange="liveUpdateCustomCap()"> Swing Physics</label>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:74px;">Base R1</span>
      <input type="range" id="ccR1" min="1" max="45" step="0.5" value="24" style="flex:1;" oninput="liveUpdateCustomCap()">
      <span class="xf-val" id="vCcR1">24.0</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:74px;">Tip R2</span>
      <input type="range" id="ccR2" min="0.5" max="45" step="0.5" value="2.5" style="flex:1;" oninput="liveUpdateCustomCap()">
      <span class="xf-val" id="vCcR2">2.5</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:74px;">Length</span>
      <input type="range" id="ccLen" min="2" max="95" step="1" value="18" style="flex:1;" oninput="liveUpdateCustomCap()">
      <span class="xf-val" id="vCcLen">18</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:74px;">Tilt X / Z</span>
      <input type="range" id="ccTiltX" min="-90" max="90" step="2" value="0" style="flex:1;" oninput="liveUpdateCustomCap()">
      <span class="xf-val" id="vCcTiltX">0°</span>
      <input type="range" id="ccLeanZ" min="-90" max="90" step="2" value="0" style="flex:1;" oninput="liveUpdateCustomCap()">
      <span class="xf-val" id="vCcLeanZ">0°</span>
    </div>
    <div class="row">
      <span style="font-size:11px; color:#94a3b8;">Offset:</span>
      <span style="font-size:10.5px; color:#f87171;">X</span><input type="number" id="ccOffX" value="0" step="1" style="width:52px; padding:3px 5px;" oninput="liveUpdateCustomCap()">
      <span style="font-size:10.5px; color:#34d399;">Y</span><input type="number" id="ccOffY" value="12" step="1" style="width:52px; padding:3px 5px;" oninput="liveUpdateCustomCap()">
      <span style="font-size:10.5px; color:#38bdf8;">Z</span><input type="number" id="ccOffZ" value="0" step="1" style="width:52px; padding:3px 5px;" oninput="liveUpdateCustomCap()">
      <select id="ccListSel" style="flex:1; min-width:120px;" onchange="onSelectCustomCap(this.value)">
        <option value="">Custom Capsules (0)</option>
      </select>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn purple" onclick="buildCustomCapsule(true)">+ Add New Capsule</button>
      <button class="btn warn sm" onclick="buildCustomCapsule(false)">Update Selected</button>
      <button class="btn danger sm" onclick="deleteSelectedCustomCap()">Delete Cap</button>
    </div>
  </div>

  <div class="card" style="border-color:#38bdf8;">
    <h4 style="margin:0 0 6px 0; color:#38bdf8;">2. Head + Body Combo Previewer (Check Nonna Head Touch!)</h4>
    <div class="row">
      <select id="comboFileList" style="flex:1;" onchange="onLoadComboPath(this.value)">
        <option value="">Select Custom Head XML / 2nd Armor...</option>
      </select>
      <label class="btn blue sm">Pick Combo XML<input type="file" id="comboPicker" accept=".xml,.obj,*/*" hidden onchange="onPickComboFile()"></label>
      <button class="btn danger sm" onclick="clearCombo()">Clear</button>
    </div>
    <div class="row" style="margin-bottom:0;">
      <label style="font-size:11.5px;"><input type="checkbox" id="lyCombo" checked onchange="renderGL()"> Combo</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lyDefHead" checked onchange="syncHeadToggleBtn(); renderGL()"> Def Head</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lySkel" checked onchange="renderGL()"> Skel</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lyLabels" onchange="renderGL()"> Labels</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lyFill" checked onchange="renderGL()"> Fill</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lyWire" checked onchange="renderGL()"> Wire</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lyVerts" checked onchange="renderGL()"> Dots</label>
      <label style="font-size:11.5px;"><input type="checkbox" id="lyGrid" checked onchange="renderGL()"> Grid</label>
    </div>
  </div>
  <div class="card" style="border-color:#38bdf8; background:linear-gradient(180deg, #0d1829 0%, #111827 100%);">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#38bdf8;">★ Default Head &amp; Waving Tail Customizer (Capsule + Tail + Export)</h4>
      <button class="btn sec sm" onclick="resetHeadCustomizer()">Reset Head</button>
    </div>
    <p class="hint">Body Capsules bilkul alag hain. Yahan se <b>Default Head Capsule (EHead/ENeck)</b> aur peeche ki <b>hilne wali Tail (Choti/Bandana)</b> customize karein — aur <b>Export Default Head</b> tick karke apni Topi/Kasa Hat ya Mask ke sath seedha XML mein export karein!</p>
    <div class="row">
      <label style="font-size:12px; color:#facc15;"><input type="checkbox" id="mergeDefHeadChk" onchange="onHeadCustomizerChange()"> <b>Export Default Head (XML)</b></label>
      <label style="font-size:11.5px; color:#38bdf8;"><input type="checkbox" id="hdCapsOn" checked onchange="onHeadCustomizerChange()"> Head Capsules</label>
      <label style="font-size:11.5px; color:#c084fc;"><input type="checkbox" id="hdMeshOn" checked onchange="onHeadCustomizerChange()"> Head Mesh</label>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="hdTailOn" checked onchange="onHeadCustomizerChange()"> Waving Tail</label>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#fbbf24;">Head Rad</span>
      <input type="range" id="hdHeadR" min="6" max="24" step="0.5" value="13" style="flex:1;" oninput="onHeadCustomizerChange()">
      <span class="xf-val" id="vHdHeadR">13.0</span>
      <span style="font-size:11px; color:#94a3b8;">Neck R:</span>
      <input type="range" id="hdNeckR" min="4" max="18" step="0.5" value="9" style="width:72px;" oninput="onHeadCustomizerChange()">
      <span class="xf-val" id="vHdNeckR" style="width:30px;">9.0</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#34d399;">Tail Len</span>
      <input type="range" id="hdTailLen" min="0.4" max="2.5" step="0.05" value="1.0" style="flex:1;" oninput="onHeadCustomizerChange()">
      <span class="xf-val" id="vHdTailLen">1.00x</span>
      <span style="font-size:11px; color:#94a3b8;">Width:</span>
      <input type="range" id="hdTailWid" min="0.5" max="2.0" step="0.05" value="1.0" style="width:72px;" oninput="onHeadCustomizerChange()">
      <span class="xf-val" id="vHdTailWid" style="width:36px;">1.00x</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#c084fc;">Top Trim</span>
      <input type="range" id="hdTopM2" min="0" max="0.85" step="0.02" value="0.50" style="flex:1;" oninput="onHeadCustomizerChange()">
      <span class="xf-val" id="vHdTopM2">0.50</span>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn blue sm" onclick="loadDefaultHeadAsEditable()">+ Load Head &amp; Tail as Editable Dots</button>
      <button class="btn sec sm" onclick="loadDefaultHeadTailOnly()">+ Load Only Waving Tail</button>
    </div>
  </div>
</div>

<!-- TAB 5: BUILD FROM SCRATCH & ROUND SHAPES -->
<div id="tab-build" class="view">
  <div class="card" style="border-color:#f59e0b; background:linear-gradient(180deg, #131b2e 0%, #111827 100%);">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#fbbf24;">★ Samurai Kasa Hat &amp; Rim Jhoomar Builder (Gol / Shanku Topi + Jhoomar!)</h4>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="kasaLiveChk" checked> Live Update</label>
    </div>
    <p class="hint">Gol ya shanku (conical) <b>Samurai Kasa Topi</b> banayein aur uske chaaron konon par <b>hawa mein hilne wale Jhoomar, Mala, Ghanti ya Veil (Cloth=1)</b> ek click mein lagayein! <b>▶ Anim</b> (Jump/Kick/Slash) se live hila kar dekhein.</p>
    <div class="row">
      <select id="kasaStyle" style="flex:1;" onchange="liveUpdateKasaHat()">
        <option value="classic_kasa" selected>Classic Ronin Kasa (Sharp Shanku Cone)</option>
        <option value="curved_shogun">Curved Shogun Kasa (Pagoda Concave Curve)</option>
        <option value="dome_kasa">Round Dome Kasa (Gol Top + Wide Brim)</option>
        <option value="capsule_kasa">Hybrid Capsule-Crown Kasa (Smooth Cap Top + Rim)</option>
        <option value="double_kasa">Double-Tiered Demon Boss Kasa (2-Layer)</option>
      </select>
      <select id="kasaOrnType" style="flex:1;" onchange="liveUpdateKasaHat()">
        <option value="jhoomar" selected>Rim: Silk Jhoomar Tassels (Cloth=1)</option>
        <option value="beads">Rim: Round Pearl Mala (गोल मोती माला)</option>
        <option value="gold_coins">Rim: Golden Coin Tassels (सोने के सिक्के)</option>
        <option value="crystal_drops">Rim: Hanging Crystal Orbs (क्रिस्टल ड्रॉप)</option>
        <option value="bells">Rim: Mini Bells + Ribbons (Cloth=1)</option>
        <option value="veil">Rim: Flowing Ninja Hat Veil (Cloth=1)</option>
        <option value="talismans">Rim: Hanging Warrior Talismans (Cloth=1)</option>
        <option value="none">Rim: Clean Hat (No Ornaments)</option>
      </select>
      <select id="kasaOrnCount" style="width:105px;" onchange="liveUpdateKasaHat()">
        <option value="4">4 Corners</option>
        <option value="6">6 Around</option>
        <option value="8" selected>8 Around</option>
        <option value="12">12 Full</option>
        <option value="sides_2">2 Sides Only</option>
        <option value="back_5">Back 5 Arc</option>
      </select>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#fbbf24;">Hat Width</span>
      <input type="range" id="kasaRad" min="16" max="50" step="1" value="31" style="flex:1;" oninput="liveUpdateKasaHat()">
      <span class="xf-val" id="vKasaRad">31</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#fbbf24;">Cone Height</span>
      <input type="range" id="kasaH" min="6" max="36" step="1" value="18" style="flex:1;" oninput="liveUpdateKasaHat()">
      <span class="xf-val" id="vKasaH">18</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#c084fc;">Rim Curve</span>
      <input type="range" id="kasaCurve" min="-10" max="12" step="1" value="3" style="flex:1;" oninput="liveUpdateKasaHat()">
      <span class="xf-val" id="vKasaCurve">3</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px;">Height Y</span>
      <input type="range" id="kasaOffY" min="-12" max="24" step="1" value="4" style="flex:1;" oninput="liveUpdateKasaHat()">
      <span class="xf-val" id="vKasaOffY">4</span>
      <span style="font-size:11px; color:#94a3b8;">Tilt:</span>
      <input type="range" id="kasaTilt" min="-30" max="30" step="2" value="0" style="width:85px;" oninput="liveUpdateKasaHat()">
      <span class="xf-val" id="vKasaTilt" style="width:32px;">0°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#34d399;">Jhoomar Len</span>
      <input type="range" id="kasaOrnLen" min="8" max="38" step="1" value="18" style="flex:1;" oninput="liveUpdateKasaHat()">
      <span class="xf-val" id="vKasaOrnLen">18</span>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn warn" onclick="buildSamuraiKasaHat(false)">Update Selected Hat</button>
      <button class="btn" onclick="buildSamuraiKasaHat(true)">+ Add New Kasa Hat</button>
      <button class="btn danger sm" onclick="deleteSelectedKasaHat()">Delete Hat</button>
    </div>
  </div>

  <div class="card" style="border-color:#f472b6; background:linear-gradient(180deg, #1d1128 0%, #111827 100%);">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#f472b6;">★ Back Weapons &amp; Quiver (तरकश / Katanas / Scroll / Wings)</h4>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="bwLiveChk" checked> Live Update</label>
    </div>
    <p class="hint">Peeth par lagane ke liye <b>Tarkash (Quiver + Arrows)</b>, <b>Dual Crossed Katanas</b>, <b>Giant Odachi</b>, <b>Twin Naginata</b>, <b>Ninja Scroll</b> ya <b>Demon Wings</b> ek click mein jodein!</p>
    <div class="row">
      <select id="bwPresetSel" style="flex:1;" onchange="liveUpdateBackWeapon()">
        <option value="quiver_arrows" selected>Realistic Quiver + 6 Feathered Arrows (रियलिस्टिक तरकश)</option>
        <option value="bow_quiver">Samurai Yumi Bow + Quiver (धनुष और तरकश)</option>
        <option value="war_fan">Giant Samurai War Fan / Gunbai (युद्ध पंखा)</option>
        <option value="sode_shoulders">Samurai Sode Shoulder Plates (कंधे का आर्मर)</option>
        <option value="oni_horns">Oni Demon Horns (सिर के सींग — HELMET)</option>
        <option value="dual_katanas">Dual Crossed Katanas (दो क्रॉस कटाना)</option>
        <option value="giant_odachi">Giant Odachi / Greatsword (बड़ी तलवार)</option>
        <option value="twin_naginata">Twin Crossed Naginata / Spears (दो भाले)</option>
        <option value="ninja_scroll">Giant Shinobi Scroll + Ribbons (निंजा स्क्रॉल)</option>
        <option value="demon_wings">Demon / Shadow Wings (पंख)</option>
        <option value="kabuto_crest">Samurai Kabuto Crescent Crest (चाँद-ताज — HELMET)</option>
        <option value="halo_crown">Divine Floating Halo Ring (प्रभामंडल — HELMET)</option>
        <option value="kitsune_ears">Kitsune Fox Ears (लोमड़ी के कान — HELMET)</option>
        <option value="dual_axes">Twin Crossed Battle Axes (दो क्रॉस कुल्हाड़ी)</option>
        <option value="kanabo_club">Giant Oni Kanabo Club (राक्षसी गदा)</option>
        <option value="sashimono_flag">Samurai Back War Banner (पीठ का युद्ध ध्वज)</option>
        <option value="dragon_tail">Swinging Dragon / Demon Tail (हिलती ड्रैगन पूँछ — HIP)</option>
      </select>
      <select id="bwSideSel" style="width:92px;" onchange="liveUpdateBackWeapon()">
        <option value="1" selected>Right Tilt</option>
        <option value="-1">Left Tilt</option>
      </select>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:72px; color:#f472b6;">Scale</span>
      <input type="range" id="bwScale" min="0.5" max="2.0" step="0.05" value="1.0" style="flex:1;" oninput="liveUpdateBackWeapon()">
      <span class="xf-val" id="vBwScale">1.00x</span>
      <span style="font-size:11px; color:#94a3b8;">Tilt:</span>
      <input type="range" id="bwAngle" min="-45" max="45" step="2" value="18" style="width:72px;" oninput="liveUpdateBackWeapon()">
      <span class="xf-val" id="vBwAngle" style="width:32px;">18°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:72px; color:#38bdf8;">Height Y</span>
      <input type="range" id="bwOffY" min="-35" max="35" step="1" value="0" style="flex:1;" oninput="liveUpdateBackWeapon()">
      <span class="xf-val" id="vBwOffY">0</span>
      <span style="font-size:11px; color:#94a3b8;">Back Z:</span>
      <input type="range" id="bwOffZ" min="-25" max="15" step="1" value="-4" style="width:72px;" oninput="liveUpdateBackWeapon()">
      <span class="xf-val" id="vBwOffZ" style="width:28px;">-4</span>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn purple" onclick="buildBackWeapon(true)">+ Add Back Weapon</button>
      <button class="btn warn sm" onclick="buildBackWeapon(false)">Update Selected</button>
      <button class="btn danger sm" onclick="deleteSelectedBackWeapon()">Delete</button>
    </div>
  </div>

  <div class="card" style="border-color:#38bdf8; background:linear-gradient(180deg, #0f1b2e 0%, #111827 100%);">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#38bdf8;">★ Hanging Pole, Rope &amp; Matka / Lantern Builder (Real Swing Physics!)</h4>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="hpLiveChk" checked> Live Update</label>
    </div>
    <p class="hint">Peeth, kandhe ya kamar se <b>lakdi/danda + latakti rassi + jhoolta Matka, Lantern ya Bag</b> ek click mein banayein! <b>▶ Anim</b> (Jump/Kick/Slash) dabakar asli pendulum swing dekhein.</p>
    <div class="row">
      <select id="hpPresetSel" style="flex:1;" onchange="liveUpdateHangingProp()">
        <option value="back_pole_matka" selected>Back Pole + Rope + Hanging Matka (Sake Gourd)</option>
        <option value="shoulder_lantern">Shoulder Pole + Rope + Hanging Lantern</option>
        <option value="waist_pouch">Waist Belt + Rope + Swinging Bag / Pouch</option>
        <option value="back_talisman">Back Stick + Rope + Hanging Talisman / Bell</option>
      </select>
      <select id="hpSideSel" style="width:95px;" onchange="liveUpdateHangingProp()">
        <option value="1" selected>Right Side</option>
        <option value="-1">Left Side</option>
        <option value="0">Center Back</option>
      </select>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#fbbf24;">Pole Len</span>
      <input type="range" id="hpPoleLen" min="0" max="65" step="1" value="34" style="flex:1;" oninput="liveUpdateHangingProp()">
      <span class="xf-val" id="vHpPoleLen">34</span>
      <span style="font-size:11px; color:#94a3b8;">Angle:</span>
      <input type="range" id="hpPoleAng" min="-45" max="60" step="2" value="22" style="width:72px;" oninput="liveUpdateHangingProp()">
      <span class="xf-val" id="vHpPoleAng" style="width:32px;">22°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#34d399;">Rope Len</span>
      <input type="range" id="hpRopeLen" min="8" max="55" step="1" value="22" style="flex:1;" oninput="liveUpdateHangingProp()">
      <span class="xf-val" id="vHpRopeLen">22</span>
      <span style="font-size:11px; color:#94a3b8;">Links:</span>
      <input type="range" id="hpRopeSegs" min="2" max="5" step="1" value="3" style="width:62px;" oninput="liveUpdateHangingProp()">
      <span class="xf-val" id="vHpRopeSegs" style="width:20px;">3</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#c084fc;">Prop Size</span>
      <input type="range" id="hpPropSize" min="5" max="24" step="0.5" value="12" style="flex:1;" oninput="liveUpdateHangingProp()">
      <span class="xf-val" id="vHpPropSize">12.0</span>
      <span style="font-size:11px; color:#94a3b8;">Height Y:</span>
      <input type="range" id="hpOffY" min="-35" max="35" step="1" value="6" style="width:72px;" oninput="liveUpdateHangingProp()">
      <span class="xf-val" id="vHpOffY" style="width:26px;">6</span>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn blue" onclick="buildHangingProp(true)">+ Add Hanging Prop</button>
      <button class="btn warn sm" onclick="buildHangingProp(false)">Update Selected</button>
      <button class="btn danger sm" onclick="deleteSelectedHangingProp()">Delete Prop</button>
    </div>
  </div>

  <div class="card" style="border-color:#f472b6; background:linear-gradient(180deg, #1f1229 0%, #111827 100%);">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#f472b6;">★ Capsule Cloth, Round Ornament &amp; Weapon Chain Builder (v25 Pro!)</h4>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="ccClothLiveChk" checked> Live Update</label>
    </div>
    <p class="hint">Lalten/Dhanush ki tarah <b>gol smooth Capsule Cloth (Cloth=1)</b> banayein — Weapon Charms, Bead Mala, Round Hanging Ribbons, Halo Ornaments aur Flowing Tubes! Zero jagged edges, 100% smooth physics.</p>
    <div class="row">
      <select id="ccClothPresetSel" style="flex:1;" onchange="liveUpdateCapsuleCloth()">
        <option value="bead_mala" selected>Round Bead Mala / Tassel Chain (गोल मोती माला)</option>
        <option value="weapon_charm">Weapon Pommel Charm / Hanging Ornament</option>
        <option value="cloth_tubes">Twin Round Flowing Cloth Tubes (गोल लटकते रिबन)</option>
        <option value="halo_ring">Curved Back Halo / Crescent Ring + Charms</option>
      </select>
      <select id="ccClothMountSel" style="width:118px;" onchange="liveUpdateCapsuleCloth()">
        <option value="chest_back" selected>Back (CHEST)</option>
        <option value="shoulders">Shoulders (L+R)</option>
        <option value="waist">Waist (HIP L+R)</option>
        <option value="wrists">Wrists (L+R)</option>
        <option value="weapon">R-Hand Weapon</option>
        <option value="head">Head / Helmet</option>
      </select>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:76px; color:#f472b6;">Length</span>
      <input type="range" id="ccClothLen" min="14" max="90" step="2" value="44" style="flex:1;" oninput="liveUpdateCapsuleCloth()">
      <span class="xf-val" id="vCcClothLen">44</span>
      <span style="font-size:11px; color:#94a3b8;">Segs:</span>
      <input type="range" id="ccClothSegs" min="3" max="10" step="1" value="6" style="width:62px;" oninput="liveUpdateCapsuleCloth()">
      <span class="xf-val" id="vCcClothSegs" style="width:20px;">6</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:76px; color:#38bdf8;">Radius</span>
      <input type="range" id="ccClothRad" min="1.5" max="11.0" step="0.5" value="4.0" style="flex:1;" oninput="liveUpdateCapsuleCloth()">
      <span class="xf-val" id="vCcClothRad">4.0</span>
      <span style="font-size:11px; color:#94a3b8;">Height Y:</span>
      <input type="range" id="ccClothOffY" min="-35" max="35" step="1" value="0" style="width:66px;" oninput="liveUpdateCapsuleCloth()">
      <span class="xf-val" id="vCcClothOffY" style="width:26px;">0</span>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn purple" onclick="buildCapsuleCloth(true)">+ Add Capsule Cloth</button>
      <button class="btn warn sm" onclick="buildCapsuleCloth(false)">Update Selected</button>
      <button class="btn danger sm" onclick="deleteSelectedCapsuleCloth()">Delete</button>
    </div>
  </div>

  <div class="card" style="border-color:#10b981;">
    <h4 style="margin:0 0 6px 0; color:#34d399;">★ Signature Cloth &amp; Boss Identity Pack (Unique Armor Pieces!)</h4>
    <p class="hint">Ek click mein signature cloth pieces add karein jo fight ke dauran natural flow karein — <b>Long Scarf, Torn Battle Cape, 4-Panel Samurai Tassets (zero leg clipping!) aur Floating Orbs</b>.</p>
    <div class="row" style="margin-bottom:0;">
      <button class="btn sm" onclick="spawnSignaturePiece('neck_scarf')">+ Long Flowing Scarf</button>
      <button class="btn blue sm" onclick="spawnSignaturePiece('torn_cape')">+ Battle-Torn Cape</button>
      <button class="btn purple sm" onclick="spawnSignaturePiece('tassets_4')">+ 4-Panel Waist Tassets</button>
      <button class="btn warn sm" onclick="spawnSignaturePiece('shoulder_mantles')">+ Twin Shoulder Mantles</button>
      <button class="btn sec sm" onclick="spawnSignaturePiece('floating_orbs')">+ 6x Floating Boss Orbs</button>
    </div>
    <div style="font-size:10.5px; color:#38bdf8; font-weight:700; margin:6px 0 4px 0;">NEXT-LEVEL BACK CAPES (v25 Pro Multi-Layer &amp; Split-Tail Physics)</div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn blue sm" onclick="spawnSignaturePiece('royal_layered_cape')">+ Royal 2-Tier Layered Cape</button>
      <button class="btn purple sm" onclick="spawnSignaturePiece('split_tail_cape')">+ Twin Split-Tail Battle Cape</button>
      <button class="btn sm" onclick="spawnSignaturePiece('hooded_cloak_drape')">+ Wide Draped Cloak</button>
    </div>
  </div>

  <div class="card" style="border-color:#a855f7;">
    <h4 style="margin:0 0 6px 0; color:#c084fc;">1. Round Shapes Builder (Gol / Curved Armor Parts)</h4>
    <div class="row">
      <span class="lbl">Zone:</span>
      <select id="spawnZone" style="flex:1;">
        <option value="chest_front">Chest Front</option>
        <option value="chest_back" selected>Back (Peeth)</option>
        <option value="shoulders">Both Shoulders (2x)</option>
        <option value="waist">Waist / Hip</option>
        <option value="head">Head / Helmet</option>
      </select>
      <span style="font-size:11.5px; color:#94a3b8;">Radius:</span>
      <input type="number" id="shapeRad" value="14" min="3" max="45" step="1" style="width:58px;">
    </div>
    <div class="row">
      <button class="btn purple" onclick="spawnRoundShape('sphere')">+ Sphere / Dome</button>
      <button class="btn blue" onclick="spawnRoundShape('cylinder')">+ Cylinder / Guard</button>
      <button class="btn warn" onclick="spawnRoundShape('torus')">+ Ring / Collar</button>
      <button class="btn" onclick="spawnRoundShape('disc')">+ Shield / Disc</button>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn sec" onclick="smoothRoundify(2)">Roundify / Smooth Active Part</button>
      <button class="btn sec" onclick="mirrorCloneActivePart()">Mirror Clone (Left ↔ Right)</button>
    </div>
  </div>

  <div class="card" style="border-color:#38bdf8;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#38bdf8;">2. Edit Loaded / Active Flag (Move, Rotate &amp; Round Shape!)</h4>
      <div style="display:flex; gap:5px; align-items:center;">
        <span style="font-size:11px; color:#94a3b8;">Step:</span>
        <select id="flagEditStep" style="padding:3px 6px; font-size:11px;">
          <option value="0.25">0.25</option>
          <option value="0.5">0.5</option>
          <option value="1">1</option>
          <option value="2.5" selected>2.5</option>
          <option value="5">5</option>
          <option value="10">10</option>
        </select>
      </div>
    </div>
    <p class="hint">Imported armor ka <b>existing flag</b> (ya koi bhi naya flag) seedha yahan se <b>Left/Right/Aage/Peeche/Upar/Neeche</b> khiskayein, ghumayein, ya <b>Round Corners / Curve Arc / Smooth Wave</b> dekar gol shape banayein!</p>
    <div class="row">
      <button class="btn sec sm" onclick="nudgeActivePart(-1,0,0)">◀ Left</button>
      <button class="btn sec sm" onclick="nudgeActivePart(1,0,0)">Right ▶</button>
      <button class="btn sec sm" onclick="nudgeActivePart(0,1,0)">▲ Up</button>
      <button class="btn sec sm" onclick="nudgeActivePart(0,-1,0)">▼ Down</button>
      <button class="btn blue sm" onclick="nudgeActivePart(0,0,1)">Aage (+Z)</button>
      <button class="btn blue sm" onclick="nudgeActivePart(0,0,-1)">Peeche (-Z)</button>
    </div>
    <div class="row">
      <button class="btn sec sm" onclick="rotateActivePart('y', -10)">↺ Turn -10°</button>
      <button class="btn sec sm" onclick="rotateActivePart('y', 10)">↻ Turn +10°</button>
      <button class="btn sec sm" onclick="rotateActivePart('x', -8)">Tilt Fwd</button>
      <button class="btn sec sm" onclick="rotateActivePart('x', 8)">Tilt Back</button>
      <button class="btn sec sm" onclick="rotateActivePart('z', -8)">Lean L</button>
      <button class="btn sec sm" onclick="rotateActivePart('z', 8)">Lean R</button>
    </div>
    <div class="row">
      <button class="btn sec sm" onclick="scaleBy(0.92)">Chota -8%</button>
      <button class="btn sec sm" onclick="scaleBy(1.08)">Bada +8%</button>
      <button class="btn sec sm" onclick="scaleAxis('z', 1.12)">Chaudai +</button>
      <button class="btn sec sm" onclick="scaleAxis('z', 0.88)">Chaudai -</button>
      <button class="btn sec sm" onclick="scaleAxis('y', 1.12)">Lambai +</button>
      <button class="btn sec sm" onclick="scaleAxis('y', 0.88)">Lambai -</button>
    </div>
    <div class="row">
      <select id="flagBendAxis" style="width:122px; padding:4px 6px; font-size:11px;">
        <option value="auto" selected>Bend: Auto</option>
        <option value="z">Bend: Back-Front</option>
        <option value="x">Bend: Left-Right</option>
        <option value="y">Bend: Top-Bottom</option>
      </select>
      <button class="btn purple sm" onclick="roundActiveFlagCorners()">Round Shape (Gol)</button>
      <button class="btn warn sm" onclick="bendActiveFlag(18)">Curve +</button>
      <button class="btn warn sm" onclick="bendActiveFlag(-18)">Curve -</button>
      <button class="btn blue sm" onclick="waveActiveFlag()">+ Wind Wave</button>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn sm" onclick="subdivideAndRoundActive()">Subdivide + Round</button>
      <button class="btn sec sm" onclick="autoFlagClothActive()">Auto Flag Cloth</button>
      <button class="btn sec sm" onclick="mirrorCloneActivePart()">Double (2x Mirror)</button>
      <button class="btn sec sm" onclick="lockActivePartToChest()">Lock to CHEST</button>
    </div>
  </div>

  <div class="card" style="border-color:#f59e0b;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#fbbf24;">3. Custom Back Flag Builder (Naya Peeth ka Flag Banayein)</h4>
      <label style="font-size:11.5px; color:#34d399;"><input type="checkbox" id="flagLiveChk" checked> Live Update</label>
    </div>
    <p class="hint">Peeth par <b>Rounded Banner, Oval Shield Flag, Samurai Sashimono, Waving Flag, Swallowtail, Pennant ya Twin Crossed Flags</b> banayein — Roundness, Curve Arc, Left/Right/Aage/Peeche sab live adjust karein!</p>
    <div class="row">
      <select id="flagStyle" style="flex:1;" onchange="liveUpdateBackFlag()">
        <option value="rounded" selected>Rounded / Curved Banner (Gol Flag)</option>
        <option value="oval_shield">Round Oval / Shield Back Flag</option>
        <option value="sashimono">Samurai Sashimono (Tall Vertical)</option>
        <option value="wave_rect">Waving Battle Flag (Horizontal)</option>
        <option value="swallowtail">Swallowtail Banner (V-Cut Warrior)</option>
        <option value="pennant">Triangular War Pennant</option>
        <option value="tattered">Tattered / Battle-Torn Demon Flag</option>
        <option value="crescent">Crescent / Half-Moon War Banner</option>
        <option value="double_ribbon">Royal Double Ribbon / Streamers</option>
        <option value="twin_flags">Twin Crossed Back Flags (2x)</option>
        <option value="triple_fan">Triple Shogun War Banners (3x Fan)</option>
      </select>
      <select id="flagPinMode" style="width:122px;" onchange="liveUpdateBackFlag()">
        <option value="auto" selected>Pin: Auto Best</option>
        <option value="pole">Pin: Pole Side</option>
        <option value="top">Pin: Top Bar</option>
        <option value="rigid">Pin: Solid Rigid</option>
      </select>
      <select id="flagGrid" style="width:88px;" onchange="liveUpdateBackFlag()">
        <option value="5x4">Grid 5x4</option>
        <option value="7x5" selected>Grid 7x5</option>
        <option value="9x6">Grid 9x6</option>
      </select>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="color:#c084fc;">Roundness</span>
      <input type="range" id="flRound" min="0" max="100" step="5" value="55" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlRound">55%</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="color:#c084fc;">Curve Arc</span>
      <input type="range" id="flCurve" min="-60" max="60" step="2" value="18" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlCurve">18°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="color:#c084fc;">Wave Depth</span>
      <input type="range" id="flWave" min="0" max="10" step="0.5" value="2.5" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlWave">2.5</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Flag Width</span>
      <input type="range" id="flW" min="14" max="80" step="1" value="34" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlW">34</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Flag Height</span>
      <input type="range" id="flH" min="18" max="120" step="1" value="58" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlH">58</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Pole Height</span>
      <input type="range" id="flPoleH" min="35" max="160" step="1" value="88" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlPoleH">88</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Pole Thick</span>
      <input type="range" id="flPoleR" min="0" max="4.5" step="0.2" value="1.8" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlPoleR">1.8</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Left/Right X</span>
      <input type="range" id="flSideX" min="-55" max="55" step="1" value="0" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlSideX">0</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Up/Down Y</span>
      <input type="range" id="flOffY" min="-55" max="65" step="1" value="-4" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlOffY">-4</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Aage/Peeche Z</span>
      <input type="range" id="flBackZ" min="-55" max="35" step="1" value="-17" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlBackZ">-17</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Turn L/R Y</span>
      <input type="range" id="flYaw" min="-180" max="180" step="2" value="0" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlYaw">0°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Back Tilt X</span>
      <input type="range" id="flTilt" min="-45" max="60" step="1" value="10" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlTilt">10°</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl">Side Lean Z</span>
      <input type="range" id="flLean" min="-60" max="60" step="1" value="0" style="flex:1;" oninput="liveUpdateBackFlag()">
      <span class="xf-val" id="vFlLean">0°</span>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn warn" onclick="buildCustomBackFlag(false)">Update Selected Flag</button>
      <button class="btn" onclick="buildCustomBackFlag(true)">+ Add New Flag</button>
      <button class="btn purple sm" onclick="snapActivePartToBack()">Snap OBJ to Back</button>
      <button class="btn danger sm" onclick="deleteCustomBackFlag()">Delete Selected Flag</button>
    </div>
  </div>

  <div class="card" style="border-color:#06b6d4;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#22d3ee;">4. Limb Loose-Cloth &amp; Armor Studio (Haath, Kohni, Jangh &amp; Pair)</h4>
      <select id="limbSideSel" style="padding:3px 6px; font-size:11px;">
        <option value="both" selected>Both Sides (L + R)</option>
        <option value="right">Right Side (_1)</option>
        <option value="left">Left Side (_2)</option>
      </select>
    </div>
    <p class="hint">Janghon (Thighs), Pairon (Shins) aur Kohniyon/Baju (Elbows/Arms) ke liye <b>dheele hilne wale cloth designs (Cloth=1)</b> aur <b>new sculpted limb armor</b> — har piece exact limb bone se rigged rahega aur <b>▶ Anim</b> mein hilega!</p>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#22d3ee;">Baggy/Loose</span>
      <input type="range" id="limbLoose" min="0.8" max="2.2" step="0.1" value="1.2" style="flex:1;" oninput="document.getElementById('vLimbLoose').textContent=parseFloat(this.value).toFixed(1)+'x'">
      <span class="xf-val" id="vLimbLoose">1.2x</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:78px; color:#22d3ee;">Cloth Flow</span>
      <input type="range" id="limbFlow" min="0.6" max="1.8" step="0.1" value="1.0" style="flex:1;" oninput="document.getElementById('vLimbFlow').textContent=parseFloat(this.value).toFixed(1)+'x'">
      <span class="xf-val" id="vLimbFlow">1.0x</span>
    </div>
    <div style="font-size:10.5px; color:#34d399; font-weight:700; margin:4px 0;">LOOSE CLOTH PHYSICS (Hilne Wale Dheele Kapde — Cloth=1)</div>
    <div class="row">
      <button class="btn sm" onclick="spawnLimbDesign('hakama')">+ Baggy Hakama Pants (Thigh+Leg)</button>
      <button class="btn sm" onclick="spawnLimbDesign('thigh_drape')">+ Loose Thigh Cloth</button>
      <button class="btn sm" onclick="spawnLimbDesign('shin_wraps')">+ Flowing Leg/Shin Wraps</button>
    </div>
    <div class="row">
      <button class="btn blue sm" onclick="spawnLimbDesign('kimono_sleeves')">+ Loose Kimono Sleeves (Elbow+Arm)</button>
      <button class="btn blue sm" onclick="spawnLimbDesign('elbow_ribbons')">+ Elbow Cloth Ribbons</button>
      <button class="btn purple sm" onclick="spawnLimbDesign('wrist_streamers')">+ Wrist Flowing Bands</button>
    </div>
    <div style="font-size:10.5px; color:#f472b6; font-weight:700; margin:4px 0;">NEXT-LEVEL PANT &amp; HAND CLOTH (v25 Pro Anti-Clip &amp; Capsule Flow)</div>
    <div class="row">
      <button class="btn sm" onclick="spawnLimbDesign('pro_hakama_tails')">+ Pro Wide Hakama + Belt Tails</button>
      <button class="btn blue sm" onclick="spawnLimbDesign('arm_capelets')">+ Flowing Arm Capelets</button>
      <button class="btn purple sm" onclick="spawnLimbDesign('capsule_wrist_ribbons')">+ Capsule Wrist/Ankle Ribbons</button>
    </div>
    <div style="font-size:10.5px; color:#fbbf24; font-weight:700; margin:4px 0;">NEW ARM &amp; LEG ARMOR LOOKS (Sculpted Gauntlets &amp; Greaves)</div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn warn sm" onclick="spawnLimbDesign('arm_gauntlets')">+ Flared Arm Gauntlets</button>
      <button class="btn warn sm" onclick="spawnLimbDesign('elbow_guards')">+ Spiked Elbow Guards</button>
      <button class="btn warn sm" onclick="spawnLimbDesign('leg_greaves')">+ Armored Shin Greaves</button>
      <button class="btn sec sm" onclick="spawnLimbDesign('knee_plates')">+ Knee Armor Plates</button>
    </div>
  </div>

  <div class="card" style="border-color:#ec4899;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#f472b6;">5. Dangling Ornaments Studio (Head, Kapdon &amp; Haath-Pair ke Hilne Wale Charms)</h4>
      <select id="ornSideSel" style="padding:3px 6px; font-size:11px;">
        <option value="auto" selected>Side: Auto</option>
        <option value="both">Both (L+R)</option>
        <option value="right">Right Only</option>
        <option value="left">Left Only</option>
        <option value="center">Center</option>
      </select>
    </div>
    <p class="hint">Head (Sir/Kaan/Peeche), Kapdon, Waist Belt, Kohni, Kalai, Ghutne ya <b>Selected Dot</b> par chote-mote <b>latakne aur hilne wale ornaments (Cloth=1)</b> lagayein — top hook pinned rahega aur neeche ka charm hawa mein hilega!</p>
    <div class="row">
      <span class="lbl" style="width:76px; color:#f472b6;">Attach On:</span>
      <select id="ornMountSel" style="flex:1;">
        <option value="head_sides" selected>Head Sides / Ears (Helmet Charms L+R)</option>
        <option value="head_back">Head Back / Crown (Helmet Ribbon/Tassel)</option>
        <option value="head_front">Head Forehead / Helmet Brow</option>
        <option value="chest_front">Chest / Necklace Pendant</option>
        <option value="waist_sides">Waist / Belt Side Charms (L+R)</option>
        <option value="shoulders">Shoulders / Pauldron Charms (L+R)</option>
        <option value="elbows">Elbows / Kohni Charms (L+R)</option>
        <option value="wrists">Wrists / Haath Charms (L+R)</option>
        <option value="thighs">Thighs / Jangh Charms (L+R)</option>
        <option value="knees">Knees / Ghutne Charms (L+R)</option>
        <option value="ankles">Ankles / Pair Charms (L+R)</option>
        <option value="selected_dot">Selected Dot (Kisi bhi Kapde/Flag ke Point par!)</option>
      </select>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:74px;">Charm Size</span>
      <input type="range" id="ornSize" min="0.5" max="2.4" step="0.1" value="1.0" style="flex:1;" oninput="document.getElementById('vOrnSize').textContent=parseFloat(this.value).toFixed(1)+'x'">
      <span class="xf-val" id="vOrnSize">1.0x</span>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:74px;">Hang Length</span>
      <input type="range" id="ornLen" min="8" max="46" step="1" value="18" style="flex:1;" oninput="document.getElementById('vOrnLen').textContent=this.value">
      <span class="xf-val" id="vOrnLen">18</span>
    </div>
    <div class="row">
      <span style="font-size:11px; color:#94a3b8;">Offset:</span>
      <span style="font-size:10.5px; color:#f87171;">X</span><input type="number" id="ornOffX" value="0" step="1" style="width:50px; padding:3px 5px;">
      <span style="font-size:10.5px; color:#34d399;">Y</span><input type="number" id="ornOffY" value="0" step="1" style="width:50px; padding:3px 5px;">
      <span style="font-size:10.5px; color:#38bdf8;">Z</span><input type="number" id="ornOffZ" value="0" step="1" style="width:50px; padding:3px 5px;">
    </div>
    <div class="row">
      <button class="btn purple sm" onclick="spawnOrnament('tassel')">+ Silk Tassel (Jhalar)</button>
      <button class="btn warn sm" onclick="spawnOrnament('beads')">+ Bead Chain (Mala)</button>
      <button class="btn blue sm" onclick="spawnOrnament('talisman')">+ Talisman / Tag</button>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn sm" onclick="spawnOrnament('bell')">+ Mini Bell + Ribbon</button>
      <button class="btn danger sm" onclick="spawnOrnament('feather')">+ Feather / Kunai</button>
      <button class="btn sec sm" onclick="spawnOrnament('ribbons')">+ Twin Flowing Tails</button>
    </div>
  </div>

  <div class="card" style="border-color:#10b981;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#34d399;">6. New Weapons &amp; Boss Armor Props (Select &amp; Adjust Independently!)</h4>
      <select id="weaponMountSel" style="padding:3px 6px; font-size:11px;">
        <option value="back" selected>Mount: Back (CHEST)</option>
        <option value="rhand">Mount: R-Hand (WEAPON_1)</option>
        <option value="lhand">Mount: L-Hand (WEAPON_2)</option>
      </select>
    </div>
    <div class="row">
      <button class="btn blue sm" onclick="spawnAccessory('katana')">+ Katana</button>
      <button class="btn blue sm" onclick="spawnAccessory('dual_katanas')">+ Dual X-Katanas</button>
      <button class="btn blue sm" onclick="spawnAccessory('odachi')">+ Great Odachi</button>
      <button class="btn blue sm" onclick="spawnAccessory('naginata')">+ War Naginata</button>
      <button class="btn purple sm" onclick="spawnAccessory('scythe')">+ Demon Scythe</button>
      <button class="btn sec sm" onclick="spawnAccessory('daggers')">+ Twin Daggers</button>
    </div>
    <div class="row">
      <button class="btn warn sm" onclick="spawnAccessory('halo')">+ Boss Halo Ring</button>
      <button class="btn purple sm" onclick="spawnAccessory('wings')">+ Demon/Angel Wings</button>
      <button class="btn sm" onclick="spawnAccessory('cape')">+ Flowing Cape</button>
      <button class="btn sm" onclick="spawnAccessory('flag')">+ Quick Flag</button>
    </div>
    <div class="row" style="margin-bottom:0;">
      <button class="btn sec sm" onclick="spawnAccessory('chestplate')">+ Curved Chestplate</button>
      <button class="btn sec sm" onclick="spawnAccessory('pauldrons')">+ Round Pauldrons</button>
      <button class="btn sec sm" onclick="spawnAccessory('skirt')">+ Flowing Skirt</button>
      <button class="btn sec sm" onclick="spawnAccessory('horns')">+ Back Spikes</button>
    </div>
  </div>
</div>

<!-- TAB 6: CLOTH PHYSICS & XML -->
<div id="tab-xml" class="view">
  <div class="card" style="border-color:#f59e0b;">
    <div class="row" style="justify-content:space-between; margin-bottom:6px;">
      <h4 style="margin:0; color:#fbbf24;">0. SF2 Pre-Export Crash &amp; Safety Checker</h4>
      <div style="display:flex; gap:5px;">
        <button class="btn warn sm" onclick="runSafetyCheck()">Run Safety Check</button>
        <button class="btn sm" onclick="autoFixSafetyIssues()">Auto-Fix Issues</button>
      </div>
    </div>
    <div id="safetyReport" style="font-size:11.5px; color:#94a3b8; background:#0b1220; padding:8px 10px; border-radius:8px; border:1px solid #1e293b;">
      Export se pehle <b>Run Safety Check</b> dabakar floating cloth, broken edges/capsules aur FPS triangle budget verify karein.
    </div>
  </div>

  <div class="card">
    <h4 style="margin:0 0 8px 0; color:#34d399;">1. SF2 Official Cloth Physics (3x Anti-Stretch Edges)</h4>
    <div class="row">
      <span class="lbl">Edge Stiffness:</span>
      <select id="clRepeats" style="flex:1;">
        <option value="3" selected>3x Edges (SF2 Official — Anti-Stretch & Glitch-Free!)</option>
        <option value="2">2x Edges (Medium Flow)</option>
        <option value="1">1x Edge (Loose)</option>
      </select>
    </div>
    <div class="row">
      <span class="lbl">Default Mass:</span>
      <input type="number" id="clMass" value="0.08" step="0.02" min="0.02" max="0.5" style="width:74px;">
      <span class="lbl" style="width:95px;">Attenuation:</span>
      <input type="number" id="clAtten" value="0.35" step="0.05" min="0.1" max="0.95" style="width:74px;">
    </div>
    <div class="row" style="margin-bottom:0;">
      <label style="font-size:12px;"><input type="checkbox" id="clRootPin" checked> Auto Root-Pin</label>
      <label style="font-size:12px;"><input type="checkbox" id="clAutoEdges" checked> Auto Edges</label>
      <button class="btn sm" onclick="optimizeClothAntiScatter()">★ Optimize Cloth (Anti-Scatter)</button>
      <button class="btn danger sm" onclick="clearAllCloth()">Clear All Cloth</button>
    </div>
    <div class="row" style="margin-top:6px; margin-bottom:0;">
      <span style="font-size:11px; color:#94a3b8;">SF2 Physics Presets:</span>
      <button class="btn sec sm" onclick="applyClothPreset('silk')">Silk / Ribbon</button>
      <button class="btn sec sm" onclick="applyClothPreset('cape')">Battle Cape</button>
      <button class="btn sec sm" onclick="applyClothPreset('heavy')">Heavy Tassel</button>
      <button class="btn sec sm" onclick="applyClothPreset('rope_matka')">Rope &amp; Matka</button>
    </div>
  </div>

  <div class="card">
    <div class="row">
      <span class="lbl">Node Prefix:</span>
      <input type="text" id="nodePrefix" value="kl" style="width:85px;">
      <button class="btn sec sm" onclick="applyPrefix()">Apply</button>
      <label style="font-size:12px; color:#94a3b8;"><input type="checkbox" id="compactXml"> Compact</label>
      <label style="font-size:12px; color:#94a3b8;"><input type="checkbox" id="expCapsChk" checked> Custom Caps</label>
    </div>
    <div class="row">
      <button class="btn" onclick="sendModelToBundleQueue()">+ Send to Bundle Queue</button>
      <button class="btn blue" onclick="previewXml()">Generate XML Preview</button>
      <button class="btn purple" onclick="exportXml(true)">Save XML to SF2 Folder</button>
    </div>
    <pre id="xmlPreview">Click "Generate XML Preview" or "Save XML" to inspect output.</pre>
  </div>

  <div class="card" style="border-color:#38bdf8;">
    <h4 style="margin:0 0 6px 0; color:#38bdf8;">2. Weapon &amp; Ranged Attack-Edges (presets.json)</h4>
    <p class="hint" id="presetsStatus">Checking presets.json in SF2 folder...</p>
    <div class="row">
      <select id="presetCatSel" style="width:110px;" onchange="onPresetCatChange()">
        <option value="Weapon">Weapon</option>
        <option value="Ranged">Ranged</option>
      </select>
      <select id="presetSubSel" style="flex:1;" onchange="onPresetSubChange()">
        <option value="">Select subtype...</option>
      </select>
      <button class="btn blue sm" onclick="applyPresetEdges()">+ Inject Attack Edges</button>
    </div>
    <div id="presetEdgePreview" style="font-size:11px; color:#94a3b8; background:#0b1220; padding:7px 9px; border-radius:7px; border:1px solid #1e293b;">Kisi bhi SF2 Weapon/Ranged subtype ko chunein — uske official attack edge names dikhenge.</div>
  </div>
</div>

<script>
let MODEL = { nodes: [], edges: [], tris: [], capsules: [] };
let COMBO_MODEL = null;
let BODY_CAPS = []; // Editable per-capsule array (either Default SF2 Body OR Loaded Armor Body!)
let CAPS_FROM_MODEL = false; // true => Orange Default Body HIDES & Loaded Armor Body shows in BLUE!
let ORIG_MODEL_CAPS = null; // Original capsules snapshot of imported armor XML
let SELECTED_CAP_IDX = 0;
let UNDO_STACK = [];
let POSE_MODE = 'standing';
let OFFICIAL_BONES = {}, STANDING_BONES = {}, BASE_BONES = {}, BONES = {};
let BONE_LINKS = [], SKEL_EDGES = {};
let DEF_BODY = null, DEF_HEAD = null;
let CURRENT_TOOL = 'orbit', ACTIVE_PART = 'ALL';
let HIDDEN_PARTS = new Set();
let FLAG_CONFIGS = {}; // Stores per-flag builder settings so clicking any Flag loads & updates THAT flag!
let SELECTED_INDICES = [];
let HOVER_PT = null, PART_COUNTER = 1;
let XF_BASE = null; // Live slider transform base snapshot
let animPlaying = false, animTime = 0, animReq = null;
let simClothPos = null, simClothVel = null;

const canvas = document.getElementById('glCanvas');
const labelCanvas = document.getElementById('labelCanvas');
const lctx = labelCanvas.getContext('2d');
const gl = canvas.getContext('webgl', { antialias: true, alpha: true });
let prog, uMVP, uColor, uPointSize, uLit, lastMVP = null;
let cam = { yaw: 0.28, pitch: 0.10, dist: 485, tx: 0, ty: 145, tz: 0 };
let gpuBuffers = {
  defBodyCaps: null, selBodyCap: null, defBodyTris: null, defHeadCaps: null, defHeadTris: null,
  comboFill: null, comboCaps: null,
  triFill: null, triFillDim: null, triWire: null, triWireDim: null, customEdges: null, verts: null, clothVerts: null, selVerts: null, modCaps: null,
  skel: null, skelPts: null, grid: null
};

function setStatus(m) { document.getElementById('status').textContent = m; }
function switchTab(name, el) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  el.classList.add('active');
  document.getElementById('tab-' + name).classList.add('active');
}

function setTool(t) {
  CURRENT_TOOL = t;
  ['Orbit','Pan','Pickpart','Pickcap','Select','Grab','Cut','Cloth','Erase'].forEach(nm => {
    const btn = document.getElementById('mode' + nm);
    if (btn) btn.className = (nm.toLowerCase() === t) ? 'btn tool-on' : 'btn sec';
  });
  if (t === 'pickpart') setStatus('Pick Part Mode: 3D mein kisi bhi Flag, Weapon ya Armor piece par tap karein — wahi active select hoga!');
  else if (t === 'pickcap') setStatus('Pick Cap Mode: 3D mein kisi bhi body capsule par tap karein — wo highlight hoga aur Tab 4 mein resize kar payenge!');
  else if (t === 'select') setStatus('Pick Dot Mode: 3D mein kisi bhi point par tap karke drag karein ya Tab 3 mein 0.1 micro-step se edit karein!');
  drawOverlay();
}

function pushUndo() {
  UNDO_STACK.push(JSON.stringify({ nodes: MODEL.nodes, tris: MODEL.tris, edges: MODEL.edges, capsules: MODEL.capsules, bodyCaps: BODY_CAPS, capsFromModel: CAPS_FROM_MODEL, flagConfigs: FLAG_CONFIGS, kasaConfigs: (typeof KASA_CONFIGS !== 'undefined' ? KASA_CONFIGS : {}), ccConfigs: (typeof CC_CONFIGS !== 'undefined' ? CC_CONFIGS : {}), activePart: ACTIVE_PART }));
  if (UNDO_STACK.length > 18) UNDO_STACK.shift();
}
function undoMesh() {
  if (!UNDO_STACK.length) return setStatus('Nothing to undo.');
  const snap = JSON.parse(UNDO_STACK.pop());
  MODEL.nodes = snap.nodes; MODEL.tris = snap.tris; MODEL.edges = snap.edges; MODEL.capsules = snap.capsules || [];
  if (snap.bodyCaps && snap.bodyCaps.length) BODY_CAPS = snap.bodyCaps;
  if (typeof snap.capsFromModel === 'boolean') CAPS_FROM_MODEL = snap.capsFromModel;
  if (snap.flagConfigs) FLAG_CONFIGS = snap.flagConfigs;
  if (snap.kasaConfigs && typeof KASA_CONFIGS !== 'undefined') KASA_CONFIGS = snap.kasaConfigs;
  if (snap.ccConfigs && typeof CC_CONFIGS !== 'undefined') { CC_CONFIGS = snap.ccConfigs; refreshCustomCapDropdown(); }
  if (snap.activePart) ACTIVE_PART = snap.activePart;
  SELECTED_INDICES = []; XF_BASE = null; resetXfSlidersUI();
  refreshPartDropdown(); refreshCapsuleDropdown(); syncSelectedCapUI(); updateCapSourceUI(); buildDefaultCharacterBuffers(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus('Undo applied!');
}

// ========== PER-CAPSULE EDITOR LOGIC ==========
function initBodyCapsulesFromDefault() {
  CAPS_FROM_MODEL = false;
  BODY_CAPS = (DEF_BODY.caps || []).map(([name, edge, r1, r2, m1, m2]) => ({
    name, edge, r1: Number(r1), r2: Number(r2), m1: Number(m1), m2: Number(m2), on: true
  }));
  SELECTED_CAP_IDX = Math.min(29, Math.max(0, BODY_CAPS.length - 1));
  refreshCapsuleDropdown();
  syncSelectedCapUI();
  updateCapSourceUI();
}
function capSubGroup(edge) {
  if (!SKEL_EDGES[edge]) return 'custom';
  if (['EChest','EClavicle_1','EClavicle_2','Muscle115','Muscle116','Muscle118','Muscle119'].includes(edge)) return 'chest';
  if (['EStomach','EPelvisM','EGroin','Muscle117','Muscle120'].includes(edge)) return 'stomach';
  if (/EArm_/.test(edge)) return 'upperarm';
  if (/EForearm_/.test(edge)) return 'forearm';
  if (/Hand|Fingers|Edge/.test(edge)) return 'hand';
  if (/EThigh_/.test(edge)) return 'thigh';
  if (/ECalf_/.test(edge)) return 'calf';
  if (/Foot|Toe|Heel|Heep|Instep/.test(edge)) return 'foot';
  return 'chest';
}
function friendlyCapLabel(c) {
  const e = c.edge;
  const side = e.endsWith('_1') ? 'R-' : (e.endsWith('_2') ? 'L-' : '');
  const part = c.m1 >= 0.35 ? 'Upper ' : (c.m2 >= 0.5 ? 'Lower ' : '');
  const base = e.replace(/_[12]$/, '').replace(/^E/, '');
  return `${c.on ? '●' : '○'} ${side}${part}${base} (R:${c.r1.toFixed(1)})`;
}
function refreshCapsuleDropdown() {
  const filt = document.getElementById('capGroupFilter').value;
  const sel = document.getElementById('capPickerSel');
  const items = BODY_CAPS.map((c, i) => ({ c, i })).filter(x => filt === 'ALL' || capSubGroup(x.c.edge) === filt);
  sel.innerHTML = items.map(x => `<option value="${x.i}" ${x.i === SELECTED_CAP_IDX ? 'selected' : ''}>${friendlyCapLabel(x.c)} [${x.c.name}]</option>`).join('');
  if (items.length && !items.some(x => x.i === SELECTED_CAP_IDX)) {
    SELECTED_CAP_IDX = items[0].i;
    sel.value = String(SELECTED_CAP_IDX);
  }
}
function findMirrorCapIndex(idx) {
  const c = BODY_CAPS[idx]; if (!c) return -1;
  let targetEdge = null;
  if (c.edge.endsWith('_1')) targetEdge = c.edge.slice(0, -2) + '_2';
  else if (c.edge.endsWith('_2')) targetEdge = c.edge.slice(0, -2) + '_1';
  else if (c.edge === 'EHeep_1') targetEdge = 'EHeel_2';
  else if (c.edge === 'EHeel_2') targetEdge = 'EHeep_1';
  else if (c.edge === 'Muscle115') targetEdge = 'Muscle118';
  else if (c.edge === 'Muscle118') targetEdge = 'Muscle115';
  else if (c.edge === 'Muscle116') targetEdge = 'Muscle119';
  else if (c.edge === 'Muscle119') targetEdge = 'Muscle116';
  else if (c.edge === 'Muscle117') targetEdge = 'Muscle120';
  else if (c.edge === 'Muscle120') targetEdge = 'Muscle117';
  if (!targetEdge) return -1;
  // Match same margin band (e.g. upper vs lower bicep)
  let best = -1, bestDiff = 99;
  BODY_CAPS.forEach((cand, j) => {
    if (j === idx || cand.edge !== targetEdge) return;
    const diff = Math.abs(cand.m1 - c.m1) + Math.abs(cand.m2 - c.m2);
    if (diff < bestDiff) { bestDiff = diff; best = j; }
  });
  return best;
}
function selectCapsuleByIdx(idx) {
  if (idx < 0 || idx >= BODY_CAPS.length) return;
  SELECTED_CAP_IDX = idx;
  syncSelectedCapUI();
  buildDefaultCharacterBuffers();
  renderGL();
}
function stepCapsule(dir) {
  const sel = document.getElementById('capPickerSel');
  if (!sel.options.length) return;
  const next = (sel.selectedIndex + dir + sel.options.length) % sel.options.length;
  sel.selectedIndex = next;
  selectCapsuleByIdx(parseInt(sel.value));
}
function syncSelectedCapUI() {
  const c = BODY_CAPS[SELECTED_CAP_IDX]; if (!c) return;
  document.getElementById('capTitle').textContent = `${c.name} (${c.edge})`;
  document.getElementById('capEnabledChk').checked = !!c.on;
  document.getElementById('capR1').value = c.r1; document.getElementById('vCapR1').textContent = c.r1.toFixed(1);
  document.getElementById('capR2').value = c.r2; document.getElementById('vCapR2').textContent = c.r2.toFixed(1);
  document.getElementById('capM1').value = c.m1; document.getElementById('vCapM1').textContent = c.m1.toFixed(2);
  document.getElementById('capM2').value = c.m2; document.getElementById('vCapM2').textContent = c.m2.toFixed(2);
}
function editSelCap(prop, val) {
  const c = BODY_CAPS[SELECTED_CAP_IDX]; if (!c) return;
  const linkR = document.getElementById('capLinkR').checked;
  const mirrorIdx = document.getElementById('capMirrorLR').checked ? findMirrorCapIndex(SELECTED_CAP_IDX) : -1;
  const applyOne = (cap) => {
    if (!cap) return;
    if (prop === 'r1') { cap.r1 = Math.max(0.5, Math.min(45, val)); if (linkR) cap.r2 = cap.r1; }
    else if (prop === 'r2') { cap.r2 = Math.max(0.5, Math.min(45, val)); if (linkR) cap.r1 = cap.r2; }
    else if (prop === 'm1') cap.m1 = Math.max(0, Math.min(0.9, val));
    else if (prop === 'm2') cap.m2 = Math.max(0, Math.min(0.9, val));
    else if (prop === 'on') cap.on = !!val;
  };
  applyOne(c);
  if (mirrorIdx !== -1) applyOne(BODY_CAPS[mirrorIdx]);
  syncSelectedCapUI();
  refreshCapsuleDropdown();
  buildDefaultCharacterBuffers();
  renderGL();
}
function bumpSelCap(prop, delta) {
  const c = BODY_CAPS[SELECTED_CAP_IDX]; if (!c) return;
  pushUndo();
  editSelCap(prop, Number(c[prop]) + delta);
}
function resetBodyCapsules() {
  pushUndo();
  ['bpChest','bpStomach','bpArm1','bpArm2','bpLeg1','bpLeg2'].forEach(id => { document.getElementById(id).checked = true; });
  ['bpGlobalScale','bpChestScale','bpStomachScale','bpArmScale','bpLegScale'].forEach(id => { const el = document.getElementById(id); if (el) el.value = '1.0'; });
  initBodyCapsulesFromDefault();
  onBodyPartsChange();
  setStatus('Reset all 82 SF2 capsules to default sizes!');
}
async function onImportCapsulePack() {
  const f = (document.getElementById('capPackPicker').files || [])[0]; if (!f) return;
  const res = await fetch('/mdl/api/parse_xml?pose=' + POSE_MODE, { method: 'POST', body: await f.text() });
  const data = await res.json();
  if (data.error || !data.model || !data.model.capsules || !data.model.capsules.length) {
    return setStatus('Is XML mein koi <Capsule> nahi mila!');
  }
  pushUndo();
  BODY_CAPS = data.model.capsules.map(c => ({ name: c.name, edge: c.edge, r1: c.r1, r2: c.r2, m1: c.m1, m2: c.m2, on: true }));
  ORIG_MODEL_CAPS = JSON.parse(JSON.stringify(BODY_CAPS));
  CAPS_FROM_MODEL = true;
  SELECTED_CAP_IDX = 0;
  refreshCapsuleDropdown(); syncSelectedCapUI(); updateCapSourceUI(); buildDefaultCharacterBuffers(); renderGL();
  setStatus(`Loaded ${BODY_CAPS.length} armor capsules from ${f.name} (Default body hidden, Armor body shown in Blue)!`);
}

// ========== LIVE FINE TRANSFORM SLIDERS (ZERO DRIFT) ==========
function resetXfSlidersUI() {
  ['slPosX','slPosY','slPosZ','slRotY','slRotX','slRotZ'].forEach(id => { document.getElementById(id).value = '0'; });
  ['slScAll','slScX','slScY','slScZ'].forEach(id => { document.getElementById(id).value = '100'; });
  ['vPosX','vPosY','vPosZ'].forEach(id => { document.getElementById(id).textContent = '0.0'; });
  ['vRotY','vRotX','vRotZ'].forEach(id => { document.getElementById(id).textContent = '0°'; });
  ['vScAll','vScX','vScY','vScZ'].forEach(id => { document.getElementById(id).textContent = '100%'; });
}
function resetXfSliders() { XF_BASE = null; resetXfSlidersUI(); setStatus('Sliders zeroed (current position locked as new baseline).'); }
function beginLiveXf() {
  if (XF_BASE) return;
  const arr = getActiveNodes(); if (!arr.length) return;
  pushUndo();
  const b = getBounds(arr);
  XF_BASE = { pivot: [b.cx, b.cy, b.cz], snap: arr.map(n => ({ ref: n, x: n.x, y: n.y, z: n.z })) };
}
function applyLiveXf() {
  if (!XF_BASE) beginLiveXf();
  if (!XF_BASE) return;
  const px = parseFloat(document.getElementById('slPosX').value) || 0;
  const py = parseFloat(document.getElementById('slPosY').value) || 0;
  const pz = parseFloat(document.getElementById('slPosZ').value) || 0;
  const ry = (parseFloat(document.getElementById('slRotY').value) || 0) * Math.PI / 180;
  const rx = (parseFloat(document.getElementById('slRotX').value) || 0) * Math.PI / 180;
  const rz = (parseFloat(document.getElementById('slRotZ').value) || 0) * Math.PI / 180;
  const sAll = (parseFloat(document.getElementById('slScAll').value) || 100) / 100;
  const sx = sAll * ((parseFloat(document.getElementById('slScX').value) || 100) / 100);
  const sy = sAll * ((parseFloat(document.getElementById('slScY').value) || 100) / 100);
  const sz = sAll * ((parseFloat(document.getElementById('slScZ').value) || 100) / 100);

  document.getElementById('vPosX').textContent = px.toFixed(1);
  document.getElementById('vPosY').textContent = py.toFixed(1);
  document.getElementById('vPosZ').textContent = pz.toFixed(1);
  document.getElementById('vRotY').textContent = Math.round(ry*180/Math.PI) + '°';
  document.getElementById('vRotX').textContent = Math.round(rx*180/Math.PI) + '°';
  document.getElementById('vRotZ').textContent = Math.round(rz*180/Math.PI) + '°';
  document.getElementById('vScAll').textContent = Math.round(sAll*100) + '%';
  document.getElementById('vScX').textContent = document.getElementById('slScX').value + '%';
  document.getElementById('vScY').textContent = document.getElementById('slScY').value + '%';
  document.getElementById('vScZ').textContent = document.getElementById('slScZ').value + '%';

  const [cx, cy, cz] = XF_BASE.pivot;
  const cy_ = Math.cos(ry), sy_ = Math.sin(ry), cx_ = Math.cos(rx), sx_ = Math.sin(rx), cz_ = Math.cos(rz), sz_ = Math.sin(rz);
  XF_BASE.snap.forEach(item => {
    let x = (item.x - cx) * sx, y = (item.y - cy) * sy, z = (item.z - cz) * sz;
    // Rot X (pitch)
    let y1 = y*cx_ - z*sx_, z1 = y*sx_ + z*cx_; y = y1; z = z1;
    // Rot Y (yaw)
    let x2 = x*cy_ + z*sy_, z2 = -x*sy_ + z*cy_; x = x2; z = z2;
    // Rot Z (roll)
    let x3 = x*cz_ - y*sz_, y3 = x*sz_ + y*cz_; x = x3; y = y3;
    item.ref.x = cx + x + px; item.ref.y = cy + y + py; item.ref.z = cz + z + pz;
    if (item.ref.children && item.ref.children.length) { item.ref.children = []; item.ref.lcc = []; }
  });
  rebuildModelBuffers();
}
function stepPos(ax, dir) {
  const st = parseFloat(document.getElementById('fineStep').value) || 1.0;
  const id = ax === 'x' ? 'slPosX' : (ax === 'y' ? 'slPosY' : 'slPosZ');
  beginLiveXf();
  document.getElementById(id).value = Math.max(-50, Math.min(50, (parseFloat(document.getElementById(id).value)||0) + dir * st));
  applyLiveXf();
}
function stepRot(ax, deg) {
  const id = ax === 'x' ? 'slRotX' : (ax === 'y' ? 'slRotY' : 'slRotZ');
  const el = document.getElementById(id);
  beginLiveXf();
  el.value = Math.max(parseFloat(el.min), Math.min(parseFloat(el.max), (parseFloat(el.value)||0) + deg));
  applyLiveXf();
}

// ========== HEAD CLEARANCE + CAPSULE HUG + SMOOTH CUT BORDERS ==========
function fixHeadCollarClearance(hardCut) {
  const arr = getActiveNodes(); if (!arr.length) return setStatus('Pehle custom armor import karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const gap = parseFloat(document.getElementById('neckGapVal').value) || 5;
  const maxY = BASE_BONES.NNeck[1] - gap;
  if (hardCut) {
    const del = new Set();
    arr.forEach(n => { if (n.y > maxY) del.add(n.name); });
    MODEL.nodes = MODEL.nodes.filter(n => !del.has(n.name));
    MODEL.tris = MODEL.tris.filter(t => !del.has(t.n1) && !del.has(t.n2) && !del.has(t.n3));
    MODEL.edges = MODEL.edges.filter(e => !del.has(e.end1) && !del.has(e.end2));
    SELECTED_INDICES = [];
    refreshPartDropdown(); rebuildModelBuffers();
    setStatus(`Cut ${del.size} collar dots above NNeck-${gap}! Ab Nonna/Head bilkul touch nahi hoga.`);
  } else {
    let moved = 0;
    arr.forEach(n => {
      if (n.y > maxY) {
        const excess = n.y - maxY;
        n.y = maxY - Math.min(2.0, excess * 0.15);
        moved++;
      }
    });
    rebuildModelBuffers();
    setStatus(`Pushed ${moved} high collar dots down below NNeck-${gap}! Combo Preview mein Nonna head check karein.`);
  }
}

function hugOutsideCapsules() {
  const arr = getActiveNodes(); if (!arr.length) return setStatus('Pehle custom armor import karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const bp = getBodyPartsState();
  const gSc = bp.global_scale || 1.0;
  const scaleMap = { chest: bp.chest_scale*gSc, stomach: bp.stomach_scale*gSc, arm_1: bp.arm_scale*gSc, arm_2: bp.arm_scale*gSc, leg_1: bp.leg_scale*gSc, leg_2: bp.leg_scale*gSc };
  // Collect active body capsule segments
  const segs = [];
  BODY_CAPS.forEach(c => {
    if (!c.on) return;
    const cat = classifyCapJS(c.edge); if (!bp[cat]) return;
    const pair = SKEL_EDGES[c.edge]; if (!pair || !BONES[pair[0]] || !BONES[pair[1]]) return;
    const e1 = BONES[pair[0]], e2 = BONES[pair[1]];
    const t0 = Math.max(0, Math.min(0.98, c.m1)), t1 = Math.max(t0+0.02, Math.min(1, 1 - c.m2));
    const p1 = [e1[0]+(e2[0]-e1[0])*t0, e1[1]+(e2[1]-e1[1])*t0, e1[2]+(e2[2]-e1[2])*t0];
    const p2 = [e1[0]+(e2[0]-e1[0])*t1, e1[1]+(e2[1]-e1[1])*t1, e1[2]+(e2[2]-e1[2])*t1];
    const sc = scaleMap[cat] || 1.0;
    segs.push({ p1, p2, r1: c.r1*sc, r2: c.r2*sc });
  });
  let pushed = 0;
  arr.forEach(n => {
    segs.forEach(s => {
      const abx = s.p2[0]-s.p1[0], aby = s.p2[1]-s.p1[1], abz = s.p2[2]-s.p1[2];
      const ab2 = abx*abx + aby*aby + abz*abz;
      const t = ab2 > 1e-6 ? Math.max(0, Math.min(1, ((n.x-s.p1[0])*abx + (n.y-s.p1[1])*aby + (n.z-s.p1[2])*abz) / ab2)) : 0;
      const cx = s.p1[0] + t*abx, cy = s.p1[1] + t*aby, cz = s.p1[2] + t*abz;
      const dx = n.x - cx, dy = n.y - cy, dz = n.z - cz;
      const d = Math.hypot(dx, dy, dz);
      const minR = (s.r1*(1-t) + s.r2*t) + 1.8;
      if (d > 0.01 && d < minR) {
        const k = minR / d;
        n.x = cx + dx*k; n.y = cy + dy*k; n.z = cz + dz*k;
        pushed++;
      }
    });
  });
  rebuildModelBuffers();
  setStatus(`Hugged ${pushed} buried dots smoothly outside Body Capsules (+1.8 clearance)!`);
}

function smoothCutBorders() {
  const arr = getActiveNodes(); if (!arr.length) return;
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const byName = {}; MODEL.nodes.forEach(n => { byName[n.name] = n; });
  const edgeCnt = new Map(), adj = new Map();
  MODEL.tris.forEach(t => {
    [[t.n1,t.n2],[t.n2,t.n3],[t.n3,t.n1]].forEach(([a,b]) => {
      const key = a < b ? `${a}|${b}` : `${b}|${a}`;
      edgeCnt.set(key, (edgeCnt.get(key) || 0) + 1);
      if (!adj.has(a)) adj.set(a, new Set());
      if (!adj.has(b)) adj.set(b, new Set());
      adj.get(a).add(b); adj.get(b).add(a);
    });
  });
  const borderNodes = new Set();
  edgeCnt.forEach((cnt, key) => {
    if (cnt === 1) { const [a, b] = key.split('|'); borderNodes.add(a); borderNodes.add(b); }
  });
  let smoothed = 0;
  for (let it = 0; it < 2; it++) {
    const next = {};
    arr.forEach(n => {
      if (!borderNodes.has(n.name)) return;
      const nbs = Array.from(adj.get(n.name) || []).filter(nm => byName[nm]);
      if (nbs.length < 2) return;
      let ax = 0, ay = 0, az = 0;
      nbs.forEach(nm => { ax += byName[nm].x; ay += byName[nm].y; az += byName[nm].z; });
      next[n.name] = [n.x*0.45 + (ax/nbs.length)*0.55, n.y*0.45 + (ay/nbs.length)*0.55, n.z*0.45 + (az/nbs.length)*0.55];
    });
    Object.keys(next).forEach(nm => { byName[nm].x = next[nm][0]; byName[nm].y = next[nm][1]; byName[nm].z = next[nm][2]; smoothed++; });
  }
  rebuildModelBuffers();
  setStatus(`Smoothed jagged cut borders (${Math.round(smoothed/2)} border dots relaxed)!`);
}

// ========== BODY PARTS & PART DROPDOWN ==========
function getBodyPartsState() {
  return {
    chest: document.getElementById('bpChest').checked,
    stomach: document.getElementById('bpStomach').checked,
    arm_1: document.getElementById('bpArm1').checked,
    arm_2: document.getElementById('bpArm2').checked,
    leg_1: document.getElementById('bpLeg1').checked,
    leg_2: document.getElementById('bpLeg2').checked,
    chest_scale: parseFloat(document.getElementById('bpChestScale').value) || 1.0,
    stomach_scale: parseFloat(document.getElementById('bpStomachScale').value) || 1.0,
    arm_scale: parseFloat(document.getElementById('bpArmScale').value) || 1.0,
    leg_scale: parseFloat(document.getElementById('bpLegScale').value) || 1.0,
    global_scale: parseFloat(document.getElementById('bpGlobalScale')?.value) || 1.0,
    custom: true,
  };
}
function classifyCapJS(e) {
  if (!SKEL_EDGES[e]) return 'custom';
  if (['EChest','EClavicle_1','EClavicle_2','Muscle115','Muscle116','Muscle118','Muscle119'].includes(e)) return 'chest';
  if (['EStomach','EPelvisM','EGroin','Muscle117','Muscle120'].includes(e)) return 'stomach';
  if (e.endsWith('_1')) return /Thigh|Calf|Foot|Toe|Heel|Heep|Instep/.test(e) ? 'leg_1' : 'arm_1';
  if (e.endsWith('_2')) return /Thigh|Calf|Foot|Toe|Heel|Heep|Instep/.test(e) ? 'leg_2' : 'arm_2';
  return 'chest';
}
function onBodyPartsChange() {
  const bp = getBodyPartsState();
  document.getElementById('vChestSc').textContent = bp.chest_scale.toFixed(2) + 'x';
  document.getElementById('vStomSc').textContent = bp.stomach_scale.toFixed(2) + 'x';
  document.getElementById('vArmSc').textContent = bp.arm_scale.toFixed(2) + 'x';
  document.getElementById('vLegSc').textContent = bp.leg_scale.toFixed(2) + 'x';
  const vg = document.getElementById('vGlobalSc'); if (vg) vg.textContent = (bp.global_scale || 1.0).toFixed(2) + 'x';
  buildDefaultCharacterBuffers(); renderGL();
}
function presetObjChestOnly() {
  document.getElementById('bpChest').checked = false;
  document.getElementById('bpStomach').checked = true;
  document.getElementById('bpArm1').checked = true; document.getElementById('bpArm2').checked = true;
  document.getElementById('bpLeg1').checked = true; document.getElementById('bpLeg2').checked = true;
  document.getElementById('mergeDefBodyChk').checked = true;
  onBodyPartsChange();
  setStatus('Default Chest OFF — Arms & Legs ON!');
}

function getActiveNodes() {
  if (ACTIVE_PART === 'ALL') return MODEL.nodes;
  return MODEL.nodes.filter(n => (n.part || 'Main') === ACTIVE_PART);
}
function escapeAttr(s) { return String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/'/g,'&#39;').replace(/</g,'&lt;'); }
function refreshPartDropdown() {
  const parts = Array.from(new Set(MODEL.nodes.map(n => n.part || 'Main')));
  const sel = document.getElementById('activePartSel');
  if (ACTIVE_PART !== 'ALL' && !parts.includes(ACTIVE_PART)) ACTIVE_PART = parts.length ? parts[parts.length - 1] : 'ALL';
  sel.innerHTML = '<option value="ALL">All Parts (' + MODEL.nodes.length + ' dots)</option>' +
    parts.map(p => `<option value="${escapeAttr(p)}" ${p === ACTIVE_PART ? 'selected' : ''}>${escapeAttr(p)} (${MODEL.nodes.filter(n => (n.part || 'Main') === p).length})</option>`).join('');
  renderPartsStrip(parts);
}
function renderPartsStrip(parts) {
  const strip = document.getElementById('partsStrip');
  if (!strip) return;
  if (!parts || !parts.length) {
    strip.innerHTML = '<span style="font-size:11px; color:#64748b;">Parts: Koi custom flag/armor nahi — Tab 1 se import karein ya Tab 5 se banayein.</span>';
    return;
  }
  let html = `<div class="pchip ${ACTIVE_PART === 'ALL' ? 'active' : ''}" onclick="selectPartByName('ALL')">All (${parts.length})</div>`;
  parts.forEach(p => {
    const cnt = MODEL.nodes.filter(n => (n.part || 'Main') === p).length;
    const isAct = (p === ACTIVE_PART);
    const isHid = HIDDEN_PARTS.has(p);
    const enc = encodeURIComponent(p);
    const isFlag = !!FLAG_CONFIGS[p];
    html += `<div class="pchip ${isAct ? 'active' : ''} ${isHid ? 'hidden-part' : ''}" onclick="selectPartByName(decodeURIComponent('${enc}'))">`
      + `<span>${isFlag ? '⚑ ' : ''}${escapeAttr(p)} <small style="opacity:0.7;">(${cnt})</small></span>`
      + `<button class="pchip-act" title="Hide/Show in 3D" onclick="event.stopPropagation(); togglePartHidden(decodeURIComponent('${enc}'))">${isHid ? '○' : '●'}</button>`
      + `<button class="pchip-act" title="Copy/Duplicate" onclick="event.stopPropagation(); duplicatePartByName(decodeURIComponent('${enc}'))">⧉</button>`
      + `<button class="pchip-act del" title="Delete only this part" onclick="event.stopPropagation(); deletePartByName(decodeURIComponent('${enc}'))">✕</button>`
      + `</div>`;
  });
  strip.innerHTML = html;
}
function selectPartByName(pName) {
  ACTIVE_PART = pName || 'ALL';
  XF_BASE = null; resetXfSlidersUI(); SELECTED_INDICES = [];
  if (FLAG_CONFIGS[ACTIVE_PART]) loadFlagConfigToUI(FLAG_CONFIGS[ACTIVE_PART]);
  if (typeof KASA_CONFIGS !== 'undefined' && KASA_CONFIGS[ACTIVE_PART]) loadKasaConfigToUI(KASA_CONFIGS[ACTIVE_PART]);
  if (typeof CC_CONFIGS !== 'undefined' && CC_CONFIGS[ACTIVE_PART]) loadCustomCapToUI(CC_CONFIGS[ACTIVE_PART]);
  if (typeof HP_CONFIGS !== 'undefined' && HP_CONFIGS[ACTIVE_PART]) loadHangingPropToUI(HP_CONFIGS[ACTIVE_PART]);
  if (typeof BW_CONFIGS !== 'undefined' && BW_CONFIGS[ACTIVE_PART]) loadBackWeaponToUI(BW_CONFIGS[ACTIVE_PART]);
  if (typeof syncLockPartBtn === 'function') syncLockPartBtn();
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(ACTIVE_PART === 'ALL'
    ? 'Selected ALL parts.'
    : `Selected "${ACTIVE_PART}" (Bright Cyan in 3D)${FLAG_CONFIGS[ACTIVE_PART] ? ' — Flag sliders synced to this flag!' : ' — Move/Edit/Dot-sculpt ready!'}`);
}
function togglePartHidden(pName) {
  if (HIDDEN_PARTS.has(pName)) HIDDEN_PARTS.delete(pName); else HIDDEN_PARTS.add(pName);
  refreshPartDropdown(); rebuildModelBuffers();
}
function deletePartByName(pName) {
  if (!pName || pName === 'ALL') return clearCustomModel();
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const rem = new Set(MODEL.nodes.filter(n => (n.part || 'Main') === pName).map(n => n.name));
  MODEL.nodes = MODEL.nodes.filter(n => !rem.has(n.name));
  MODEL.tris = MODEL.tris.filter(t => !rem.has(t.n1) && !rem.has(t.n2) && !rem.has(t.n3));
  const remEdges = new Set(MODEL.edges.filter(e => rem.has(e.end1) || rem.has(e.end2)).map(e => e.name));
  MODEL.edges = MODEL.edges.filter(e => !rem.has(e.end1) && !rem.has(e.end2));
  MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== pName && !remEdges.has(c.edge));
  HIDDEN_PARTS.delete(pName);
  delete FLAG_CONFIGS[pName];
  if (typeof KASA_CONFIGS !== 'undefined') delete KASA_CONFIGS[pName];
  if (typeof CC_CONFIGS !== 'undefined') delete CC_CONFIGS[pName];
  if (typeof HP_CONFIGS !== 'undefined') delete HP_CONFIGS[pName];
  if (typeof BW_CONFIGS !== 'undefined') delete BW_CONFIGS[pName];
  if (typeof refreshCustomCapDropdown === 'function') refreshCustomCapDropdown();
  const remaining = Array.from(new Set(MODEL.nodes.map(n => n.part || 'Main')));
  if (ACTIVE_PART === pName) ACTIVE_PART = remaining.length ? remaining[remaining.length - 1] : 'ALL';
  SELECTED_INDICES = [];
  if (FLAG_CONFIGS[ACTIVE_PART]) loadFlagConfigToUI(FLAG_CONFIGS[ACTIVE_PART]);
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Deleted "${pName}"! Active switched to: ${ACTIVE_PART}`);
}
function duplicatePartByName(pName) {
  const src = (pName === 'ALL') ? MODEL.nodes : MODEL.nodes.filter(n => (n.part || 'Main') === pName);
  if (!src.length) return;
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const newPart = `${pName === 'ALL' ? 'Copy' : pName}_C${PART_COUNTER++}`;
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'Cp' + PART_COUNTER + '_';
  const nameMap = new Map();
  src.forEach((n, i) => {
    const nn = `${pref}N${i+1}`; nameMap.set(n.name, nn);
    MODEL.nodes.push({
      name: nn, type: n.type, x: n.x + 6, y: n.y, z: n.z - 4,
      mass: n.mass, fixed: n.fixed, cloth: n.cloth, attenuation: n.attenuation,
      children: [], lcc: [], part: newPart, rig_override: n.rig_override || ''
    });
  });
  let ti = 1;
  MODEL.tris.forEach(t => {
    if (nameMap.has(t.n1) && nameMap.has(t.n2) && nameMap.has(t.n3)) {
      MODEL.tris.push({ name: `${pref}T${ti++}`, n1: nameMap.get(t.n1), n2: nameMap.get(t.n2), n3: nameMap.get(t.n3) });
    }
  });
  let ei = 1;
  MODEL.edges.forEach(e => {
    if (nameMap.has(e.end1) && nameMap.has(e.end2)) {
      MODEL.edges.push({ name: `${pref}E${ei++}`, end1: nameMap.get(e.end1), end2: nameMap.get(e.end2), collisible: e.collisible });
    }
  });
  if (FLAG_CONFIGS[pName]) {
    FLAG_CONFIGS[newPart] = Object.assign({}, FLAG_CONFIGS[pName], { sideX: (FLAG_CONFIGS[pName].sideX || 0) + 6 });
    loadFlagConfigToUI(FLAG_CONFIGS[newPart]);
  }
  ACTIVE_PART = newPart; SELECTED_INDICES = [];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Duplicated "${pName}" -> "${newPart}"!`);
}
function duplicateActivePart() { duplicatePartByName(ACTIVE_PART); }
function onActivePartChange() { selectPartByName(document.getElementById('activePartSel').value); }
function deleteActivePart() { deletePartByName(ACTIVE_PART); }

// ========== WEBGL RENDERER ==========
function initGL() {
  if (!gl) return setStatus('WebGL not supported!');
  const vs = `attribute vec3 aPos; attribute vec3 aNor; uniform mat4 uMVP; uniform float uPointSize; varying vec3 vNor;
    void main() { gl_Position = uMVP * vec4(aPos, 1.0); gl_PointSize = uPointSize; vNor = aNor; }`;
  const fs = `precision mediump float; uniform vec4 uColor; uniform float uLit; varying vec3 vNor;
    void main() {
      if (uLit > 0.5) {
        vec3 n = normalize(vNor);
        float d1 = abs(dot(n, normalize(vec3(0.45, 0.75, 0.55))));
        float d2 = abs(dot(n, normalize(vec3(-0.62, -0.18, -0.48))));
        float rim = pow(1.0 - abs(dot(n, normalize(vec3(0.0, 0.15, 1.0)))), 2.0) * 0.18;
        gl_FragColor = vec4(min(vec3(1.0), uColor.rgb * (0.34 + 0.58 * d1 + 0.20 * d2) + vec3(rim)), uColor.a);
      } else { gl_FragColor = uColor; }
    }`;
  const compile = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  prog = gl.createProgram();
  gl.attachShader(prog, compile(gl.VERTEX_SHADER, vs));
  gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  uMVP = gl.getUniformLocation(prog, 'uMVP');
  uColor = gl.getUniformLocation(prog, 'uColor');
  uPointSize = gl.getUniformLocation(prog, 'uPointSize');
  uLit = gl.getUniformLocation(prog, 'uLit');
  gl.enable(gl.DEPTH_TEST); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  buildGridBuffer(); resizeGL(); window.addEventListener('resize', resizeGL);
}
function resizeGL() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.floor(canvas.clientWidth * dpr); canvas.height = Math.floor(canvas.clientHeight * dpr);
  labelCanvas.width = canvas.clientWidth; labelCanvas.height = canvas.clientHeight;
  gl.viewport(0, 0, canvas.width, canvas.height); renderGL();
}
function makeBuf(posArr, norArr = null) {
  const pb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(posArr), gl.STATIC_DRAW);
  let nb = null;
  if (norArr) { nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, nb); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(norArr), gl.STATIC_DRAW); }
  return { buf: pb, nbuf: nb, count: posArr.length / 3 };
}
function buildGridBuffer() {
  const pts = []; for (let i = -200; i <= 200; i += 25) pts.push(i, 0, -200, i, 0, 200, -200, 0, i, 200, 0, i);
  gpuBuffers.grid = makeBuf(pts);
}
function pushTri(posOut, norOut, a, b, c) {
  const ux = b[0]-a[0], uy = b[1]-a[1], uz = b[2]-a[2], vx = c[0]-a[0], vy = c[1]-a[1], vz = c[2]-a[2];
  let nx = uy*vz - uz*vy, ny = uz*vx - ux*vz, nz = ux*vy - uy*vx;
  const nl = Math.hypot(nx, ny, nz) || 1; nx /= nl; ny /= nl; nz /= nl;
  posOut.push(...a, ...b, ...c); norOut.push(nx, ny, nz, nx, ny, nz, nx, ny, nz);
}
function addShadedCapsule(posOut, norOut, e1, e2, r1, r2, m1 = 0, m2 = 0) {
  if (!e1 || !e2) return;
  const tStart = Math.max(0, Math.min(0.98, m1 || 0)), tEnd = Math.max(tStart + 0.02, Math.min(1.0, 1.0 - (m2 || 0)));
  const p1 = [e1[0]+(e2[0]-e1[0])*tStart, e1[1]+(e2[1]-e1[1])*tStart, e1[2]+(e2[2]-e1[2])*tStart];
  const p2 = [e1[0]+(e2[0]-e1[0])*tEnd, e1[1]+(e2[1]-e1[1])*tEnd, e1[2]+(e2[2]-e1[2])*tEnd];
  const dx = p2[0]-p1[0], dy = p2[1]-p1[1], dz = p2[2]-p1[2], len = Math.hypot(dx, dy, dz) || 1;
  const ux = dx/len, uy = dy/len, uz = dz/len;
  let px = -uz, py = 0, pz = ux; if (Math.hypot(px, py, pz) < 0.15) { px = 1; py = 0; pz = 0; }
  const pl = Math.hypot(px, py, pz); px/=pl; py/=pl; pz/=pl;
  const qx = uy*pz - uz*py, qy = uz*px - ux*pz, qz = ux*py - uy*px;
  const segs = 10;
  const ring = (c, rad) => {
    const pts = [];
    for (let i = 0; i < segs; i++) {
      const a = (i / segs) * Math.PI * 2, ca = Math.cos(a)*rad, sa = Math.sin(a)*rad;
      pts.push([c[0]+px*ca+qx*sa, c[1]+py*ca+qy*sa, c[2]+pz*ca+qz*sa]);
    }
    return pts;
  };
  const rad1 = Math.max(0.6, r1 || 5.0), rad2 = Math.max(0.6, r2 || rad1);
  const rA = ring(p1, rad1), rB = ring(p2, rad2);
  const mA = ring([p1[0]-ux*rad1*0.6, p1[1]-uy*rad1*0.6, p1[2]-uz*rad1*0.6], rad1*0.72);
  const mB = ring([p2[0]+ux*rad2*0.6, p2[1]+uy*rad2*0.6, p2[2]+uz*rad2*0.6], rad2*0.72);
  const t1 = [p1[0]-ux*rad1, p1[1]-uy*rad1, p1[2]-uz*rad1], t2 = [p2[0]+ux*rad2, p2[1]+uy*rad2, p2[2]+uz*rad2];
  for (let i = 0; i < segs; i++) {
    const j = (i + 1) % segs;
    pushTri(posOut, norOut, rA[i], rA[j], rB[j]); pushTri(posOut, norOut, rA[i], rB[j], rB[i]);
    pushTri(posOut, norOut, mA[i], mA[j], rA[j]); pushTri(posOut, norOut, mA[i], rA[j], rA[i]);
    pushTri(posOut, norOut, t1, mA[j], mA[i]);
    pushTri(posOut, norOut, rB[i], rB[j], mB[j]); pushTri(posOut, norOut, rB[i], mB[j], mB[i]);
    pushTri(posOut, norOut, t2, mB[i], mB[j]);
  }
}

function buildDefaultCharacterBuffers() {
  const sPts = [], jPts = [];
  BONE_LINKS.forEach(([a, b]) => { if (BONES[a] && BONES[b]) sPts.push(...BONES[a], ...BONES[b]); });
  Object.values(BONES).forEach(p => jPts.push(...p));
  gpuBuffers.skel = makeBuf(sPts); gpuBuffers.skelPts = makeBuf(jPts);

  rebuildActiveCapsulesBuffer();

  if (DEF_BODY) {
    const bMap = Object.assign({}, BONES);
    DEF_BODY.nodes.forEach(nd => {
      if (nd.ch && nd.w && nd.ch.every(c => BONES[c])) {
        let ax=0, ay=0, az=0;
        for (let k=0; k<4; k++) { const bp0=BONES[nd.ch[k]]; ax+=bp0[0]*nd.w[k]; ay+=bp0[1]*nd.w[k]; az+=bp0[2]*nd.w[k]; }
        bMap[nd.n] = [ax, ay, az];
      } else if (POSE_MODE === 'official') bMap[nd.n] = nd.p;
    });
    const btP = [], btN = [];
    DEF_BODY.tris.forEach(([a, b, c]) => { if (bMap[a] && bMap[b] && bMap[c]) pushTri(btP, btN, bMap[a], bMap[b], bMap[c]); });
    gpuBuffers.defBodyTris = makeBuf(btP, btN);
  }

  if (DEF_HEAD) {
    const ho = typeof getHeadOpts === 'function' ? getHeadOpts() : { caps_on: true, mesh_on: true, tail_on: true, head_r: 13, neck_r: 9, top_m2: 0.5, tail_len: 1.0, tail_wid: 1.0 };
    const hcP = [], hcN = [];
    if (ho.caps_on) {
      DEF_HEAD.caps.forEach(([nm, ed, r1, r2, m1, m2]) => {
        const pair = SKEL_EDGES[ed];
        if (!pair || !BONES[pair[0]] || !BONES[pair[1]]) return;
        let ur1 = r1, ur2 = r2, um1 = m1, um2 = m2;
        if (ed === 'EHead') { ur1 = ho.head_r; ur2 = ho.head_r; um2 = ho.top_m2; }
        else if (ed === 'ENeck') { ur1 = ho.neck_r * 1.11; ur2 = ho.neck_r * 0.89; }
        addShadedCapsule(hcP, hcN, BONES[pair[0]], BONES[pair[1]], ur1, ur2, um1, um2);
      });
    }
    gpuBuffers.defHeadCaps = makeBuf(hcP, hcN);

    const hMap = Object.assign({}, BONES);
    const clothSet = new Set();
    DEF_HEAD.nodes.forEach(nd => {
      if (nd.cl) clothSet.add(nd.n);
      if (nd.ch && nd.w && nd.ch.every(c => BONES[c])) {
        let ax=0, ay=0, az=0;
        for (let k=0; k<4; k++) { const bp0=BONES[nd.ch[k]]; ax+=bp0[0]*nd.w[k]; ay+=bp0[1]*nd.w[k]; az+=bp0[2]*nd.w[k]; }
        hMap[nd.n] = [ax, ay, az];
      } else hMap[nd.n] = [...nd.p];
    });
    // Anchor center of waving tail roots for clean length/width scaling & live wave preview
    const tailRootNames = ['HEAD-MacroNode108', 'HEAD-MacroNode109', 'HEAD-MacroNode110', 'HEAD-MacroNode111'];
    let rx = 0, ry = 0, rz = 0, rc = 0;
    tailRootNames.forEach(rn => { if (hMap[rn]) { rx += hMap[rn][0]; ry += hMap[rn][1]; rz += hMap[rn][2]; rc++; } });
    if (rc > 0) {
      rx /= rc; ry /= rc; rz /= rc;
      const sway = animPlaying ? Math.sin(animTime * 4.2) * 4.5 : 0;
      const flutter = animPlaying ? Math.cos(animTime * 5.6) * 2.8 : 0;
      clothSet.forEach(cn => {
        const p = hMap[cn]; if (!p) return;
        const dx = p[0] - rx, dy = p[1] - ry, dz = p[2] - rz;
        const distF = Math.min(1.5, Math.hypot(dx, dy, dz) / 22.0);
        hMap[cn] = [
          rx + dx * ho.tail_wid + sway * distF * 0.45,
          ry + dy * ho.tail_wid + flutter * distF,
          rz + dz * ho.tail_len + sway * distF
        ];
      });
    }
    const htP = [], htN = [];
    DEF_HEAD.tris.forEach(([a, b, c]) => {
      const isTail = clothSet.has(a) || clothSet.has(b) || clothSet.has(c);
      if (isTail && !ho.tail_on) return;
      if (!isTail && !ho.mesh_on) return;
      if (hMap[a] && hMap[b] && hMap[c]) pushTri(htP, htN, hMap[a], hMap[b], hMap[c]);
    });
    gpuBuffers.defHeadTris = makeBuf(htP, htN);
  }
  rebuildComboBuffers();
}

function rebuildComboBuffers() {
  if (!COMBO_MODEL) { gpuBuffers.comboFill = null; gpuBuffers.comboCaps = null; return; }
  const map = Object.assign({}, BONES);
  COMBO_MODEL.nodes.forEach(n => {
    if (n.type === 'MacroNode' && n.children && n.children.length === 4 && n.lcc && n.children.every(c => BONES[c])) {
      let ax=0, ay=0, az=0;
      for (let k=0; k<4; k++) { const bp0=BONES[n.children[k]]; ax+=bp0[0]*n.lcc[k]; ay+=bp0[1]*n.lcc[k]; az+=bp0[2]*n.lcc[k]; }
      map[n.name] = [ax, ay, az];
    } else map[n.name] = [n.x, n.y, n.z];
  });
  const fP = [], fN = [];
  (COMBO_MODEL.tris || []).forEach(t => { const a=map[t.n1], b=map[t.n2], c=map[t.n3]; if (a&&b&&c) pushTri(fP, fN, a, b, c); });
  const cP = [], cN = [], elook = Object.assign({}, SKEL_EDGES);
  (COMBO_MODEL.edges || []).forEach(e => { if (e.name) elook[e.name] = [e.end1, e.end2]; });
  (COMBO_MODEL.capsules || []).forEach(cap => {
    const pair = elook[cap.edge];
    if (pair && map[pair[0]] && map[pair[1]]) addShadedCapsule(cP, cN, map[pair[0]], map[pair[1]], cap.r1, cap.r2, cap.m1, cap.m2);
  });
  gpuBuffers.comboFill = makeBuf(fP, fN); gpuBuffers.comboCaps = makeBuf(cP, cN);
}

function getBoneOffsetForOverride(ov) {
  const mapBone = {
    HELMET: 'NHead', CHEST: 'NChest', STOMACH: 'NStomach', HIP: 'NPivot',
    UPPERARM_1: 'NShoulder_1', FOREARM_1: 'NElbow_1', WEAPON_1: 'NWrist_1',
    UPPERARM_2: 'NShoulder_2', FOREARM_2: 'NElbow_2', WEAPON_2: 'NWrist_2',
    THIGH_1: 'NKnee_1', SHIN_1: 'NAnkle_1', FOOT_1: 'NToe_1',
    THIGH_2: 'NKnee_2', SHIN_2: 'NAnkle_2', FOOT_2: 'NToe_2'
  };
  const bn = BONES[ov] ? ov : mapBone[ov];
  if (bn && BONES[bn] && BASE_BONES[bn]) {
    return [BONES[bn][0]-BASE_BONES[bn][0], BONES[bn][1]-BASE_BONES[bn][1], BONES[bn][2]-BASE_BONES[bn][2]];
  }
  return null;
}

function computeAnimatedNodePos(n, idx) {
  if (!animPlaying) return [n.x, n.y, n.z];
  if (n.cloth && simClothPos && simClothPos[idx]) return simClothPos[idx];
  if (n.children && n.children.length === 4 && n.lcc && n.lcc.length === 4 && n.children.every(c => BONES[c])) {
    let ax=0, ay=0, az=0;
    for (let k=0; k<4; k++) { const bp=BONES[n.children[k]]; ax+=bp[0]*n.lcc[k]; ay+=bp[1]*n.lcc[k]; az+=bp[2]*n.lcc[k]; }
    return [ax, ay, az];
  }
  if (n.rig_override) {
    const off = getBoneOffsetForOverride(n.rig_override);
    if (off) return [n.x + off[0], n.y + off[1], n.z + off[2]];
  }
  const chestOff = [BONES.NChest[0]-BASE_BONES.NChest[0], BONES.NChest[1]-BASE_BONES.NChest[1], BONES.NChest[2]-BASE_BONES.NChest[2]];
  const hipOff = [BONES.NHip_1[0]-BASE_BONES.NHip_1[0], BONES.NHip_1[1]-BASE_BONES.NHip_1[1], BONES.NHip_1[2]-BASE_BONES.NHip_1[2]];
  const t = Math.max(0, Math.min(1, (n.y - BASE_BONES.NHip_1[1]) / 65));
  return [n.x + hipOff[0]*(1-t) + chestOff[0]*t, n.y + hipOff[1]*(1-t) + chestOff[1]*t, n.z + hipOff[2]*(1-t) + chestOff[2]*t];
}

function rebuildModelBuffers() {
  const map = Object.assign({}, BONES);
  const nodePart = {};
  const vArr = [], cvArr = [], selArr = [];
  const selSet = new Set(SELECTED_INDICES);
  let clothCount = 0;
  MODEL.nodes.forEach((n, idx) => {
    const p = computeAnimatedNodePos(n, idx);
    map[n.name] = p;
    const pt = n.part || 'Main';
    nodePart[n.name] = pt;
    if (HIDDEN_PARTS.has(pt)) return;
    if (selSet.has(idx)) selArr.push(...p);
    const isActive = (ACTIVE_PART === 'ALL' || pt === ACTIVE_PART);
    if (isActive) {
      if (n.cloth) { cvArr.push(...p); clothCount++; } else vArr.push(...p);
    } else {
      if (n.cloth) clothCount++;
    }
  });
  const fPos = [], fNor = [], fDimPos = [], fDimNor = [], wArr = [], wDimArr = [], ceArr = [];
  MODEL.tris.forEach(t => {
    const pt = nodePart[t.n1] || nodePart[t.n2] || nodePart[t.n3] || 'Main';
    if (HIDDEN_PARTS.has(pt)) return;
    const a = map[t.n1], b = map[t.n2], c = map[t.n3];
    if (!a || !b || !c) return;
    const isAct = (ACTIVE_PART === 'ALL' || pt === ACTIVE_PART);
    if (isAct) { pushTri(fPos, fNor, a, b, c); wArr.push(...a, ...b, ...b, ...c, ...c, ...a); }
    else { pushTri(fDimPos, fDimNor, a, b, c); wDimArr.push(...a, ...b, ...b, ...c, ...c, ...a); }
  });
  MODEL.edges.forEach(e => {
    const pt = nodePart[e.end1] || nodePart[e.end2] || 'Main';
    if (HIDDEN_PARTS.has(pt)) return;
    const a = map[e.end1], b = map[e.end2];
    if (a && b) ceArr.push(...a, ...b);
  });
  const edgeLookup = Object.assign({}, SKEL_EDGES);
  MODEL.edges.forEach(e => { if (e.name && e.end1 && e.end2) edgeLookup[e.name] = [e.end1, e.end2]; });
  const cPos = [], cNor = [];
  (MODEL.capsules || []).forEach(cap => {
    const pair = edgeLookup[cap.edge];
    if (pair && map[pair[0]] && map[pair[1]]) addShadedCapsule(cPos, cNor, map[pair[0]], map[pair[1]], cap.r1, cap.r2, cap.m1, cap.m2);
  });
  gpuBuffers.verts = makeBuf(vArr); gpuBuffers.clothVerts = makeBuf(cvArr); gpuBuffers.selVerts = makeBuf(selArr);
  gpuBuffers.triFill = makeBuf(fPos, fNor); gpuBuffers.triFillDim = makeBuf(fDimPos, fDimNor);
  gpuBuffers.triWire = makeBuf(wArr); gpuBuffers.triWireDim = makeBuf(wDimArr);
  gpuBuffers.customEdges = makeBuf(ceArr);
  gpuBuffers.modCaps = makeBuf(cPos, cNor);
  rebuildActiveCapsulesBuffer(map);
  const activeCapCnt = BODY_CAPS.filter(c => c.on).length;
  const bodyTag = CAPS_FROM_MODEL ? `Armor Body (${activeCapCnt})` : `Def Body (${activeCapCnt})`;
  document.getElementById('statsPill').textContent = MODEL.nodes.length
    ? `${MODEL.nodes.length} dots • ${MODEL.tris.length} tris • Active: ${ACTIVE_PART} | ${bodyTag}`
    : `${bodyTag} | Pose: ${POSE_MODE}`;
  renderGL();
}

function togglePose() {
  if (animPlaying) toggleAnim();
  const prevBones = BASE_BONES;
  POSE_MODE = (POSE_MODE === 'standing') ? 'official' : 'standing';
  BASE_BONES = (POSE_MODE === 'standing') ? STANDING_BONES : OFFICIAL_BONES;
  BONES = {}; Object.keys(BASE_BONES).forEach(k => { BONES[k] = [...BASE_BONES[k]]; });
  document.getElementById('btnPose').textContent = POSE_MODE === 'standing' ? 'Pose: Standing' : 'Pose: SF2 Official';
  XF_BASE = null; resetXfSlidersUI();
  if (MODEL.nodes.length) {
    MODEL.nodes.forEach(n => {
      if (n.type === 'MacroNode' && n.children && n.children.length === 4 && n.lcc && n.lcc.length === 4 && n.children.every(c => BONES[c])) {
        let ax=0, ay=0, az=0;
        for (let k=0; k<4; k++) { const bp=BONES[n.children[k]]; ax+=bp[0]*n.lcc[k]; ay+=bp[1]*n.lcc[k]; az+=bp[2]*n.lcc[k]; }
        n.x = ax; n.y = ay; n.z = az;
      } else {
        const mapped = remapPointBetweenPoses([n.x, n.y, n.z], prevBones, BASE_BONES, n.rig_override || '');
        n.x = mapped[0]; n.y = mapped[1]; n.z = mapped[2];
      }
    });
  }
  buildDefaultCharacterBuffers(); rebuildModelBuffers(); fitCamera();
}
function clearCustomModel() {
  MODEL = { nodes: [], edges: [], tris: [], capsules: [] };
  ORIG_MODEL_CAPS = null; HIDDEN_PARTS = new Set(); FLAG_CONFIGS = {}; if (typeof KASA_CONFIGS !== 'undefined') KASA_CONFIGS = {}; if (typeof CC_CONFIGS !== 'undefined') { CC_CONFIGS = {}; refreshCustomCapDropdown(); } if (typeof HP_CONFIGS !== 'undefined') HP_CONFIGS = {}; if (typeof BW_CONFIGS !== 'undefined') BW_CONFIGS = {}; if (document.getElementById('lyDefHead')) { document.getElementById('lyDefHead').checked = true; syncHeadToggleBtn(); }
  UNDO_STACK = []; SELECTED_INDICES = []; ACTIVE_PART = 'ALL'; XF_BASE = null; resetXfSlidersUI();
  initBodyCapsulesFromDefault();
  buildDefaultCharacterBuffers();
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus('Cleared custom model — Default SF2 Body (82 caps) restored!');
}

function project3D(p) {
  if (!lastMVP) return null;
  const x = p[0], y = p[1], z = p[2], m = lastMVP;
  const cx = m[0]*x+m[4]*y+m[8]*z+m[12], cy = m[1]*x+m[5]*y+m[9]*z+m[13], cw = m[3]*x+m[7]*y+m[11]*z+m[15];
  if (cw <= 0.001) return null;
  return { sx: (cx/cw*0.5 + 0.5)*labelCanvas.width, sy: (-cy/cw*0.5 + 0.5)*labelCanvas.height, w: cw };
}

function drawOverlay() {
  lctx.clearRect(0, 0, labelCanvas.width, labelCanvas.height);
  if (document.getElementById('lyLabels').checked) {
    const show = ['NTop','NNeck','NChest','NStomach','NHip_1','NHip_2','NShoulder_1','NShoulder_2','NElbow_1','NElbow_2','NWrist_1','NWrist_2','NKnee_1','NKnee_2','NAnkle_1','NAnkle_2'];
    lctx.font = 'bold 10px sans-serif';
    show.forEach(nm => {
      const p = BONES[nm]; if (!p) return;
      const sp = project3D(p); if (!sp) return;
      lctx.fillStyle = 'rgba(9,13,22,0.72)';
      lctx.fillRect(sp.sx + 5, sp.sy - 8, lctx.measureText(nm).width + 6, 14);
      lctx.fillStyle = '#fbbf24'; lctx.fillText(nm, sp.sx + 8, sp.sy + 2);
    });
  }
  // v16: Visual Connection Inspector + Pick-Order Numbered Chain (1 -> 2 -> 3 -> 4)
  if (SELECTED_INDICES.length > 0) {
    const posCache = {};
    const nameToIdx = {};
    MODEL.nodes.forEach((nd, i) => { nameToIdx[nd.name] = i; });
    const getScreenPt = (nm) => {
      if (posCache[nm] !== undefined) return posCache[nm];
      const idx = nameToIdx[nm];
      let p3 = null;
      if (idx !== undefined) p3 = computeAnimatedNodePos(MODEL.nodes[idx], idx);
      else if (BONES[nm]) p3 = BONES[nm];
      const sp = p3 ? project3D(p3) : null;
      posCache[nm] = sp;
      return sp;
    };
    const selNames = new Set(SELECTED_INDICES.map(i => MODEL.nodes[i]?.name).filter(Boolean));
    const drawnPairs = new Set();
    const neighborNames = new Set();

    lctx.save();
    lctx.strokeStyle = '#34d399';
    lctx.lineWidth = 2.8;
    MODEL.edges.forEach(e => {
      if (!selNames.has(e.end1) && !selNames.has(e.end2)) return;
      const pk = e.end1 < e.end2 ? e.end1 + '|' + e.end2 : e.end2 + '|' + e.end1;
      drawnPairs.add(pk);
      const p1 = getScreenPt(e.end1), p2 = getScreenPt(e.end2);
      if (p1 && p2) {
        lctx.beginPath(); lctx.moveTo(p1.sx, p1.sy); lctx.lineTo(p2.sx, p2.sy); lctx.stroke();
        if (!selNames.has(e.end1)) neighborNames.add(e.end1);
        if (!selNames.has(e.end2)) neighborNames.add(e.end2);
      }
    });

    lctx.strokeStyle = 'rgba(56, 189, 248, 0.90)';
    lctx.lineWidth = 2.0;
    MODEL.tris.forEach(t => {
      const pairs = [[t.n1, t.n2], [t.n2, t.n3], [t.n3, t.n1]];
      pairs.forEach(([a, b]) => {
        if (!selNames.has(a) && !selNames.has(b)) return;
        const pk = a < b ? a + '|' + b : b + '|' + a;
        if (drawnPairs.has(pk)) return;
        drawnPairs.add(pk);
        const p1 = getScreenPt(a), p2 = getScreenPt(b);
        if (p1 && p2) {
          lctx.beginPath(); lctx.moveTo(p1.sx, p1.sy); lctx.lineTo(p2.sx, p2.sy); lctx.stroke();
          if (!selNames.has(a)) neighborNames.add(a);
          if (!selNames.has(b)) neighborNames.add(b);
        }
      });
    });

    lctx.strokeStyle = '#34d399';
    lctx.lineWidth = 1.8;
    neighborNames.forEach(nm => {
      const sp = getScreenPt(nm);
      if (sp) { lctx.beginPath(); lctx.arc(sp.sx, sp.sy, 5.2, 0, Math.PI * 2); lctx.stroke(); }
    });

    const pickedPts = [];
    SELECTED_INDICES.forEach((idx, order) => {
      const sn = MODEL.nodes[idx]; if (!sn) return;
      const sp = project3D(computeAnimatedNodePos(sn, idx));
      if (sp) pickedPts.push({ sp, order, idx });
    });
    if (pickedPts.length >= 2) {
      lctx.strokeStyle = '#facc15';
      lctx.lineWidth = 2.6;
      lctx.setLineDash([6, 4]);
      lctx.beginPath();
      lctx.moveTo(pickedPts[0].sp.sx, pickedPts[0].sp.sy);
      for (let i = 1; i < pickedPts.length; i++) lctx.lineTo(pickedPts[i].sp.sx, pickedPts[i].sp.sy);
      lctx.stroke();
      lctx.setLineDash([]);
    }

    lctx.font = 'bold 10px sans-serif';
    lctx.textAlign = 'center';
    lctx.textBaseline = 'middle';
    pickedPts.forEach(({ sp, order }) => {
      const col = order === 0 ? '#facc15' : '#f472b6';
      lctx.strokeStyle = col; lctx.lineWidth = 2.6;
      lctx.beginPath(); lctx.arc(sp.sx, sp.sy, 9.0, 0, Math.PI * 2); lctx.stroke();
      const bx = sp.sx + 11, by = sp.sy - 11;
      lctx.fillStyle = col;
      lctx.beginPath(); lctx.arc(bx, by, 7.5, 0, Math.PI * 2); lctx.fill();
      lctx.fillStyle = '#090d16';
      lctx.fillText(String(order + 1), bx, by + 0.5);
    });
    lctx.restore();
  }
  if (HOVER_PT && (CURRENT_TOOL === 'grab' || CURRENT_TOOL === 'cut' || CURRENT_TOOL === 'cloth' || CURRENT_TOOL === 'erase')) {
    const radPx = (parseFloat(document.getElementById('brushRad').value) || 20) * (CURRENT_TOOL === 'grab' ? 1.8 : 1.4);
    lctx.strokeStyle = CURRENT_TOOL === 'grab' ? 'rgba(56,189,248,0.85)' : (CURRENT_TOOL === 'cloth' ? 'rgba(16,185,129,0.85)' : 'rgba(239,68,68,0.85)');
    lctx.lineWidth = 2; lctx.setLineDash([4, 3]);
    lctx.beginPath(); lctx.arc(HOVER_PT[0], HOVER_PT[1], radPx, 0, Math.PI * 2); lctx.stroke(); lctx.setLineDash([]);
  }
}

function mulMat4(a, b) {
  const out = new Float32Array(16);
  for (let c=0; c<4; c++) for (let r=0; r<4; r++) out[c*4+r] = a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];
  return out;
}
function perspective(fov, aspect, near, far) {
  const f = 1.0/Math.tan(fov/2), nf = 1/(near-far);
  return new Float32Array([f/aspect,0,0,0, 0,f,0,0, 0,0,(far+near)*nf,-1, 0,0,(2*far*near)*nf,0]);
}
function lookAt(eye, target) {
  let zx=eye[0]-target[0], zy=eye[1]-target[1], zz=eye[2]-target[2], zl=Math.hypot(zx,zy,zz)||1; zx/=zl; zy/=zl; zz/=zl;
  let xx=zz, xy=0, xz=-zx, xl=Math.hypot(xx,xy,xz)||1; xx/=xl; xy/=xl; xz/=xl;
  let yx=zy*xz-zz*xy, yy=zz*xx-zx*xz, yz=zx*xy-zy*xx;
  return new Float32Array([xx,yx,zx,0, xy,yy,zy,0, xz,yz,zz,0, -(xx*eye[0]+xy*eye[1]+xz*eye[2]), -(yx*eye[0]+yy*eye[1]+yz*eye[2]), -(zx*eye[0]+zy*eye[1]+zz*eye[2]), 1]);
}
function drawBuf(bObj, mode, color, ptSize = 4.0, lit = false) {
  if (!bObj || !bObj.count) return;
  const locP = gl.getAttribLocation(prog, 'aPos'), locN = gl.getAttribLocation(prog, 'aNor');
  gl.bindBuffer(gl.ARRAY_BUFFER, bObj.buf); gl.enableVertexAttribArray(locP); gl.vertexAttribPointer(locP, 3, gl.FLOAT, false, 0, 0);
  if (lit && bObj.nbuf && locN >= 0) {
    gl.bindBuffer(gl.ARRAY_BUFFER, bObj.nbuf); gl.enableVertexAttribArray(locN); gl.vertexAttribPointer(locN, 3, gl.FLOAT, false, 0, 0); gl.uniform1f(uLit, 1.0);
  } else {
    if (locN >= 0) { gl.disableVertexAttribArray(locN); gl.vertexAttrib3f(locN, 0, 1, 0); } gl.uniform1f(uLit, 0.0);
  }
  gl.uniform4fv(uColor, color); gl.uniform1f(uPointSize, ptSize); gl.drawArrays(mode, 0, bObj.count);
}

function renderGL() {
  if (!gl) return;
  gl.clearColor(0.035, 0.05, 0.09, 1.0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const aspect = (canvas.width || 1) / (canvas.height || 1);
  const proj = perspective(Math.PI / 4, aspect, 1.0, 4000.0);
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch), cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw);
  const eye = [cam.tx + cam.dist*cp*sy, cam.ty + cam.dist*sp, cam.tz + cam.dist*cp*cy];
  lastMVP = mulMat4(proj, lookAt(eye, [cam.tx, cam.ty, cam.tz]));
  gl.uniformMatrix4fv(uMVP, false, lastMVP);

  if (document.getElementById('lyGrid').checked) drawBuf(gpuBuffers.grid, gl.LINES, [0.22, 0.28, 0.42, 0.35]);
  const hasCustomCaps = gpuBuffers.modCaps && gpuBuffers.modCaps.count > 0;
  if (document.getElementById('mergeDefBodyChk').checked) {
    // Loaded Armor Body renders in BLUE (default orange body disappears!); Default SF2 Dummy renders in ORANGE!
    const bodyCol = CAPS_FROM_MODEL ? [0.35, 0.72, 1.0, 0.92] : [0.92, 0.58, 0.16, 0.94];
    drawBuf(gpuBuffers.defBodyCaps, gl.TRIANGLES, bodyCol, 4.0, true);
    drawBuf(gpuBuffers.selBodyCap, gl.TRIANGLES, [1.0, 0.92, 0.25, 0.98], 4.0, true);
  }
  if (document.getElementById('mergeDefPantsChk').checked && POSE_MODE === 'official') drawBuf(gpuBuffers.defBodyTris, gl.TRIANGLES, [0.68, 0.72, 0.78, 0.92], 4.0, true);
  if (document.getElementById('lyDefHead').checked) {
    drawBuf(gpuBuffers.defHeadCaps, gl.TRIANGLES, [0.92, 0.58, 0.16, 0.94], 4.0, true);
    drawBuf(gpuBuffers.defHeadTris, gl.TRIANGLES, [0.88, 0.62, 0.26, 0.95], 4.0, true);
  }
  if (document.getElementById('lyCombo').checked) {
    if (gpuBuffers.comboCaps) drawBuf(gpuBuffers.comboCaps, gl.TRIANGLES, [0.18, 0.85, 0.62, 0.86], 4.0, true);
    if (gpuBuffers.comboFill) drawBuf(gpuBuffers.comboFill, gl.TRIANGLES, [0.18, 0.88, 0.65, 0.88], 4.0, true);
  }
  if (hasCustomCaps) drawBuf(gpuBuffers.modCaps, gl.TRIANGLES, [0.68, 0.45, 1.0, 0.94], 4.0, true);
  if (document.getElementById('lyFill').checked) {
    drawBuf(gpuBuffers.triFillDim, gl.TRIANGLES, [0.20, 0.36, 0.64, 0.68], 4.0, true);
    drawBuf(gpuBuffers.triFill, gl.TRIANGLES, [0.25, 0.82, 1.0, 0.94], 4.0, true);
  }
  if (document.getElementById('lyWire').checked) {
    drawBuf(gpuBuffers.triWireDim, gl.LINES, [0.55, 0.68, 0.88, 0.18]);
    drawBuf(gpuBuffers.triWire, gl.LINES, [0.88, 0.96, 1.0, 0.42]);
    drawBuf(gpuBuffers.customEdges, gl.LINES, [0.15, 0.95, 0.55, 0.75]);
  }
  if (document.getElementById('lySkel').checked) {
    drawBuf(gpuBuffers.skel, gl.LINES, [1.0, 0.85, 0.25, 0.85]);
    drawBuf(gpuBuffers.skelPts, gl.POINTS, [1.0, 0.95, 0.4, 1.0], 5.5);
  }
  if (document.getElementById('lyVerts').checked) {
    drawBuf(gpuBuffers.verts, gl.POINTS, [0.95, 0.97, 1.0, 0.9], 4.0);
    drawBuf(gpuBuffers.clothVerts, gl.POINTS, [0.1, 0.98, 0.55, 1.0], 6.5);
    drawBuf(gpuBuffers.selVerts, gl.POINTS, [1.0, 0.85, 0.1, 1.0], 11.5);
  }
  drawOverlay();
}

function panCameraByPixels(dx, dy) {
  const scale = cam.dist * 0.0020, rx = Math.cos(cam.yaw), rz = -Math.sin(cam.yaw);
  cam.tx -= dx*rx*scale; cam.tz -= dx*rz*scale; cam.ty += dy*scale;
}

// ========== POINTER EVENTS (INCLUDES 3D CAPSULE PICKING!) ==========
let dragging = false, dotDragging = false, lastX = 0, lastY = 0, pinchDist = 0, twoFingerMid = null, grabIndices = [];
function getCanvasXY(e) { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
function ptSegDist2D(px, py, x1, y1, x2, y2) {
  const dx = x2-x1, dy = y2-y1, l2 = dx*dx + dy*dy;
  const t = l2 > 1e-4 ? Math.max(0, Math.min(1, ((px-x1)*dx + (py-y1)*dy) / l2)) : 0;
  return Math.hypot(px - (x1 + t*dx), py - (y1 + t*dy));
}

let softDragWeights = [];
canvas.addEventListener('pointerdown', e => {
  dragging = true; dotDragging = false; softDragWeights = []; [lastX, lastY] = getCanvasXY(e); HOVER_PT = [lastX, lastY];
  if (CURRENT_TOOL === 'pickpart' && MODEL.nodes.length) {
    let bestPart = null, bestD = 42;
    MODEL.nodes.forEach(n => {
      const pt = n.part || 'Main';
      if (HIDDEN_PARTS.has(pt)) return;
      const sp = project3D([n.x, n.y, n.z]); if (!sp) return;
      const d = Math.hypot(sp.sx - lastX, sp.sy - lastY);
      if (d < bestD) { bestD = d; bestPart = pt; }
    });
    if (bestPart) {
      selectPartByName(bestPart);
    } else {
      setStatus('Kisi flag/part ke paas tap karein — ya upar Parts Strip se chunein.');
    }
    return;
  }
  if (CURRENT_TOOL === 'posebone') {
    const bName = pickNearestBone2D(lastX, lastY, 40);
    if (bName) {
      DRAG_BONE_NAME = bName;
      const pill = document.getElementById('poseBonePill');
      if (pill) pill.textContent = 'Bone: ' + bName;
      setStatus(`Dragging Bone: ${bName} — hilakar armor/cloth test karein (Reset Pose se wapas aayega).`);
    } else {
      DRAG_BONE_NAME = null;
      setStatus('Kisi bhi yellow bone dot par tap karke drag karein!');
    }
    return;
  }
  if (CURRENT_TOOL === 'snapbone') {
    const bName = pickNearestBone2D(lastX, lastY, 44);
    if (bName) {
      snapSelectedToBone(bName);
    } else {
      setStatus('Snap karne ke liye 3D mein kisi yellow bone (e.g. NChest, NElbow_1, NNeck) par tap karein!');
    }
    return;
  }
  if (CURRENT_TOOL === 'pickcap' && BODY_CAPS.length) {
    const bp = getBodyPartsState();
    const nMap = buildCurrentNodeMap();
    const eLook = buildCurrentEdgeLookup();
    let bestI = -1, bestD = 32;
    BODY_CAPS.forEach((c, i) => {
      if (!c.on || !bp[classifyCapJS(c.edge)]) return;
      const pair = eLook[c.edge]; if (!pair || !nMap[pair[0]] || !nMap[pair[1]]) return;
      const e1 = nMap[pair[0]], e2 = nMap[pair[1]];
      const t0 = Math.max(0, Math.min(0.98, c.m1)), t1 = Math.max(t0+0.02, Math.min(1, 1 - c.m2));
      const p1 = [e1[0]+(e2[0]-e1[0])*t0, e1[1]+(e2[1]-e1[1])*t0, e1[2]+(e2[2]-e1[2])*t0];
      const p2 = [e1[0]+(e2[0]-e1[0])*t1, e1[1]+(e2[1]-e1[1])*t1, e1[2]+(e2[2]-e1[2])*t1];
      const s1 = project3D(p1), s2 = project3D(p2);
      if (!s1 || !s2) return;
      const d = ptSegDist2D(lastX, lastY, s1.sx, s1.sy, s2.sx, s2.sy);
      if (d < bestD) { bestD = d; bestI = i; }
    });
    if (bestI !== -1) {
      document.getElementById('capGroupFilter').value = 'ALL';
      SELECTED_CAP_IDX = bestI;
      refreshCapsuleDropdown(); syncSelectedCapUI(); buildDefaultCharacterBuffers(); renderGL();
      setStatus(`Picked Capsule: ${BODY_CAPS[bestI].name} (${BODY_CAPS[bestI].edge}) — Tab 4 mein R1/R2 ya Trim adjust karein!`);
    }
    return;
  }
  if (CURRENT_TOOL === 'select' && MODEL.nodes.length) {
    let bestI = -1, bestD = 38;
    MODEL.nodes.forEach((n, i) => {
      const pt = n.part || 'Main';
      if (HIDDEN_PARTS.has(pt)) return;
      if (ACTIVE_PART !== 'ALL' && pt !== ACTIVE_PART) return;
      const sp = project3D([n.x, n.y, n.z]); if (!sp) return;
      const d = Math.hypot(sp.sx - lastX, sp.sy - lastY);
      if (d < bestD) { bestD = d; bestI = i; }
    });
    if (bestI !== -1) {
      if (document.getElementById('multiPickChk').checked) {
        const pos = SELECTED_INDICES.indexOf(bestI);
        if (pos !== -1) SELECTED_INDICES.splice(pos, 1); else SELECTED_INDICES.push(bestI);
      } else {
        SELECTED_INDICES = [bestI]; pushUndo(); XF_BASE = null; resetXfSlidersUI(); dotDragging = true;
        if (document.getElementById('softDotDragChk')?.checked) {
          const rad3d = (parseFloat(document.getElementById('brushRad').value) || 20) * 0.9;
          const sn = MODEL.nodes[bestI], sPart = sn.part || 'Main';
          MODEL.nodes.forEach((cand, j) => {
            if (j === bestI || (cand.part || 'Main') !== sPart) return;
            const d3 = Math.hypot(cand.x - sn.x, cand.y - sn.y, cand.z - sn.z);
            if (d3 < rad3d) {
              const w = Math.cos((d3 / rad3d) * Math.PI * 0.5);
              softDragWeights.push([j, w * w]);
            }
          });
        }
      }
      rebuildModelBuffers(); refreshSelectedNodeUI();
    }
    return;
  }
  if (CURRENT_TOOL === 'grab' && MODEL.nodes.length) {
    pushUndo(); XF_BASE = null; resetXfSlidersUI();
    const radPx = (parseFloat(document.getElementById('brushRad').value) || 20) * 1.8;
    const mirror = document.getElementById('mirrorX').checked, cx = BASE_BONES.NChest[0];
    grabIndices = []; const hitSet = new Set();
    MODEL.nodes.forEach((n, i) => {
      if (ACTIVE_PART !== 'ALL' && (n.part || 'Main') !== ACTIVE_PART) return;
      const sp = project3D([n.x, n.y, n.z]); if (!sp) return;
      const d = Math.hypot(sp.sx - lastX, sp.sy - lastY);
      if (d <= radPx) { const w = Math.cos((d/radPx)*Math.PI*0.5); grabIndices.push([i, w*w, 1]); hitSet.add(i); }
    });
    if (mirror && grabIndices.length) {
      grabIndices.slice().forEach(([idx, w]) => {
        const sn = MODEL.nodes[idx], mx = 2*cx - sn.x;
        let bestM = -1, bestD = 6.0;
        MODEL.nodes.forEach((cand, j) => { if (hitSet.has(j)) return; const md = Math.hypot(cand.x-mx, cand.y-sn.y, cand.z-sn.z); if (md < bestD) { bestD = md; bestM = j; } });
        if (bestM !== -1) { hitSet.add(bestM); grabIndices.push([bestM, w, -1]); }
      });
    }
  } else if (CURRENT_TOOL === 'cut' && MODEL.nodes.length) { pushUndo(); XF_BASE = null; resetXfSlidersUI(); cutPartsAt(lastX, lastY); }
  else if ((CURRENT_TOOL === 'cloth' || CURRENT_TOOL === 'erase') && MODEL.nodes.length) { pushUndo(); paintClothAt(lastX, lastY, CURRENT_TOOL === 'cloth'); }
  drawOverlay();
});

function cutPartsAt(mx, my) {
  if (!MODEL.nodes.length) return;
  const radPx = (parseFloat(document.getElementById('brushRad').value) || 20) * 1.4;
  const mirror = document.getElementById('mirrorX').checked, cx = BASE_BONES.NChest[0], delSet = new Set();
  MODEL.nodes.forEach(n => {
    if (ACTIVE_PART !== 'ALL' && (n.part || 'Main') !== ACTIVE_PART) return;
    const sp = project3D([n.x, n.y, n.z]); if (!sp) return;
    if (Math.hypot(sp.sx - mx, sp.sy - my) <= radPx) {
      delSet.add(n.name);
      if (mirror) { const tx = 2*cx - n.x; MODEL.nodes.forEach(mn => { if (Math.hypot(mn.x-tx, mn.y-n.y, mn.z-n.z) < 6.0) delSet.add(mn.name); }); }
    }
  });
  if (!delSet.size) return;
  MODEL.nodes = MODEL.nodes.filter(n => !delSet.has(n.name));
  MODEL.tris = MODEL.tris.filter(t => !delSet.has(t.n1) && !delSet.has(t.n2) && !delSet.has(t.n3));
  MODEL.edges = MODEL.edges.filter(e => !delSet.has(e.end1) && !delSet.has(e.end2));
  SELECTED_INDICES = []; refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
}
function paintClothAt(mx, my, flag) {
  const radPx = (parseFloat(document.getElementById('brushRad').value) || 20) * 1.4;
  const mirror = document.getElementById('mirrorX').checked, cx = BASE_BONES.NChest[0];
  const defM = parseFloat(document.getElementById('clMass').value) || 0.08, defA = parseFloat(document.getElementById('clAtten').value) || 0.35;
  let changed = false;
  MODEL.nodes.forEach(n => {
    if (ACTIVE_PART !== 'ALL' && (n.part || 'Main') !== ACTIVE_PART) return;
    const sp = project3D([n.x, n.y, n.z]); if (!sp) return;
    if (Math.hypot(sp.sx - mx, sp.sy - my) <= radPx) {
      if (n.cloth !== flag) { n.cloth = flag; if (flag) { n.mass = defM; n.attenuation = defA; } changed = true; }
      if (mirror) { const tx = 2*cx - n.x; MODEL.nodes.forEach(mn => { if (Math.hypot(mn.x-tx, mn.y-n.y, mn.z-n.z) < 5.0 && mn.cloth !== flag) { mn.cloth = flag; if (flag) { mn.mass = defM; mn.attenuation = defA; } changed = true; } }); }
    }
  });
  if (changed) { rebuildModelBuffers(); refreshSelectedNodeUI(); }
}

window.addEventListener('pointerup', () => { dragging = false; dotDragging = false; grabIndices = []; HOVER_PT = null; drawOverlay(); });
window.addEventListener('pointermove', e => {
  const [mx, my] = getCanvasXY(e); HOVER_PT = [mx, my];
  if (!dragging) { drawOverlay(); return; }
  const dx = mx - lastX, dy = my - lastY; lastX = mx; lastY = my;
  if (CURRENT_TOOL === 'orbit' || CURRENT_TOOL === 'pickcap' || CURRENT_TOOL === 'pickpart') { cam.yaw -= dx*0.008; cam.pitch = Math.max(-1.45, Math.min(1.45, cam.pitch + dy*0.008)); renderGL(); }
  else if (CURRENT_TOOL === 'pan') { panCameraByPixels(dx, dy); renderGL(); }
  else if (CURRENT_TOOL === 'posebone' && DRAG_BONE_NAME) {
    dragBoneHierarchy(DRAG_BONE_NAME, dx, dy);
  }
  else if (CURRENT_TOOL === 'select' && dotDragging && SELECTED_INDICES.length === 1) {
    if (LOCKED_PARTS.has(MODEL.nodes[SELECTED_INDICES[0]]?.part || 'Main')) {
      setStatus('Ye part LOCKED hai — unlock karne ke liye 🔒 button dabayein.');
      return;
    }
    const idx = SELECTED_INDICES[0], n = MODEL.nodes[idx], lock = document.getElementById('axisLock').value;
    const scale = cam.dist * 0.0020, rx = Math.cos(cam.yaw), rz = -Math.sin(cam.yaw);
    let wx = dx*rx*scale, wy = -dy*scale, wz = dx*rz*scale;
    if (lock==='x'){wy=0;wz=0;wx=dx*scale;} else if(lock==='y'){wx=0;wz=0;} else if(lock==='z'){wx=0;wy=0;wz=dx*scale;}
    const oldX = n.x, oldY = n.y, oldZ = n.z; n.x += wx; n.y += wy; n.z += wz; n.children = []; n.lcc = [];
    softDragWeights.forEach(([si, sw]) => {
      const sn = MODEL.nodes[si]; if (!sn) return;
      sn.x += wx*sw; sn.y += wy*sw; sn.z += wz*sw; sn.children = []; sn.lcc = [];
    });
    if (document.getElementById('mirrorX').checked) {
      const cx = BASE_BONES.NChest[0], tx = 2*cx - oldX;
      MODEL.nodes.forEach((mn, j) => { if (j !== idx && Math.hypot(mn.x-tx, mn.y-oldY, mn.z-oldZ) < 3.5) { mn.x -= wx; mn.y += wy; mn.z += wz; mn.children = []; mn.lcc = []; } });
    }
    rebuildModelBuffers(); refreshSelectedNodeUI();
  } else if (CURRENT_TOOL === 'grab' && grabIndices.length) {
    const str = (parseFloat(document.getElementById('brushStr').value)||55)/100, lock = document.getElementById('axisLock').value;
    const scale = cam.dist*0.0022*str, rx = Math.cos(cam.yaw), rz = -Math.sin(cam.yaw);
    let wx = dx*rx*scale, wy = -dy*scale, wz = dx*rz*scale;
    if (lock==='x'){wy=0;wz=0;wx=dx*scale;} else if(lock==='y'){wx=0;wz=0;} else if(lock==='z'){wx=0;wy=0;wz=dx*scale;}
    grabIndices.forEach(([idx, w, xs]) => { const n = MODEL.nodes[idx]; n.x+=wx*w*xs; n.y+=wy*w; n.z+=wz*w; n.children=[]; n.lcc=[]; });
    rebuildModelBuffers(); refreshSelectedNodeUI();
  } else if (CURRENT_TOOL === 'cut') cutPartsAt(mx, my);
  else if (CURRENT_TOOL === 'cloth' || CURRENT_TOOL === 'erase') paintClothAt(mx, my, CURRENT_TOOL === 'cloth');
});

canvas.addEventListener('wheel', e => { e.preventDefault(); cam.dist = Math.max(25, Math.min(1800, cam.dist*(e.deltaY>0?1.12:0.88))); renderGL(); }, { passive: false });
canvas.addEventListener('touchstart', e => {
  if (e.touches.length === 2) {
    dragging = false; dotDragging = false; grabIndices = [];
    const r = canvas.getBoundingClientRect();
    const x0 = e.touches[0].clientX-r.left, y0 = e.touches[0].clientY-r.top, x1 = e.touches[1].clientX-r.left, y1 = e.touches[1].clientY-r.top;
    pinchDist = Math.hypot(x0-x1, y0-y1); twoFingerMid = [(x0+x1)*0.5, (y0+y1)*0.5];
  }
}, { passive: true });
canvas.addEventListener('touchmove', e => {
  if (e.touches.length === 2) {
    const r = canvas.getBoundingClientRect();
    const x0 = e.touches[0].clientX-r.left, y0 = e.touches[0].clientY-r.top, x1 = e.touches[1].clientX-r.left, y1 = e.touches[1].clientY-r.top;
    const d = Math.hypot(x0-x1, y0-y1), mid = [(x0+x1)*0.5, (y0+y1)*0.5];
    if (pinchDist > 0) cam.dist = Math.max(25, Math.min(1800, cam.dist*(pinchDist/d)));
    if (twoFingerMid) panCameraByPixels(mid[0]-twoFingerMid[0], mid[1]-twoFingerMid[1]);
    pinchDist = d; twoFingerMid = mid; renderGL();
  }
}, { passive: true });

// ========== DOT ACTIONS & SCRATCH BUILDER ==========
function clearDotSelection() { SELECTED_INDICES = []; rebuildModelBuffers(); refreshSelectedNodeUI(); }
function stepSelectedNode(dir) { if (!MODEL.nodes.length) return; const cur = SELECTED_INDICES.length ? SELECTED_INDICES[0] : -1; SELECTED_INDICES = [(cur + dir + MODEL.nodes.length) % MODEL.nodes.length]; rebuildModelBuffers(); refreshSelectedNodeUI(); }
function buildDotConnectionBadgeHTML(dotName) {
  const edgePeers = new Set(), triPeers = new Set();
  let triCnt = 0;
  MODEL.edges.forEach(e => {
    if (e.end1 === dotName) edgePeers.add(e.end2);
    else if (e.end2 === dotName) edgePeers.add(e.end1);
  });
  MODEL.tris.forEach(t => {
    if (t.n1 === dotName || t.n2 === dotName || t.n3 === dotName) {
      triCnt++;
      [t.n1, t.n2, t.n3].forEach(x => { if (x !== dotName) triPeers.add(x); });
    }
  });
  const allPeers = Array.from(new Set([...edgePeers, ...triPeers]));
  if (!allPeers.length) {
    return `<div style="font-size:11px; color:#fca5a5; background:#1f1218; border:1px solid #7f1d1d; padding:4px 8px; border-radius:6px; margin-bottom:6px;">⚠ Connected: 0 (Abhi kisi dot se juda nahi hai — Multi-Pick se dusra dot chunkar Connect Chain dabayein)</div>`;
  }
  const preview = allPeers.slice(0, 5).map(escapeAttr).join(', ') + (allPeers.length > 5 ? ` +${allPeers.length - 5} more` : '');
  return `<div style="font-size:11px; color:#34d399; background:#0d1f1a; border:1px solid #14532d; padding:4px 8px; border-radius:6px; margin-bottom:6px;">✓ Connected: <b>${edgePeers.size}</b> Edges, <b>${triCnt}</b> Faces → <span style="color:#bae6fd;">${preview}</span></div>`;
}

function connectSelectedDots() {
  if (SELECTED_INDICES.length < 2) return setStatus('Multi-Pick se 2, 3 ya 4+ dots order mein select karein!');
  pushUndo();
  const existing = new Set(MODEL.edges.map(e => e.end1 < e.end2 ? e.end1 + '|' + e.end2 : e.end2 + '|' + e.end1));
  let added = 0;
  for (let i = 0; i < SELECTED_INDICES.length - 1; i++) {
    const a = MODEL.nodes[SELECTED_INDICES[i]].name, b = MODEL.nodes[SELECTED_INDICES[i+1]].name;
    if (a === b) continue;
    const pk = a < b ? a + '|' + b : b + '|' + a;
    if (!existing.has(pk)) {
      MODEL.edges.push({ name: `LinkEdge-${MODEL.edges.length+1}`, end1: a, end2: b, collisible: false });
      existing.add(pk);
      added++;
    }
  }
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(added ? `Connected ${added} new edge(s) in order (1→${SELECTED_INDICES.length})! Green lines dekhein.` : 'Ye dots pehle se aapas mein jude hue hain!');
}

function disconnectSelectedDots() {
  if (SELECTED_INDICES.length < 2) return setStatus('Unlink karne ke liye 2+ jude hue dots select karein!');
  pushUndo();
  const selSet = new Set(SELECTED_INDICES.map(i => MODEL.nodes[i]?.name).filter(Boolean));
  const before = MODEL.edges.length;
  MODEL.edges = MODEL.edges.filter(e => !(selSet.has(e.end1) && selSet.has(e.end2)));
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Removed ${before - MODEL.edges.length} link edge(s) between selected dots.`);
}

function makeTriangleFromDots() {
  if (SELECTED_INDICES.length !== 3 && SELECTED_INDICES.length !== 4) {
    return setStatus('Multi-Pick se 3 dots (Triangle) ya 4 dots (Quad Face) select karein!');
  }
  pushUndo();
  const names = SELECTED_INDICES.map(i => MODEL.nodes[i].name);
  if (names.length === 3) {
    MODEL.tris.push({ name: `CustomTri-${MODEL.tris.length+1}`, n1: names[0], n2: names[1], n3: names[2] });
    setStatus('Created 1 Triangle Face (1-2-3)!');
  } else {
    MODEL.tris.push(
      { name: `CustomTri-${MODEL.tris.length+1}`, n1: names[0], n2: names[1], n3: names[2] },
      { name: `CustomTri-${MODEL.tris.length+2}`, n1: names[0], n2: names[2], n3: names[3] }
    );
    setStatus('Created Quad Face (2 Triangles: 1-2-3 & 1-3-4)!');
  }
  rebuildModelBuffers(); refreshSelectedNodeUI();
}

function addFreeDot() {
  pushUndo();
  let x = BASE_BONES.NChest[0], y = BASE_BONES.NChest[1] + 8, z = BASE_BONES.NChest[2] + 16;
  let partName = (ACTIVE_PART && ACTIVE_PART !== 'ALL') ? ACTIVE_PART : 'CustomDots';
  let rigOv = 'CHEST';
  let connectFrom = null;
  if (SELECTED_INDICES.length > 0 && MODEL.nodes[SELECTED_INDICES[SELECTED_INDICES.length - 1]]) {
    const base = MODEL.nodes[SELECTED_INDICES[SELECTED_INDICES.length - 1]];
    x = base.x; y = base.y - 10; z = base.z + 6;
    partName = base.part || partName;
    rigOv = base.rig_override || rigOv;
    connectFrom = base.name;
  }
  const pref = document.getElementById('nodePrefix').value.trim() || 'kl';
  const nm = `${pref}Dot_${MODEL.nodes.length + 1}`;
  const newIdx = MODEL.nodes.length;
  MODEL.nodes.push({
    name: nm, type: 'MacroNode', x, y, z, mass: 1.0, fixed: false, cloth: false,
    attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: rigOv
  });
  if (connectFrom) {
    SELECTED_INDICES = [SELECTED_INDICES[SELECTED_INDICES.length - 1], newIdx];
  } else {
    SELECTED_INDICES = [newIdx];
  }
  ACTIVE_PART = partName;
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Added Free Dot "${nm}"! Move se position set karein aur Connect Chain dabayein.`);
}

function connectWithPhysicsRope() {
  if (SELECTED_INDICES.length !== 2) return setStatus('Multi-Pick se exactly 2 dots select karein (1: Anchor / Pole, 2: Hanging Matka / Prop)!');
  pushUndo();
  const aNode = MODEL.nodes[SELECTED_INDICES[0]], bNode = MODEL.nodes[SELECTED_INDICES[1]];
  const segs = 3;
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'Rp' + (PART_COUNTER++) + '_';
  const partName = bNode.part || aNode.part || `Rope_${PART_COUNTER}`;
  const chain = [aNode.name];
  for (let i = 1; i < segs; i++) {
    const t = i / segs;
    const nm = `${pref}N${i}`;
    MODEL.nodes.push({
      name: nm, type: 'Node',
      x: aNode.x + (bNode.x - aNode.x) * t,
      y: aNode.y + (bNode.y - aNode.y) * t - Math.sin(t * Math.PI) * 2.5,
      z: aNode.z + (bNode.z - aNode.z) * t,
      mass: 0.08, fixed: false, cloth: true, attenuation: 0.25,
      children: [], lcc: [], part: partName, rig_override: aNode.rig_override || 'CHEST'
    });
    chain.push(nm);
  }
  bNode.cloth = true; bNode.type = 'Node'; bNode.mass = Math.min(bNode.mass || 0.14, 0.22); bNode.attenuation = 0.22;
  chain.push(bNode.name);
  if (!MODEL.capsules) MODEL.capsules = [];
  for (let i = 0; i < chain.length - 1; i++) {
    const ed = `${pref}E${i+1}`;
    MODEL.edges.push({ name: ed, end1: chain[i], end2: chain[i+1], collisible: false });
    MODEL.capsules.push({ name: `Capsule_${pref}R${i+1}`, edge: ed, r1: 1.35, r2: 1.35, m1: 0, m2: 0, part: partName });
  }
  document.getElementById('expCapsChk').checked = true;
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Hanging Physics Rope created (${aNode.name} → ${bNode.name})! ▶ Anim dabakar swing test karein.`);
}
function combineSelectedDots() {
  if (SELECTED_INDICES.length < 2) return setStatus('Multi-Pick se 2+ dots select karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const sorted = [...SELECTED_INDICES].sort((a, b) => a - b), keepIdx = sorted[0], keepNode = MODEL.nodes[keepIdx];
  let sx = 0, sy = 0, sz = 0; const dropNames = new Set();
  sorted.forEach(i => { sx += MODEL.nodes[i].x; sy += MODEL.nodes[i].y; sz += MODEL.nodes[i].z; if (i !== keepIdx) dropNames.add(MODEL.nodes[i].name); });
  keepNode.x = sx / sorted.length; keepNode.y = sy / sorted.length; keepNode.z = sz / sorted.length;
  MODEL.tris.forEach(t => { if (dropNames.has(t.n1)) t.n1 = keepNode.name; if (dropNames.has(t.n2)) t.n2 = keepNode.name; if (dropNames.has(t.n3)) t.n3 = keepNode.name; });
  MODEL.tris = MODEL.tris.filter(t => t.n1 !== t.n2 && t.n2 !== t.n3 && t.n1 !== t.n3);
  MODEL.edges.forEach(e => { if (dropNames.has(e.end1)) e.end1 = keepNode.name; if (dropNames.has(e.end2)) e.end2 = keepNode.name; });
  MODEL.edges = MODEL.edges.filter(e => e.end1 !== e.end2);
  MODEL.nodes = MODEL.nodes.filter(n => !dropNames.has(n.name));
  SELECTED_INDICES = [MODEL.nodes.indexOf(keepNode)];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI(); setStatus(`Combined ${sorted.length} dots into 1!`);
}
function deleteSelectedDots() {
  if (!SELECTED_INDICES.length) return;
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const del = new Set(SELECTED_INDICES.map(i => MODEL.nodes[i].name));
  MODEL.nodes = MODEL.nodes.filter(n => !del.has(n.name));
  MODEL.tris = MODEL.tris.filter(t => !del.has(t.n1) && !del.has(t.n2) && !del.has(t.n3));
  MODEL.edges = MODEL.edges.filter(e => !del.has(e.end1) && !del.has(e.end2));
  SELECTED_INDICES = []; refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
}
function attachDotsToBone(snapPos) {
  if (!SELECTED_INDICES.length) return setStatus('Pehle Pick Dot se dot(s) chunein!');
  pushUndo(); const chosen = document.getElementById('attachBoneSel').value;
  SELECTED_INDICES.forEach(i => {
    const n = MODEL.nodes[i]; let boneName = chosen;
    if (boneName === 'AUTO') {
      let best = 'NChest', bd = 1e9;
      ['NChest','NNeck','NStomach','NHip_1','NHip_2','NShoulder_1','NShoulder_2','NHead'].forEach(b => { if (!BONES[b]) return; const d = Math.hypot(n.x-BONES[b][0], n.y-BONES[b][1], n.z-BONES[b][2]); if (d < bd) { bd = d; best = b; } });
      boneName = best;
    }
    n.cloth = false; n.mass = 1.0; n.rig_override = boneName;
    if (snapPos && BONES[boneName]) { n.x = n.x*0.3 + BONES[boneName][0]*0.7; n.y = n.y*0.3 + BONES[boneName][1]*0.7; n.z = n.z*0.3 + BONES[boneName][2]*0.7; }
  });
  rebuildModelBuffers(); refreshSelectedNodeUI(); setStatus(`Locked ${SELECTED_INDICES.length} dot(s) to ${chosen}!`);
}
function autoWeldAndClean() {
  if (!MODEL.nodes.length) return;
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const tol = 1.25, oldToNew = new Map(), kept = [], beforeN = MODEL.nodes.length;
  MODEL.nodes.forEach(n => {
    let match = null;
    for (let i = 0; i < kept.length; i++) { const k = kept[i]; if ((k.part||'Main') === (n.part||'Main') && Math.hypot(k.x-n.x, k.y-n.y, k.z-n.z) <= tol) { match = k; break; } }
    if (match) { oldToNew.set(n.name, match.name); match.cloth = !!(n.cloth && match.cloth); }
    else { kept.push(n); oldToNew.set(n.name, n.name); }
  });
  const triSeen = new Set(), newTris = [];
  MODEL.tris.forEach(t => {
    const a = oldToNew.get(t.n1), b = oldToNew.get(t.n2), c = oldToNew.get(t.n3);
    if (!a||!b||!c||a===b||b===c||a===c) return;
    const sig = [a,b,c].sort().join('|'); if (!triSeen.has(sig)) { triSeen.add(sig); newTris.push({ name: t.name, n1: a, n2: b, n3: c }); }
  });
  const used = new Set(); newTris.forEach(t => { used.add(t.n1); used.add(t.n2); used.add(t.n3); });
  MODEL.edges = MODEL.edges.map(e => ({ name: e.name, end1: oldToNew.get(e.end1), end2: oldToNew.get(e.end2), collisible: e.collisible })).filter(e => e.end1 && e.end2 && e.end1 !== e.end2 && used.has(e.end1) && used.has(e.end2));
  MODEL.nodes = kept.filter(n => used.has(n.name)); MODEL.tris = newTris; SELECTED_INDICES = [];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Auto-Weld Done! Dots: ${beforeN} -> ${MODEL.nodes.length}`);
}
function smoothRoundify(iters = 1) {
  const targets = getActiveNodes(); if (!targets.length) return;
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const targetNames = new Set(targets.map(n => n.name)), byName = {}, adj = {};
  MODEL.nodes.forEach(n => { byName[n.name] = n; adj[n.name] = new Set(); });
  MODEL.tris.forEach(t => { if (adj[t.n1]&&adj[t.n2]&&adj[t.n3]) { adj[t.n1].add(t.n2); adj[t.n1].add(t.n3); adj[t.n2].add(t.n1); adj[t.n2].add(t.n3); adj[t.n3].add(t.n1); adj[t.n3].add(t.n2); } });
  for (let it = 0; it < iters; it++) {
    const nextPos = {};
    targets.forEach(n => {
      const nbs = Array.from(adj[n.name] || []).filter(nm => targetNames.has(nm)); if (nbs.length < 2) return;
      let ax=0, ay=0, az=0; nbs.forEach(nm => { ax+=byName[nm].x; ay+=byName[nm].y; az+=byName[nm].z; });
      nextPos[n.name] = [n.x*0.58+(ax/nbs.length)*0.42, n.y*0.58+(ay/nbs.length)*0.42, n.z*0.58+(az/nbs.length)*0.42];
    });
    Object.keys(nextPos).forEach(nm => { byName[nm].x=nextPos[nm][0]; byName[nm].y=nextPos[nm][1]; byName[nm].z=nextPos[nm][2]; });
  }
  rebuildModelBuffers(); setStatus('Smooth / Roundify applied!');
}

function getZoneOrigin(zone) {
  const ch = BASE_BONES.NChest, st = BASE_BONES.NStomach, hd = BASE_BONES.NHead, hp1 = BASE_BONES.NHip_1, hp2 = BASE_BONES.NHip_2;
  if (zone === 'chest_front') return [ch[0], ch[1] + 2, ch[2] + 15];
  if (zone === 'chest_back') return [ch[0], ch[1] + 4, ch[2] - 16];
  if (zone === 'shoulders') return [BASE_BONES.NShoulder_1[0] + 4, BASE_BONES.NShoulder_1[1] + 4, BASE_BONES.NShoulder_1[2]];
  if (zone === 'waist') return [(hp1[0]+hp2[0])*0.5, st[1] - 18, st[2] + 10];
  if (zone === 'head') return [hd[0], hd[1] + 6, hd[2]];
  return [ch[0], ch[1], ch[2] - 16];
}
function appendGeneratedPart(partLabel, verts, faces, clothSet = new Set(), rigOverride = '') {
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'P' + (PART_COUNTER++) + '_', baseNames = [];
  verts.forEach((v, i) => {
    const nm = `${pref}N${i+1}`; baseNames.push(nm); const isCl = clothSet.has(i);
    MODEL.nodes.push({ name: nm, type: isCl ? 'Node' : 'MacroNode', x: v[0], y: v[1], z: v[2], mass: isCl ? (parseFloat(document.getElementById('clMass').value)||0.08) : 1.0, fixed: false, cloth: isCl, attenuation: parseFloat(document.getElementById('clAtten').value)||0.35, children: [], lcc: [], part: partLabel, rig_override: rigOverride });
  });
  faces.forEach((f, i) => { MODEL.tris.push({ name: `${pref}T${i+1}`, n1: baseNames[f[0]], n2: baseNames[f[1]], n3: baseNames[f[2]] }); });
  ACTIVE_PART = partLabel; refreshPartDropdown(); rebuildModelBuffers(); setStatus(`Added ${partLabel}!`);
}
function buildSphereMesh(cx, cy, cz, rx, ry, rz, rings = 6, segs = 10) {
  const verts = [[cx, cy + ry, cz]];
  for (let r = 1; r < rings; r++) { const phi = (r / rings) * Math.PI; for (let s = 0; s < segs; s++) { const th = (s / segs) * Math.PI * 2; verts.push([cx + rx*Math.sin(phi)*Math.cos(th), cy + ry*Math.cos(phi), cz + rz*Math.sin(phi)*Math.sin(th)]); } }
  const bot = verts.length; verts.push([cx, cy - ry, cz]); const faces = [];
  for (let s = 0; s < segs; s++) faces.push([0, 1 + s, 1 + (s+1)%segs]);
  for (let r = 0; r < rings - 2; r++) { const a0 = 1 + r*segs, b0 = 1 + (r+1)*segs; for (let s = 0; s < segs; s++) { const ns = (s+1)%segs; faces.push([a0+s, b0+s, b0+ns], [a0+s, b0+ns, a0+ns]); } }
  const last0 = 1 + (rings-2)*segs; for (let s = 0; s < segs; s++) faces.push([last0+s, bot, last0+(s+1)%segs]);
  return { verts, faces };
}
function buildCylinderMesh(cx, cy, cz, rad, h, segs = 12) {
  const verts = [], faces = [], y0 = cy - h/2, y1 = cy + h/2;
  for (let s = 0; s < segs; s++) { const th = (s/segs)*Math.PI*2; verts.push([cx + rad*Math.cos(th), y0, cz + rad*Math.sin(th)], [cx + rad*Math.cos(th), y1, cz + rad*Math.sin(th)]); }
  const cBot = verts.length; verts.push([cx, y0, cz]); const cTop = verts.length; verts.push([cx, y1, cz]);
  for (let s = 0; s < segs; s++) { const ns = (s+1)%segs, b1 = s*2, t1 = s*2+1, b2 = ns*2, t2 = ns*2+1; faces.push([b1, b2, t2], [b1, t2, t1], [cBot, b2, b1], [cTop, t1, t2]); }
  return { verts, faces };
}
function buildTorusMesh(cx, cy, cz, majorR, minorR, uSeg = 14, vSeg = 7) {
  const verts = [], faces = [];
  for (let i = 0; i < uSeg; i++) { const u = (i / uSeg) * Math.PI * 2; for (let j = 0; j < vSeg; j++) { const v = (j / vSeg) * Math.PI * 2, r = majorR + minorR * Math.cos(v); verts.push([cx + r * Math.cos(u), cy + minorR * Math.sin(v), cz + r * Math.sin(u)]); } }
  for (let i = 0; i < uSeg; i++) { const ni = (i + 1) % uSeg; for (let j = 0; j < vSeg; j++) { const nj = (j + 1) % vSeg, a = i*vSeg+j, b = ni*vSeg+j, c = ni*vSeg+nj, d = i*vSeg+nj; faces.push([a, b, c], [a, c, d]); } }
  return { verts, faces };
}
function spawnRoundShape(kind) {
  const zone = document.getElementById('spawnZone').value, R = parseFloat(document.getElementById('shapeRad').value) || 14, [ox, oy, oz] = getZoneOrigin(zone);
  let mesh;
  if (kind === 'sphere') mesh = buildSphereMesh(ox, oy, oz, R, R, R, 6, 10);
  else if (kind === 'cylinder') mesh = buildCylinderMesh(ox, oy, oz, R*0.75, R*2.0, 12);
  else if (kind === 'torus') mesh = buildTorusMesh(ox, oy, oz, R, R*0.28, 14, 7);
  else mesh = buildSphereMesh(ox, oy, oz, R*1.15, R*1.15, Math.max(2.5, R*0.25), 5, 14);
  appendGeneratedPart(`Round_${kind}_${PART_COUNTER}`, mesh.verts, mesh.faces, new Set(), zone === 'head' ? 'HELMET' : 'CHEST');
  if (zone === 'shoulders') mirrorCloneActivePart();
}
function spawnAccessory(kind) {
  const ch = BASE_BONES.NChest, nk = BASE_BONES.NNeck, sh1 = BASE_BONES.NShoulder_1, sh2 = BASE_BONES.NShoulder_2, hp1 = BASE_BONES.NHip_1, hp2 = BASE_BONES.NHip_2;
  const mount = document.getElementById('weaponMountSel')?.value || 'back';
  const wRig = mount === 'rhand' ? 'WEAPON_1' : (mount === 'lhand' ? 'WEAPON_2' : 'CHEST');
  const mountWeaponPos = (verts) => {
    if (mount === 'back') return verts;
    const anchor = (mount === 'rhand') ? (BASE_BONES['Weapon-Node2_1'] || BASE_BONES.NWrist_1) : (BASE_BONES['Weapon-Node2_2'] || BASE_BONES.NWrist_2);
    if (!anchor) return verts;
    let cx = 0, cy = 0, cz = 0;
    verts.forEach(v => { cx += v[0]; cy += v[1]; cz += v[2]; });
    cx /= verts.length; cy /= verts.length; cz /= verts.length;
    return verts.map(v => [anchor[0] + (v[0] - cx), anchor[1] + (v[1] - cy) + 20, anchor[2] + (v[2] - cz)]);
  };

  if (kind === 'flag') {
    const bx = ch[0], by = ch[1] - 4, bz = ch[2] - 18, pole = buildCylinderMesh(bx, by + 38, bz, 1.8, 86, 6);
    const verts = [...pole.verts], faces = [...pole.faces], bar = buildCylinderMesh(bx, by + 80, bz - 14, 1.4, 28, 6), barBase = verts.length;
    bar.verts.forEach(v => { const dy = v[1] - (by+80), dz = v[2] - (bz-14); verts.push([v[0], by+80 - dz*0.1, bz - 14 + dy]); });
    bar.faces.forEach(f => faces.push([f[0]+barBase, f[1]+barBase, f[2]+barBase]));
    const rows = 6, cols = 4, fBase = verts.length, clothSet = new Set();
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) { const idx = verts.length; verts.push([bx + Math.sin(r*0.7+c*0.6)*1.2, (by+79)-r*11.5, (bz-2)-c*9.5]); if (r > 0 && c > 0) clothSet.add(idx); }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) { const a = fBase+r*cols+c, b=a+1, d=a+cols, e=d+1; faces.push([a,b,e],[a,e,d]); }
    appendGeneratedPart(`QuickFlag_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'katana' || kind === 'dual_katanas') {
    const verts = [], faces = [], segs = 6;
    const addBlade = (ox, oy, oz, tiltAng) => {
      const ca = Math.cos(tiltAng), sa = Math.sin(tiltAng);
      const addPart = (yMin, yMax, rx, rz) => {
        const base = verts.length;
        for (let s = 0; s < segs; s++) {
          const th = (s/segs)*Math.PI*2, lx = rx*Math.cos(th), lz = rz*Math.sin(th);
          [[lx, yMin, lz], [lx, yMax, lz]].forEach(([px, py, pz]) => { verts.push([ox + px*ca - py*sa, oy + px*sa + py*ca, oz + pz]); });
        }
        for (let s = 0; s < segs; s++) { const ns=(s+1)%segs, b1=base+s*2, t1=b1+1, b2=base+ns*2, t2=b2+1; faces.push([b1,b2,t2],[b1,t2,t1]); }
      };
      addPart(-46, 24, 2.3, 1.3); // Saya / blade
      addPart(24, 26.5, 5.8, 5.0); // Tsuba guard
      addPart(26.5, 45, 2.0, 1.8); // Tsuka handle
    };
    if (kind === 'dual_katanas') {
      addBlade(ch[0] + 2, ch[1] + 4, ch[2] - 17, 0.58);
      addBlade(ch[0] - 2, ch[1] + 4, ch[2] - 20, -0.58);
      appendGeneratedPart(`DualKatanas_${PART_COUNTER}`, mountWeaponPos(verts), faces, new Set(), wRig);
    } else {
      addBlade(ch[0] + 2, ch[1] + 2, ch[2] - 17, 0.62);
      appendGeneratedPart(`Katana_${PART_COUNTER}`, mountWeaponPos(verts), faces, new Set(), wRig);
    }
  } else if (kind === 'odachi') {
    const verts = [], faces = [], ox = ch[0] + 2, oy = ch[1] + 8, oz = ch[2] - 18, ca = Math.cos(0.46), sa = Math.sin(0.46);
    const xf = (x, y, z) => [ox + x*ca - y*sa, oy + x*sa + y*ca, oz + z];
    // Handle + Crossguard
    const addBoxRing = (y, wx, wz) => {
      const b = verts.length;
      verts.push(xf(-wx, y, 0), xf(0, y, wz), xf(wx, y, 0), xf(0, y, -wz));
      return b;
    };
    const ys = [
      [-64, 0.3, 0.3], [-54, 4.8, 1.6], [-20, 6.2, 1.8], [26, 6.5, 1.8],
      [27, 13.5, 3.2], [30, 13.5, 3.2], [31, 2.6, 2.2], [58, 2.4, 2.0], [60, 3.6, 3.2]
    ];
    const rings = ys.map(([y, wx, wz]) => addBoxRing(y, wx, wz));
    for (let r = 0; r < rings.length - 1; r++) {
      const a = rings[r], b = rings[r + 1];
      for (let s = 0; s < 4; s++) { const ns = (s+1)%4; faces.push([a+s, a+ns, b+ns], [a+s, b+ns, b+s]); }
    }
    appendGeneratedPart(`GreatOdachi_${PART_COUNTER}`, mountWeaponPos(verts), faces, new Set(), wRig);
  } else if (kind === 'naginata') {
    const verts = [], faces = [], ox = ch[0], oy = ch[1] + 6, oz = ch[2] - 18, ca = Math.cos(0.55), sa = Math.sin(0.55);
    const xf = (x, y, z) => [ox + x*ca - y*sa, oy + x*sa + y*ca, oz + z];
    const segs = 6;
    const shaft = [[-66, 1.6], [28, 1.7], [30, 3.8], [32, 2.0]];
    const sRings = shaft.map(([y, rad]) => {
      const b = verts.length;
      for (let s = 0; s < segs; s++) { const th = (s/segs)*Math.PI*2; verts.push(xf(rad*Math.cos(th), y, rad*Math.sin(th))); }
      return b;
    });
    for (let r = 0; r < sRings.length - 1; r++) for (let s = 0; s < segs; s++) { const ns=(s+1)%segs, a=sRings[r], b=sRings[r+1]; faces.push([a+s,a+ns,b+ns],[a+s,b+ns,b+s]); }
    // Curved polearm blade on top
    const bPts = [[32, 0, 2.2], [44, 1.5, 4.2], [58, 4.5, 4.6], [70, 9.0, 2.8], [78, 13.5, 0.4]];
    const bRings = bPts.map(([y, cx, w]) => {
      const b = verts.length;
      verts.push(xf(cx - w, y, 0), xf(cx, y, 1.1), xf(cx + w*0.5, y, 0), xf(cx, y, -1.1));
      return b;
    });
    for (let r = 0; r < bRings.length - 1; r++) for (let s = 0; s < 4; s++) { const ns=(s+1)%4, a=bRings[r], b=bRings[r+1]; faces.push([a+s,a+ns,b+ns],[a+s,b+ns,b+s]); }
    appendGeneratedPart(`WarNaginata_${PART_COUNTER}`, mountWeaponPos(verts), faces, new Set(), wRig);
  } else if (kind === 'scythe') {
    const verts = [], faces = [], ox = ch[0], oy = ch[1] + 4, oz = ch[2] - 18, ca = Math.cos(0.45), sa = Math.sin(0.45);
    const xf = (x, y, z) => [ox + x*ca - y*sa, oy + x*sa + y*ca, oz + z];
    const segs = 6;
    const poleYs = [-56, 0, 48];
    const pRings = poleYs.map(y => {
      const b = verts.length;
      for (let s = 0; s < segs; s++) { const th=(s/segs)*Math.PI*2; verts.push(xf(1.9*Math.cos(th), y, 1.9*Math.sin(th))); }
      return b;
    });
    for (let r = 0; r < pRings.length - 1; r++) for (let s = 0; s < segs; s++) { const ns=(s+1)%segs, a=pRings[r], b=pRings[r+1]; faces.push([a+s,a+ns,b+ns],[a+s,b+ns,b+s]); }
    // Sweeping crescent scythe blade
    const steps = 8, scRings = [];
    for (let i = 0; i <= steps; i++) {
      const t = i / steps, ang = t * 1.45;
      const bx = 2 + Math.sin(ang) * 44, by = 46 + Math.cos(ang) * 14 - t * 28;
      const hw = (1 - t * 0.85) * 6.5;
      const b = verts.length;
      verts.push(xf(bx, by + hw, 0), xf(bx, by, 1.3), xf(bx, by - hw, 0), xf(bx, by, -1.3));
      scRings.push(b);
    }
    for (let r = 0; r < scRings.length - 1; r++) for (let s = 0; s < 4; s++) { const ns=(s+1)%4, a=scRings[r], b=scRings[r+1]; faces.push([a+s,a+ns,b+ns],[a+s,b+ns,b+s]); }
    appendGeneratedPart(`DemonScythe_${PART_COUNTER}`, mountWeaponPos(verts), faces, new Set(), wRig);
  } else if (kind === 'daggers') {
    const verts = [], faces = [];
    [1, -1].forEach(sgn => {
      const ox = ch[0] + sgn * 8, oy = BASE_BONES.NStomach[1] - 6, oz = ch[2] - 15, ca = Math.cos(sgn * 0.9), sa = Math.sin(sgn * 0.9);
      const xf = (x, y, z) => [ox + x*ca - y*sa, oy + x*sa + y*ca, oz + z];
      const dPts = [[-22, 0.3, 0.3], [-14, 2.8, 1.0], [4, 3.2, 1.1], [6, 5.8, 2.0], [8, 2.0, 1.6], [20, 1.8, 1.5]];
      const rings = dPts.map(([y, wx, wz]) => { const b = verts.length; verts.push(xf(-wx,y,0), xf(0,y,wz), xf(wx,y,0), xf(0,y,-wz)); return b; });
      for (let r = 0; r < rings.length - 1; r++) for (let s = 0; s < 4; s++) { const ns=(s+1)%4, a=rings[r], b=rings[r+1]; faces.push([a+s,a+ns,b+ns],[a+s,b+ns,b+s]); }
    });
    appendGeneratedPart(`TwinDaggers_${PART_COUNTER}`, mountWeaponPos(verts), faces, new Set(), mount === 'back' ? 'STOMACH' : wRig);
  } else if (kind === 'halo') {
    // Floating vertical Boss Aura Ring behind shoulders/head!
    const uSeg = 20, vSeg = 6, majorR = 30, minorR = 2.6, verts = [], faces = [];
    const ox = ch[0], oy = nk[1] + 10, oz = ch[2] - 19;
    for (let i = 0; i < uSeg; i++) {
      const u = (i / uSeg) * Math.PI * 2;
      for (let j = 0; j < vSeg; j++) {
        const v = (j / vSeg) * Math.PI * 2, r = majorR + minorR * Math.cos(v);
        verts.push([ox + r * Math.cos(u), oy + r * Math.sin(u), oz + minorR * Math.sin(v)]);
      }
    }
    for (let i = 0; i < uSeg; i++) {
      const ni = (i + 1) % uSeg;
      for (let j = 0; j < vSeg; j++) {
        const nj = (j + 1) % vSeg, a = i*vSeg+j, b = ni*vSeg+j, c = ni*vSeg+nj, d = i*vSeg+nj;
        faces.push([a, b, c], [a, c, d]);
      }
    }
    appendGeneratedPart(`BossHalo_${PART_COUNTER}`, verts, faces, new Set(), 'CHEST');
  } else if (kind === 'wings') {
    const verts = [], faces = [], clothSet = new Set();
    const rows = 5, cols = 6;
    [1, -1].forEach(sgn => {
      const base = verts.length;
      for (let r = 0; r < rows; r++) {
        const vr = r / (rows - 1); // 0=top ridge, 1=lower feathers
        for (let c = 0; c < cols; c++) {
          const uc = c / (cols - 1); // 0=root near spine, 1=outer wing tip
          const x = ch[0] + sgn * (6 + uc * 58 * (1 - vr * 0.25));
          const arch = Math.sin(uc * Math.PI * 0.85) * 26;
          const y = (ch[1] + 10) + arch - vr * (24 + uc * 34) - (vr === 1 ? ((c % 2) * 7) : 0);
          const z = (ch[2] - 14) - uc * 26 - vr * 4;
          const idx = verts.length;
          verts.push([x, y, z]);
          if (uc >= 0.6 && vr >= 0.5) clothSet.add(idx);
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
        const a = base + r*cols + c, b = a + 1, d = a + cols, e = d + 1;
        if (sgn > 0) faces.push([a, b, e], [a, e, d]); else faces.push([a, e, b], [a, d, e]);
      }
    });
    appendGeneratedPart(`BackWings_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'cape') {
    const rows = 7, cols = 6, verts = [], faces = [], clothSet = new Set();
    for (let r = 0; r < rows; r++) { const t = r/(rows-1), halfW = 19+t*14, y = (nk[1]-4)-t*105, z = (ch[2]-13)-t*14; for (let c = 0; c < cols; c++) { const u = (c/(cols-1))*2-1, idx = verts.length; verts.push([ch[0]+u*halfW, y, z+(1-u*u)*4]); if (r >= 1) clothSet.add(idx); } }
    for (let r = 0; r < rows-1; r++) for (let c = 0; c < cols-1; c++) { const a=r*cols+c, b=a+1, d=a+cols, e=d+1; faces.push([a,b,e],[a,e,d]); }
    appendGeneratedPart(`FlowCape_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'chestplate') {
    const rings = 6, segs = 14, verts = [], faces = [];
    for (let r = 0; r < rings; r++) { const t = r/(rings-1), y = (BASE_BONES.NStomach[1]-12)+t*58, rx = 18.5+Math.sin(t*Math.PI)*5, rz = 13.5+Math.sin(t*Math.PI)*3.5; for (let s = 0; s < segs; s++) { const th = (s/segs)*Math.PI*2; verts.push([ch[0]+rx*Math.cos(th), y, ch[2]+rz*Math.sin(th)]); } }
    for (let r = 0; r < rings-1; r++) for (let s = 0; s < segs; s++) { const ns=(s+1)%segs, a=r*segs+s, b=r*segs+ns, c=(r+1)*segs+ns, d=(r+1)*segs+s; faces.push([a,b,c],[a,c,d]); }
    appendGeneratedPart(`Chestplate_${PART_COUNTER}`, verts, faces, new Set(), '');
  } else if (kind === 'pauldrons') {
    const m1 = buildSphereMesh(sh1[0]+5, sh1[1]+5, sh1[2], 14, 11, 13, 5, 10), m2 = buildSphereMesh(sh2[0]-5, sh2[1]+5, sh2[2], 14, 11, 13, 5, 10), off = m1.verts.length;
    appendGeneratedPart(`Pauldrons_${PART_COUNTER}`, [...m1.verts, ...m2.verts], [...m1.faces, ...m2.faces.map(f=>[f[0]+off,f[1]+off,f[2]+off])], new Set(), 'CHEST');
  } else if (kind === 'skirt') {
    const rows = 5, segs = 12, verts = [], faces = [], clothSet = new Set(), hy = (hp1[1]+hp2[1])*0.5 + 8;
    for (let r = 0; r < rows; r++) { const t = r/(rows-1), radX = 16+t*11, radZ = 14+t*9, y = hy-t*54; for (let s = 0; s < segs; s++) { const th=(s/segs)*Math.PI*2, idx=verts.length; verts.push([ch[0]+radX*Math.cos(th), y, ch[2]+radZ*Math.sin(th)]); if (r >= 1) clothSet.add(idx); } }
    for (let r = 0; r < rows-1; r++) for (let s = 0; s < segs; s++) { const ns=(s+1)%segs, a=r*segs+s, b=r*segs+ns, c=(r+1)*segs+ns, d=(r+1)*segs+s; faces.push([a,b,c],[a,c,d]); }
    appendGeneratedPart(`WaistSkirt_${PART_COUNTER}`, verts, faces, clothSet, 'HIP');
  } else if (kind === 'horns') {
    const verts = [], faces = [];
    [1, -1].forEach(sgn => {
      const base = verts.length, pts = [[ch[0]+sgn*14, nk[1]-4, ch[2]-10], [ch[0]+sgn*22, nk[1]+10, ch[2]-14], [ch[0]+sgn*28, nk[1]+26, ch[2]-16], [ch[0]+sgn*26, nk[1]+42, ch[2]-13]], rads = [5.5, 4.0, 2.4, 0.7], segs = 6;
      pts.forEach((p, ri) => { for (let s = 0; s < segs; s++) { const th=(s/segs)*Math.PI*2; verts.push([p[0]+rads[ri]*Math.cos(th), p[1], p[2]+rads[ri]*Math.sin(th)]); } });
      for (let r = 0; r < pts.length-1; r++) for (let s = 0; s < segs; s++) { const ns=(s+1)%segs, a=base+r*segs+s, b=base+r*segs+ns, c=base+(r+1)*segs+ns, d=base+(r+1)*segs+s; faces.push([a,b,c],[a,c,d]); }
    });
    appendGeneratedPart(`BackSpikes_${PART_COUNTER}`, verts, faces, new Set(), 'CHEST');
  }
}

function mirrorCloneActivePart() {
  const src = getActiveNodes(); if (!src.length) return;
  const cx = BASE_BONES.NChest[0], srcNames = new Set(src.map(n => n.name)), idxMap = new Map(), verts = [], clothSet = new Set();
  src.forEach((n, i) => { idxMap.set(n.name, i); verts.push([2*cx - n.x, n.y, n.z]); if (n.cloth) clothSet.add(i); });
  const faces = []; MODEL.tris.forEach(t => { if (srcNames.has(t.n1)&&srcNames.has(t.n2)&&srcNames.has(t.n3)) faces.push([idxMap.get(t.n1), idxMap.get(t.n3), idxMap.get(t.n2)]); });
  appendGeneratedPart(`${ACTIVE_PART}_Mirror`, verts, faces, clothSet, '');
}

function refreshSelectedNodeUI() {
  const box = document.getElementById('selNodeBox'); if (!box) return;
  if (!SELECTED_INDICES.length) { box.innerHTML = '<div style="font-size:12px; color:#94a3b8;">Koi dot selected nahi hai — Pick Dot se 3D mein kisi bhi point par tap karein.</div>'; return; }
  const n = MODEL.nodes[SELECTED_INDICES[0]]; if (!n) return;
  const mVal = n.cloth ? (n.mass < 0.8 ? n.mass : 0.08) : 1.0, aVal = n.attenuation ?? 0.35;
  box.innerHTML = `
    <div class="row" style="justify-content:space-between;">
      <b style="color:#facc15; font-size:12px;">#1: ${escapeAttr(n.name)}${SELECTED_INDICES.length>1?' → '+SELECTED_INDICES.slice(1,4).map((si,k)=>'#'+(k+2)+':'+(MODEL.nodes[si]?.name||'?')).join(' → ')+(SELECTED_INDICES.length>4?' (+'+(SELECTED_INDICES.length-4)+')':''):''}</b>
      <span style="font-size:11px; color:#38bdf8;">Part: ${escapeAttr(n.part||'Main')} • Rig: ${n.rig_override||'Auto'}</span>
    </div>
    ${buildDotConnectionBadgeHTML(n.name)}
    <div class="row">
      <button class="btn sm ${!n.cloth&&!n.fixed?'tool-on':'sec'}" onclick="setNodeRole('rigid')">Rigid</button>
      <button class="btn sm ${n.cloth?'tool-on':'sec'}" onclick="setNodeRole('cloth')">Cloth=1</button>
      <button class="btn sm ${n.fixed?'tool-on':'sec'}" onclick="setNodeRole('fixed')">Pinned</button>
      <span style="font-size:10.5px; color:#94a3b8;">Mass:</span>
      <input type="number" step="0.02" min="0.02" max="0.5" value="${mVal}" style="width:58px; padding:3px 5px;" onchange="updateNodeProp('mass', parseFloat(this.value))">
      <span style="font-size:10.5px; color:#94a3b8;">Atten:</span>
      <input type="number" step="0.05" min="0.1" max="0.95" value="${aVal}" style="width:58px; padding:3px 5px;" onchange="updateNodeProp('attenuation', parseFloat(this.value))">
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:52px; color:#f87171;">X (L/R)</span>
      <button class="btn sec sm" onclick="nudgeDotStep(-1,0,0)">-</button>
      <input type="number" step="0.1" value="${n.x.toFixed(2)}" style="flex:1; padding:4px 6px;" onchange="setSingleNodeCoord('x', parseFloat(this.value))">
      <button class="btn sec sm" onclick="nudgeDotStep(1,0,0)">+</button>
    </div>
    <div class="xf-row">
      <span class="xf-lbl" style="width:52px; color:#34d399;">Y (U/D)</span>
      <button class="btn sec sm" onclick="nudgeDotStep(0,-1,0)">-</button>
      <input type="number" step="0.1" value="${n.y.toFixed(2)}" style="flex:1; padding:4px 6px;" onchange="setSingleNodeCoord('y', parseFloat(this.value))">
      <button class="btn sec sm" onclick="nudgeDotStep(0,1,0)">+</button>
    </div>
    <div class="xf-row" style="margin-bottom:0;">
      <span class="xf-lbl" style="width:52px; color:#38bdf8;">Z (F/B)</span>
      <button class="btn sec sm" onclick="nudgeDotStep(0,0,-1)">-</button>
      <input type="number" step="0.1" value="${n.z.toFixed(2)}" style="flex:1; padding:4px 6px;" onchange="setSingleNodeCoord('z', parseFloat(this.value))">
      <button class="btn sec sm" onclick="nudgeDotStep(0,0,1)">+</button>
    </div>`;
}
function nudgeDotStep(sx, sy, sz) {
  const st = parseFloat(document.getElementById('dotStep')?.value) || 0.5;
  nudgeSingleNode(sx * st, sy * st, sz * st);
}
function setSingleNodeCoord(axis, val) {
  if (!SELECTED_INDICES.length || isNaN(val)) return;
  pushUndo();
  const base = MODEL.nodes[SELECTED_INDICES[0]][axis];
  const delta = val - base;
  SELECTED_INDICES.forEach(i => { const n = MODEL.nodes[i]; n[axis] += delta; n.children = []; n.lcc = []; });
  rebuildModelBuffers(); refreshSelectedNodeUI();
}
function setNodeRole(role) {
  if (!SELECTED_INDICES.length) return; pushUndo();
  SELECTED_INDICES.forEach(i => {
    const n = MODEL.nodes[i];
    if (role==='rigid'){n.cloth=false;n.fixed=false;n.mass=1.0;}
    else if(role==='cloth'){n.cloth=true;n.fixed=false;n.mass=parseFloat(document.getElementById('clMass').value)||0.08;n.attenuation=parseFloat(document.getElementById('clAtten').value)||0.35;}
    else{n.cloth=false;n.fixed=true;n.mass=1.0;}
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
}
function updateNodeProp(k, v) { if (SELECTED_INDICES.length && !isNaN(v)) { pushUndo(); SELECTED_INDICES.forEach(i => { MODEL.nodes[i][k]=v; }); refreshSelectedNodeUI(); } }
function nudgeSingleNode(dx,dy,dz) { if (SELECTED_INDICES.length) { pushUndo(); SELECTED_INDICES.forEach(i => { const n=MODEL.nodes[i]; n.x+=dx; n.y+=dy; n.z+=dz; n.children=[]; n.lcc=[]; }); rebuildModelBuffers(); refreshSelectedNodeUI(); } }

function getBounds(list) {
  const arr = list || getActiveNodes();
  let minX=1e9,maxX=-1e9,minY=1e9,maxY=-1e9,minZ=1e9,maxZ=-1e9;
  arr.forEach(n => { if(n.x<minX)minX=n.x; if(n.x>maxX)maxX=n.x; if(n.y<minY)minY=n.y; if(n.y>maxY)maxY=n.y; if(n.z<minZ)minZ=n.z; if(n.z>maxZ)maxZ=n.z; });
  return { minX,maxX,minY,maxY,minZ,maxZ, cx:(minX+maxX)/2, cy:(minY+maxY)/2, cz:(minZ+maxZ)/2, h:maxY-minY };
}
function autoFitFullBody() {
  const arr = getActiveNodes(); if (!arr.length) return alert('Pehle custom model import karein!');
  if (POSE_MODE !== 'standing') togglePose();
  pushUndo(); XF_BASE = null; resetXfSlidersUI(); const b = getBounds(arr);
  const footY = BASE_BONES.NToe_1[1], neckY = BASE_BONES.NNeck[1], s = b.h>1e-4 ? ((neckY-footY)/b.h) : 1.0;
  const cx = BASE_BONES.NChest[0], cz = BASE_BONES.NChest[2];
  arr.forEach(n => { n.x=cx+(n.x-b.cx)*s; n.y=footY+(n.y-b.minY)*s; n.z=cz+(n.z-b.cz)*s; });
  rebuildModelBuffers(); setStatus('Auto-Fit Full OBJ done!');
}
function autoFitTorso() {
  const arr = getActiveNodes(); if (!arr.length) return alert('Pehle custom model import karein!');
  if (POSE_MODE !== 'standing') togglePose();
  pushUndo(); XF_BASE = null; resetXfSlidersUI(); const b = getBounds(arr);
  const neckY = BASE_BONES.NNeck[1] - 4, kneeY = BASE_BONES.NKnee_1[1], s = b.h>1e-4 ? ((neckY-kneeY)/b.h) : 1.0;
  const cx = BASE_BONES.NChest[0], cz = BASE_BONES.NChest[2];
  arr.forEach(n => { n.x=cx+(n.x-b.cx)*s; n.y=kneeY+(n.y-b.minY)*s; n.z=cz+(n.z-b.cz)*s; });
  document.getElementById('rigMode').value = 'AUTO_ARMOR'; rebuildModelBuffers(); setStatus('Auto-Fit Torso done!');
}
function autoFitHelmet() {
  const arr = getActiveNodes(); if (!arr.length) return alert('Pehle helmet import karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI(); const b = getBounds(arr), s = b.h>1e-4 ? ((BASE_BONES.NTop[1]-BASE_BONES.NNeck[1])/b.h) : 1.0, hc = BASE_BONES.NHead;
  arr.forEach(n => { n.x=hc[0]+(n.x-b.cx)*s; n.y=hc[1]+(n.y-b.cy)*s; n.z=hc[2]+(n.z-b.cz)*s; });
  document.getElementById('rigMode').value = 'HELMET'; document.getElementById('mergeDefBodyChk').checked = false;
  rebuildModelBuffers(); setStatus('Auto-Fit Helmet done!');
}
function trimArmsAndLegs() {
  if (!MODEL.nodes.length) return; pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const cx = BASE_BONES.NChest[0], kneeY = BASE_BONES.NKnee_1[1], keepSet = new Set();
  MODEL.nodes.forEach(n => { if (ACTIVE_PART !== 'ALL' && (n.part||'Main') !== ACTIVE_PART) { keepSet.add(n.name); return; } if (Math.abs(n.x - cx) <= 27.0 && (n.y >= kneeY - 8.0 || n.cloth)) keepSet.add(n.name); });
  MODEL.nodes = MODEL.nodes.filter(n => keepSet.has(n.name));
  MODEL.tris = MODEL.tris.filter(t => keepSet.has(t.n1) && keepSet.has(t.n2) && keepSet.has(t.n3));
  MODEL.edges = MODEL.edges.filter(e => keepSet.has(e.end1) && keepSet.has(e.end2));
  SELECTED_INDICES = []; document.getElementById('rigMode').value = 'AUTO_ARMOR';
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI(); setStatus('Cut extra Arms/Legs!');
}
function decimateMesh(targetCount) {
  if (MODEL.nodes.length <= targetCount) return setStatus(`Already compact (${MODEL.nodes.length} dots).`);
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const b = getBounds(MODEL.nodes), span = Math.max(b.maxX-b.minX, b.maxY-b.minY, b.maxZ-b.minZ, 1), cell = span / Math.cbrt(targetCount * 1.4);
  const clusters = new Map(), oldToNew = new Map(), newNodes = [];
  MODEL.nodes.forEach(n => {
    const key = `${n.part||'Main'}|${Math.floor(n.x/cell)},${Math.floor(n.y/cell)},${Math.floor(n.z/cell)}`;
    let cl = clusters.get(key);
    if (!cl) { const idx = newNodes.length; cl = { idx, sx:0, sy:0, sz:0, cnt:0, cloth:0, fixed:0, mass:0, atten:0, part: n.part||'Main' }; clusters.set(key, cl); newNodes.push({ name:`klNode-${idx+1}`, type:'MacroNode', x:0, y:0, z:0, mass:1.0, fixed:false, cloth:false, attenuation:0.35, children:[], lcc:[], part: cl.part, rig_override: '' }); }
    cl.sx+=n.x; cl.sy+=n.y; cl.sz+=n.z; cl.cnt++; if(n.cloth)cl.cloth++; if(n.fixed)cl.fixed++; cl.mass+=(n.mass||0.08); cl.atten+=(n.attenuation||0.35);
    oldToNew.set(n.name, newNodes[cl.idx].name);
  });
  clusters.forEach(cl => { const nn = newNodes[cl.idx]; nn.x=cl.sx/cl.cnt; nn.y=cl.sy/cl.cnt; nn.z=cl.sz/cl.cnt; nn.cloth=cl.cloth>cl.cnt*0.5; nn.fixed=cl.fixed>0&&!nn.cloth; nn.mass=nn.cloth?(cl.mass/cl.cnt):1.0; nn.attenuation=cl.atten/cl.cnt; });
  const triSeen = new Set(), newTris = [];
  MODEL.tris.forEach(t => { const a=oldToNew.get(t.n1), b=oldToNew.get(t.n2), c=oldToNew.get(t.n3); if(!a||!b||!c||a===b||b===c||a===c) return; const sig=[a,b,c].sort().join('|'); if(!triSeen.has(sig)){triSeen.add(sig); newTris.push({name:`klTriangle-${newTris.length+1}`,n1:a,n2:b,n3:c});} });
  MODEL.nodes=newNodes; MODEL.tris=newTris; MODEL.edges=[]; SELECTED_INDICES=[];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI(); setStatus(`Optimized to ${MODEL.nodes.length} dots!`);
}
function scaleBy(s) { const arr=getActiveNodes(); if(!arr.length)return; pushUndo(); XF_BASE=null; resetXfSlidersUI(); const b=getBounds(arr); arr.forEach(n=>{n.x=b.cx+(n.x-b.cx)*s;n.y=b.cy+(n.y-b.cy)*s;n.z=b.cz+(n.z-b.cz)*s;n.children=[];n.lcc=[];}); rebuildModelBuffers(); }
function scaleAxis(ax,s) { const arr=getActiveNodes(); if(!arr.length)return; pushUndo(); XF_BASE=null; resetXfSlidersUI(); const b=getBounds(arr); arr.forEach(n=>{ if(ax==='x')n.x=b.cx+(n.x-b.cx)*s; else if(ax==='y')n.y=b.cy+(n.y-b.cy)*s; else n.z=b.cz+(n.z-b.cz)*s; n.children=[]; n.lcc=[]; }); rebuildModelBuffers(); }

function setCam(m) { if(m==='front'){cam.yaw=0;cam.pitch=0;} else if(m==='side'){cam.yaw=Math.PI/2;cam.pitch=0;} else if(m==='top'){cam.yaw=0;cam.pitch=1.44;} else{cam.yaw=0.28;cam.pitch=0.12;} renderGL(); }
function fitCamera() { const c = BASE_BONES.NStomach || [0, 145, 0]; cam.tx = c[0]; cam.ty = POSE_MODE === 'official' ? 190 : 145; cam.tz = c[2]; cam.dist = (window.innerWidth > window.innerHeight ? 485 : 395); renderGL(); }
function focusZone(z) { const bx = BASE_BONES.NChest[0], bz = BASE_BONES.NChest[2]; cam.tx = bx; cam.tz = bz; if(z==='head'){cam.ty=BASE_BONES.NHead[1];cam.dist=120;} else if(z==='chest'){cam.ty=BASE_BONES.NChest[1];cam.dist=155;} else if(z==='hip'){cam.ty=BASE_BONES.NHip_1[1];cam.dist=165;} else{cam.ty=BASE_BONES.NKnee_1[1];cam.dist=185;} renderGL(); }
function onRigModeChange() { document.getElementById('mergeDefBodyChk').checked = ['AUTO_ARMOR','AUTO_FULL_BODY','CHEST','STOMACH','HIP'].includes(document.getElementById('rigMode').value); renderGL(); }
function clearAllCloth() { pushUndo(); MODEL.nodes.forEach(n=>{n.cloth=false;n.mass=1.0;}); rebuildModelBuffers(); refreshSelectedNodeUI(); }
function applyPrefix() {
  const pref = document.getElementById('nodePrefix').value.trim(); if (!pref) return; const map = {};
  MODEL.nodes.forEach((n,i)=>{ const nn=`${pref}Node-${i+1}`; map[n.name]=nn; n.name=nn; });
  MODEL.edges.forEach((e,i)=>{ e.name=`${pref}Edge-${i+1}`; if(map[e.end1])e.end1=map[e.end1]; if(map[e.end2])e.end2=map[e.end2]; });
  MODEL.tris.forEach((t,i)=>{ t.name=`${pref}Triangle-${i+1}`; if(map[t.n1])t.n1=map[t.n1]; if(map[t.n2])t.n2=map[t.n2]; if(map[t.n3])t.n3=map[t.n3]; });
  rebuildModelBuffers(); refreshSelectedNodeUI();
}

let simClothPrev = null;
let simClothEdges = [];
let simClothPinned = new Set();

function initClothSim() {
  simClothPos = MODEL.nodes.map(n => [n.x, n.y, n.z]);
  simClothPrev = MODEL.nodes.map(n => [n.x, n.y, n.z]);
  simClothVel = MODEL.nodes.map(() => [0, 0, 0]);
  simClothEdges = [];
  simClothPinned = new Set();

  const nameToIdx = {};
  MODEL.nodes.forEach((n, i) => { nameToIdx[n.name] = i; });
  const seen = new Set();
  const adj = MODEL.nodes.map(() => []);
  const addLink = (i, j, isStructural) => {
    if (i === undefined || j === undefined || i === j) return;
    const k = i < j ? i + '|' + j : j + '|' + i;
    if (seen.has(k)) return;
    seen.add(k);
    const a = MODEL.nodes[i], b = MODEL.nodes[j];
    const rest = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
    if (rest > 0.01) {
      simClothEdges.push({ i, j, rest, isStructural });
      adj[i].push(j); adj[j].push(i);
    }
  };
  MODEL.edges.forEach(e => addLink(nameToIdx[e.end1], nameToIdx[e.end2], true));
  MODEL.tris.forEach(t => {
    const a = nameToIdx[t.n1], b = nameToIdx[t.n2], c = nameToIdx[t.n3];
    addLink(a, b, false); addLink(b, c, false); addLink(c, a, false);
  });

  const autoPin = document.getElementById('clRootPin')?.checked ?? true;
  if (autoPin) {
    const visited = new Set();
    MODEL.nodes.forEach((n, start) => {
      if (!n.cloth || visited.has(start)) return;
      const comp = [], q = [start];
      visited.add(start);
      let hasRigid = false;
      while (q.length) {
        const cur = q.shift();
        comp.push(cur);
        for (const nb of adj[cur]) {
          if (!MODEL.nodes[nb].cloth) hasRigid = true;
          else if (!visited.has(nb)) { visited.add(nb); q.push(nb); }
        }
      }
      if (!hasRigid && comp.length) {
        comp.sort((a, b) => MODEL.nodes[b].y - MODEL.nodes[a].y);
        simClothPinned.add(comp[0]);
      }
    });
  }
}
function stepAnim() {
  if (!animPlaying) return;
  const mode = document.getElementById('animTypeSel')?.value || 'idle';
  animTime += (mode === 'idle' ? 0.05 : 0.075);
  BONES = {}; Object.keys(BASE_BONES).forEach(k => { BONES[k] = [...BASE_BONES[k]]; });
  const s = Math.sin(animTime * 2.5), c = Math.cos(animTime * 2.5), hipY = BASE_BONES.NHip_1[1];
  const kickWave = Math.max(0, Math.sin(animTime * 2.8));
  const jumpArc = Math.abs(Math.sin(animTime * 2.4));
  const slashWave = Math.sin(animTime * 3.2);

  Object.keys(BONES).forEach(k => {
    const isArm1 = /Shoulder_1|Elbow_1|Wrist_1|Knuckles_1|Finger.*_1|Weapon.*_1|MacroNode.*_1/.test(k);
    const isArm2 = /Shoulder_2|Elbow_2|Wrist_2|Knuckles_2|Finger.*_2|Weapon.*_2|MacroNode.*_2/.test(k);
    const isLeg1 = /Knee_1|Ankle_1|Heel_1|Toe.*_1/.test(k);
    const isLeg2 = /Knee_2|Ankle_2|Heel_2|Toe.*_2/.test(k);
    if (mode === 'kick') {
      if (isLeg1) {
        const legFactor = /Knee/.test(k) ? 0.55 : 1.0;
        BONES[k][1] += kickWave * 78.0 * legFactor;
        BONES[k][2] += kickWave * 68.0 * legFactor;
      } else if (/Head|Top|Chest|Neck/.test(k)) {
        BONES[k][2] -= kickWave * 16.0;
        BONES[k][1] -= kickWave * 5.0;
      } else if (isArm1) { BONES[k][2] -= kickWave * 22.0; BONES[k][1] += kickWave * 12.0; }
      else if (isArm2) { BONES[k][2] += kickWave * 20.0; BONES[k][1] += kickWave * 16.0; }
    } else if (mode === 'jump') {
      BONES[k][1] += jumpArc * 62.0;
      if (isLeg1 || isLeg2) {
        BONES[k][1] += jumpArc * (/Knee/.test(k) ? 14.0 : 28.0);
        BONES[k][2] += (isLeg1 ? 1 : -1) * jumpArc * 18.0;
      } else if (isArm1 || isArm2) {
        BONES[k][1] += jumpArc * 20.0;
        BONES[k][0] += (isArm1 ? 1 : -1) * jumpArc * 16.0;
      }
    } else if (mode === 'slash') {
      if (isArm1) {
        const af = /Shoulder/.test(k) ? 0.25 : (/Elbow/.test(k) ? 0.6 : 1.0);
        BONES[k][1] += slashWave * 46.0 * af;
        BONES[k][2] += (1.0 - Math.abs(slashWave)) * 38.0 * af;
        BONES[k][0] -= slashWave * 28.0 * af;
      } else if (isArm2) {
        BONES[k][2] += slashWave * 18.0;
        BONES[k][1] += Math.abs(slashWave) * 14.0;
      } else if (/Chest|Head|Top|Neck/.test(k)) {
        BONES[k][0] -= slashWave * 6.0;
        BONES[k][2] += (1.0 - Math.abs(slashWave)) * 8.0;
      }
    } else {
      if (/Head|Top/.test(k)) { BONES[k][1] += s*3.2; BONES[k][2] += s*2.4; BONES[k][0] += c*1.4; }
      else if (/Elbow_1|Wrist_1|Knuckles_1|Finger.*_1|Weapon.*_1|MacroNode.*_1/.test(k)) { BONES[k][1] += s*4.2; BONES[k][2] += c*8.5; }
      else if (/Elbow_2|Wrist_2|Knuckles_2|Finger.*_2|Weapon.*_2|MacroNode.*_2/.test(k)) { BONES[k][1] += s*4.2; BONES[k][2] -= c*8.5; }
      else if (BONES[k][1] > hipY + 15) { BONES[k][1] += s*3.0; BONES[k][2] += s*2.0; }
      if (k.includes('_1') && BONES[k][1] < hipY - 5 && !/Elbow|Wrist|Knuckles|Finger|Weapon|MacroNode/.test(k)) BONES[k][2] += s*14.0;
      if (k.includes('_2') && BONES[k][1] < hipY - 5 && !/Elbow|Wrist|Knuckles|Finger|Weapon|MacroNode/.test(k)) BONES[k][2] -= s*14.0;
    }
  });
  if (simClothPos && simClothPrev) {
    const isDynamic = MODEL.nodes.map((n, i) => !!(n.cloth && !n.fixed && !simClothPinned.has(i)));
    const windZ = Math.sin(animTime * 2.1) * 0.12 - (mode === 'kick' || mode === 'slash' ? 0.18 : 0.05);
    const windX = Math.cos(animTime * 1.7) * 0.08;

    for (let i = 0; i < MODEL.nodes.length; i++) {
      const n = MODEL.nodes[i];
      if (!isDynamic[i]) {
        const bp = computeAnimatedNodePos(n, i);
        simClothPrev[i] = [...simClothPos[i]];
        simClothPos[i] = bp;
      } else {
        const atten = Math.max(0.05, Math.min(0.95, n.attenuation ?? 0.35));
        const mass = Math.max(0.02, Math.min(0.5, n.mass ?? 0.08));
        const damp = Math.max(0.60, 0.96 - atten * 0.32);
        const vx = (simClothPos[i][0] - simClothPrev[i][0]) * damp;
        const vy = (simClothPos[i][1] - simClothPrev[i][1]) * damp;
        const vz = (simClothPos[i][2] - simClothPrev[i][2]) * damp;
        simClothPrev[i][0] = simClothPos[i][0];
        simClothPrev[i][1] = simClothPos[i][1];
        simClothPrev[i][2] = simClothPos[i][2];
        const grav = 0.55 + mass * 1.65;
        const windScale = Math.max(0.25, 1.0 - mass * 2.2);
        simClothPos[i][0] += vx + windX * windScale;
        simClothPos[i][1] += vy - grav;
        simClothPos[i][2] += vz + windZ * windScale;
        if (simClothPos[i][1] < 2.0) simClothPos[i][1] = 2.0;
      }
    }

    const stiffRep = Math.max(1, parseInt(document.getElementById('clRepeats')?.value || '3') || 3);
    const iters = stiffRep * 3;
    for (let it = 0; it < iters; it++) {
      for (let eIdx = 0; eIdx < simClothEdges.length; eIdx++) {
        const ed = simClothEdges[eIdx];
        const dynA = isDynamic[ed.i], dynB = isDynamic[ed.j];
        if (!dynA && !dynB) continue;
        const pA = simClothPos[ed.i], pB = simClothPos[ed.j];
        const dx = pB[0] - pA[0], dy = pB[1] - pA[1], dz = pB[2] - pA[2];
        const dist = Math.hypot(dx, dy, dz) || 1e-6;
        const diff = (dist - ed.rest) / dist;
        if (dynA && dynB) {
          const corr = diff * 0.5;
          pA[0] += dx * corr; pA[1] += dy * corr; pA[2] += dz * corr;
          pB[0] -= dx * corr; pB[1] -= dy * corr; pB[2] -= dz * corr;
        } else if (dynA) {
          pA[0] += dx * diff; pA[1] += dy * diff; pA[2] += dz * diff;
        } else {
          pB[0] -= dx * diff; pB[1] -= dy * diff; pB[2] -= dz * diff;
        }
      }
    }
  }
  buildDefaultCharacterBuffers(); rebuildModelBuffers(); animReq = requestAnimationFrame(stepAnim);
}
function toggleAnim() {
  animPlaying = !animPlaying; document.getElementById('btnPlay').textContent = animPlaying ? '⏸ Pause' : '▶ Anim';
  if (animPlaying) { initClothSim(); stepAnim(); }
  else { if (animReq) cancelAnimationFrame(animReq); simClothPos = null; BONES = {}; Object.keys(BASE_BONES).forEach(k => { BONES[k] = [...BASE_BONES[k]]; }); buildDefaultCharacterBuffers(); rebuildModelBuffers(); }
}

// ========== IO & INIT ==========
async function initApp() {
  initGL();
  const res = await fetch('/mdl/api/init'); const data = await res.json();
  OFFICIAL_BONES = data.official_bones; STANDING_BONES = data.standing_bones;
  BONE_LINKS = data.links; SKEL_EDGES = data.skel_edges; DEF_BODY = data.default_body; DEF_HEAD = data.default_head;
  BASE_BONES = STANDING_BONES; BONES = {}; Object.keys(BASE_BONES).forEach(k => { BONES[k] = [...BASE_BONES[k]]; });
  initBodyCapsulesFromDefault(); buildDefaultCharacterBuffers(); refreshFiles(); fitCamera();
}
async function refreshFiles() {
  const res = await fetch('/mdl/api/list_files'); const data = await res.json();
  const opts = (data.files || []).map(f => `<option value="${f.path}">${f.name} (${f.size})</option>`).join('');
  document.getElementById('quickFileList').innerHTML = `<option value="">Select .xml / .obj (${(data.files||[]).length})</option>` + opts;
  const mSel = document.getElementById('mergeFileList');
  if (mSel) mSel.innerHTML = `<option value="">Add 2nd Armor / Weapon from SF2 (${(data.files||[]).length})</option>` + opts;
  document.getElementById('comboFileList').innerHTML = `<option value="">Select Custom Head XML / 2nd Armor...</option>` + opts;
}
function mergeExtraModel(extraModel, rawName) {
  if (!extraModel || !extraModel.nodes || !extraModel.nodes.length) {
    return setStatus('Is file mein koi custom mesh/nodes nahi mile (sirf body capsules the).');
  }
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const baseLabel = (rawName || 'ExtraPart').replace(/\.(xml|obj)$/i, '');
  const partLabel = `${baseLabel}_${PART_COUNTER++}`;
  const pref = `m${PART_COUNTER}_`;
  const renameMap = new Map();
  extraModel.nodes.forEach(n => {
    const newName = pref + n.name;
    renameMap.set(n.name, newName);
    MODEL.nodes.push({
      name: newName, type: n.type || 'MacroNode', x: n.x, y: n.y, z: n.z,
      mass: n.mass ?? 1.0, fixed: !!n.fixed, cloth: !!n.cloth, attenuation: n.attenuation ?? 0.35,
      children: (n.children || []).map(c => renameMap.get(c) || c),
      lcc: n.lcc || [], part: partLabel, rig_override: n.rig_override || ''
    });
  });
  (extraModel.edges || []).forEach((e, i) => {
    const e1 = renameMap.get(e.end1) || e.end1, e2 = renameMap.get(e.end2) || e.end2;
    MODEL.edges.push({ name: `${pref}${e.name || ('Edge' + i)}`, end1: e1, end2: e2, collisible: !!e.collisible });
  });
  (extraModel.tris || []).forEach((t, i) => {
    const n1 = renameMap.get(t.n1) || t.n1, n2 = renameMap.get(t.n2) || t.n2, n3 = renameMap.get(t.n3) || t.n3;
    // Skip default foot/hand base triangles if they only connect skeleton bones
    if (!renameMap.has(t.n1) && !renameMap.has(t.n2) && !renameMap.has(t.n3)) return;
    MODEL.tris.push({ name: `${pref}${t.name || ('Tri' + i)}`, n1, n2, n3 });
  });
  ACTIVE_PART = partLabel; SELECTED_INDICES = [];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Merged "${partLabel}" (${extraModel.nodes.length} dots)! Ab Snap Part ya Sliders se adjust karein.`);
}
async function onQuickLoad(path) {
  if (!path) return;
  const res = await fetch('/mdl/api/load_path?path=' + encodeURIComponent(path) + '&pose=' + POSE_MODE);
  const data = await res.json(); if (data.error) return setStatus('Error: ' + data.error);
  MODEL = data.model; UNDO_STACK = []; SELECTED_INDICES = []; HIDDEN_PARTS = new Set(); FLAG_CONFIGS = {};
  ACTIVE_PART = data.name || 'ALL'; XF_BASE = null; resetXfSlidersUI();
  const syncedCaps = syncImportedCapsulesToEditor(MODEL);
  document.getElementById('modelName').value = data.name || 'model';
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Loaded ${data.name}: ${MODEL.nodes.length} dots, ${MODEL.tris.length} tris` + (syncedCaps ? ` + ${syncedCaps} editable capsules!` : '.'));
}
async function onQuickMerge() {
  const path = document.getElementById('mergeFileList')?.value;
  if (!path) return setStatus('Pehle "+ Merge Extra" list se koi armor ya weapon file chunein!');
  const res = await fetch('/mdl/api/load_path?path=' + encodeURIComponent(path) + '&pose=' + POSE_MODE);
  const data = await res.json(); if (data.error) return setStatus('Merge Error: ' + data.error);
  mergeExtraModel(data.model, data.name || 'Merged');
}
async function onPickXml(appendMode = false) {
  const inp = document.getElementById(appendMode ? 'xmlAddPicker' : 'xmlPicker');
  const f = (inp.files || [])[0]; if (!f) return;
  const partNm = f.name.replace(/\.xml$/i, '');
  const res = await fetch('/mdl/api/parse_xml?pose=' + POSE_MODE + '&part=' + encodeURIComponent(partNm), { method: 'POST', body: await f.text() });
  const data = await res.json(); if (data.error) return setStatus('XML Error: ' + data.error);
  inp.value = '';
  if (appendMode) {
    mergeExtraModel(data.model, partNm);
    return;
  }
  MODEL = data.model; UNDO_STACK = []; SELECTED_INDICES = []; HIDDEN_PARTS = new Set(); FLAG_CONFIGS = {};
  ACTIVE_PART = partNm; XF_BASE = null; resetXfSlidersUI();
  const syncedCaps = syncImportedCapsulesToEditor(MODEL);
  document.getElementById('modelName').value = partNm;
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Imported ${f.name} (${MODEL.nodes.length} dots` + (syncedCaps ? `, ${syncedCaps} editable capsules` : '') + ')!');
}
async function onPickObj(appendMode) {
  const inp = document.getElementById(appendMode ? 'objAddPicker' : 'objPicker'), f = (inp.files || [])[0]; if (!f) return;
  const pName = f.name.replace(/\.obj$/i, '') + (appendMode ? ('_' + PART_COUNTER++) : '');
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + (appendMode ? ('A' + PART_COUNTER) : '');
  const res = await fetch('/mdl/api/parse_obj?prefix=' + encodeURIComponent(pref) + '&part=' + encodeURIComponent(pName), { method: 'POST', body: await f.text() });
  const data = await res.json(); if (data.error) return setStatus('OBJ Error: ' + data.error);
  XF_BASE = null; resetXfSlidersUI();
  if (appendMode) { pushUndo(); MODEL.nodes.push(...data.model.nodes); MODEL.tris.push(...data.model.tris); ACTIVE_PART = pName; }
  else { MODEL = data.model; UNDO_STACK = []; SELECTED_INDICES = []; ACTIVE_PART = pName; ORIG_MODEL_CAPS = null; initBodyCapsulesFromDefault(); document.getElementById('modelName').value = f.name.replace(/\.obj$/i, ''); }
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`${appendMode ? 'Added' : 'Imported'} OBJ ${f.name} (${data.model.nodes.length} dots)!`);
}
async function onLoadComboPath(path) {
  if (!path) return;
  const res = await fetch('/mdl/api/load_path?path=' + encodeURIComponent(path) + '&pose=' + POSE_MODE);
  const data = await res.json(); if (data.error) return setStatus('Combo Error: ' + data.error);
  COMBO_MODEL = data.model; if (/head|helm|nona|nonna/i.test(data.name)) document.getElementById('lyDefHead').checked = false;
  rebuildComboBuffers(); renderGL(); setStatus(`Combo loaded: ${data.name} (Green overlay) — Check Collar & Head gap!`);
}
async function onPickComboFile() {
  const f = (document.getElementById('comboPicker').files || [])[0]; if (!f) return;
  const url = f.name.toLowerCase().endsWith('.obj') ? '/mdl/api/parse_obj?prefix=cb' : ('/mdl/api/parse_xml?pose=' + POSE_MODE);
  const res = await fetch(url, { method: 'POST', body: await f.text() });
  const data = await res.json(); if (data.error) return setStatus('Combo Error: ' + data.error);
  COMBO_MODEL = data.model; if (/head|helm|nona|nonna/i.test(f.name)) document.getElementById('lyDefHead').checked = false;
  rebuildComboBuffers(); renderGL(); setStatus(`Combo loaded: ${f.name}!`);
}
function clearCombo() { COMBO_MODEL = null; document.getElementById('lyDefHead').checked = true; rebuildComboBuffers(); renderGL(); }

function getClothOpts() {
  return {
    mass: parseFloat(document.getElementById('clMass').value) || 0.08,
    attenuation: parseFloat(document.getElementById('clAtten').value) || 0.35,
    auto_edges: document.getElementById('clAutoEdges').checked,
    auto_root_pin: document.getElementById('clRootPin').checked,
    edge_repeats: parseInt(document.getElementById('clRepeats').value) || 3,
    export_capsules: document.getElementById('expCapsChk').checked,
    merge_default_body: document.getElementById('mergeDefBodyChk').checked,
    merge_default_pants: document.getElementById('mergeDefPantsChk').checked
  };
}
async function exportXml(saveDirect) {
  const mname = document.getElementById('modelName').value.trim() || 'custom_model';
  if (!MODEL.nodes.length && !document.getElementById('mergeDefBodyChk').checked && !document.getElementById('mergeDefHeadChk')?.checked) return alert('Pehle model ya shape banayein!');
  setStatus('Building SF2 XML (Per-Capsule Sizes + LCC + 3x Cloth)...');
  const res = await fetch('/mdl/api/export_xml', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model: MODEL, name: mname, pose: POSE_MODE,
      rig_mode: document.getElementById('rigMode').value,
      cloth_opts: getClothOpts(),
      body_parts: getBodyPartsState(),
      body_capsules: BODY_CAPS,
      head_opts: getHeadOpts(),
      compact: document.getElementById('compactXml').checked,
      save_direct: saveDirect
    })
  });
  const data = await res.json(); if (data.error) return setStatus('Export Error: ' + data.error);
  if (saveDirect) { refreshFiles(); return setStatus(data.status); }
  const blob = new Blob([data.xml], { type: 'application/xml' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = mname.endsWith('.xml') ? mname : (mname + '.xml'); a.click();
  setStatus(data.status || `Exported ${a.download}!`);
}
async function previewXml() {
  const res = await fetch('/mdl/api/export_xml', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model: MODEL, name: document.getElementById('modelName').value.trim() || 'custom_model',
      pose: POSE_MODE, rig_mode: document.getElementById('rigMode').value,
      cloth_opts: getClothOpts(), body_parts: getBodyPartsState(), body_capsules: BODY_CAPS, head_opts: getHeadOpts(),
      compact: document.getElementById('compactXml').checked, save_direct: false
    })
  });
  const data = await res.json(); document.getElementById('xmlPreview').textContent = (data.xml || '').slice(0, 6000);
}
async function stopServer() {
  if (!confirm('MDL Studio Pro v25 band karna hai?')) return;
  try { await fetch('/api/shutdown', { method: 'POST' }); } catch (e) {}
  document.getElementById('shutdownOverlay').style.display = 'flex';
}

// ========== v12 ARMOR BODY FIX + CAPSULE PRO + ROUND/EDITABLE FLAG STUDIO ==========
const JS_RIG_PROFILES = {
  CHEST:      ['NChestS_1', 'NChestF', 'NChestS_2', 'NNeck'],
  STOMACH:    ['NStomachS_1', 'NStomachF', 'NStomachS_2', 'NChest'],
  HIP:        ['NPelvisF', 'NHip_1', 'NHip_2', 'NStomach'],
  HELMET:     ['NTop', 'NHeadS_2', 'NHeadS_1', 'NHeadF'],
  UPPERARM_1: ['NShoulder_1', 'NElbow_1', 'NChestF', 'NNeck'],
  FOREARM_1:  ['NElbow_1', 'NWrist_1', 'NKnuckles_1', 'NKnucklesS_1'],
  UPPERARM_2: ['NShoulder_2', 'NElbow_2', 'NChestF', 'NNeck'],
  FOREARM_2:  ['NElbow_2', 'NWrist_2', 'NKnuckles_2', 'NKnucklesS_2'],
  THIGH_1:    ['NHip_1', 'NKnee_1', 'NPelvisF', 'NStomach'],
  SHIN_1:     ['NKnee_1', 'NAnkle_1', 'NHeel_1', 'NToe_1'],
  FOOT_1:     ['NToeS_1', 'NToe_1', 'NHeel_1', 'NAnkle_1'],
  THIGH_2:    ['NHip_2', 'NKnee_2', 'NPelvisF', 'NStomach'],
  SHIN_2:     ['NKnee_2', 'NAnkle_2', 'NHeel_2', 'NToe_2'],
  FOOT_2:     ['NToeS_2', 'NToe_2', 'NHeel_2', 'NAnkle_2'],
};

function tetVolJS(p1, p2, p3, p4) {
  const ux = p2[0]-p1[0], uy = p2[1]-p1[1], uz = p2[2]-p1[2];
  const vx = p3[0]-p1[0], vy = p3[1]-p1[1], vz = p3[2]-p1[2];
  const wx = p4[0]-p1[0], wy = p4[1]-p1[1], wz = p4[2]-p1[2];
  return (ux*(vy*wz - vz*wy) - uy*(vx*wz - vz*wx) + uz*(vx*wy - vy*wx)) / 6.0;
}

function remapPointBetweenPoses(pos, fromBones, toBones, rigOverride = '') {
  let prof = 'CHEST';
  if (JS_RIG_PROFILES[rigOverride]) prof = rigOverride;
  else if (rigOverride === 'NHead' || rigOverride === 'NTop') prof = 'HELMET';
  else if (fromBones.NChest && fromBones.NStomach) {
    if (pos[1] >= fromBones.NChest[1] - 6) prof = 'CHEST';
    else if (pos[1] >= fromBones.NStomach[1] - 8) prof = 'STOMACH';
    else prof = 'HIP';
  }
  const ch = JS_RIG_PROFILES[prof];
  if (!ch || !ch.every(c => fromBones[c] && toBones[c])) return pos;
  const p1 = fromBones[ch[0]], p2 = fromBones[ch[1]], p3 = fromBones[ch[2]], p4 = fromBones[ch[3]];
  const vol = tetVolJS(p1, p2, p3, p4);
  if (Math.abs(vol) < 1e-6) return pos;
  const lcc = [
    tetVolJS(pos, p2, p3, p4) / vol,
    tetVolJS(p1, pos, p3, p4) / vol,
    tetVolJS(p1, p2, pos, p4) / vol,
    tetVolJS(p1, p2, p3, pos) / vol,
  ];
  const sum = lcc[0]+lcc[1]+lcc[2]+lcc[3];
  if (Math.abs(sum) < 1e-6) return pos;
  let ax = 0, ay = 0, az = 0;
  for (let k = 0; k < 4; k++) {
    const w = lcc[k] / sum, b = toBones[ch[k]];
    ax += b[0]*w; ay += b[1]*w; az += b[2]*w;
  }
  return [ax, ay, az];
}

function buildCurrentNodeMap() {
  const m = Object.assign({}, BONES);
  MODEL.nodes.forEach((n, idx) => { m[n.name] = computeAnimatedNodePos(n, idx); });
  return m;
}
function buildCurrentEdgeLookup() {
  const eLook = Object.assign({}, SKEL_EDGES);
  (MODEL.edges || []).forEach(e => { if (e.name && e.end1 && e.end2) eLook[e.name] = [e.end1, e.end2]; });
  return eLook;
}

function rebuildActiveCapsulesBuffer(existingNodeMap = null) {
  const bp = getBodyPartsState();
  const gSc = bp.global_scale || 1.0;
  const scaleMap = {
    chest: bp.chest_scale*gSc, stomach: bp.stomach_scale*gSc,
    arm_1: bp.arm_scale*gSc, arm_2: bp.arm_scale*gSc,
    leg_1: bp.leg_scale*gSc, leg_2: bp.leg_scale*gSc,
    custom: gSc
  };
  const nMap = existingNodeMap || buildCurrentNodeMap();
  const eLook = buildCurrentEdgeLookup();
  const bcP = [], bcN = [], scP = [], scN = [];
  const mirIdx = document.getElementById('capMirrorLR').checked ? findMirrorCapIndex(SELECTED_CAP_IDX) : -1;

  BODY_CAPS.forEach((c, idx) => {
    if (!c.on) return;
    const cat = classifyCapJS(c.edge);
    if (!bp[cat]) return;
    const sc = scaleMap[cat] || 1.0;
    const pair = eLook[c.edge];
    if (pair && nMap[pair[0]] && nMap[pair[1]]) {
      const isHighlight = (CURRENT_TOOL === 'pickcap' || document.getElementById('tab-capsules').classList.contains('active')) && (idx === SELECTED_CAP_IDX || idx === mirIdx);
      if (isHighlight) addShadedCapsule(scP, scN, nMap[pair[0]], nMap[pair[1]], c.r1*sc*1.03, c.r2*sc*1.03, c.m1, c.m2);
      else addShadedCapsule(bcP, bcN, nMap[pair[0]], nMap[pair[1]], c.r1*sc, c.r2*sc, c.m1, c.m2);
    }
  });
  gpuBuffers.defBodyCaps = makeBuf(bcP, bcN);
  gpuBuffers.selBodyCap = makeBuf(scP, scN);
}

function updateCapSourceUI() {
  const el = document.getElementById('capSourceBadge');
  if (!el) return;
  const onCnt = BODY_CAPS.filter(c => c.on).length;
  if (CAPS_FROM_MODEL) {
    el.style.color = '#38bdf8';
    el.textContent = `Body: Loaded Armor (${onCnt}/${BODY_CAPS.length} Blue Caps — Default Hidden)`;
  } else {
    el.style.color = '#fbbf24';
    el.textContent = `Body: Default SF2 (${onCnt}/${BODY_CAPS.length} Orange Caps)`;
  }
}

function syncImportedCapsulesToEditor(m) {
  if (m && Array.isArray(m.capsules) && m.capsules.length > 0) {
    BODY_CAPS = m.capsules.map(c => ({
      name: c.name || ('Capsule_' + c.edge),
      edge: c.edge,
      r1: Number(c.r1) || 6,
      r2: Number(c.r2) || Number(c.r1) || 6,
      m1: Number(c.m1) || 0,
      m2: Number(c.m2) || 0,
      on: true
    }));
    ORIG_MODEL_CAPS = JSON.parse(JSON.stringify(BODY_CAPS));
    CAPS_FROM_MODEL = true;
    m.capsules = [];
    SELECTED_CAP_IDX = 0;
    document.getElementById('mergeDefBodyChk').checked = true;
    document.getElementById('capGroupFilter').value = 'ALL';
    refreshCapsuleDropdown();
    syncSelectedCapUI();
    updateCapSourceUI();
    buildDefaultCharacterBuffers();
    return BODY_CAPS.length;
  } else {
    // Imported XML had NO capsules (e.g. bare armor/flag mesh) -> attach Default SF2 Body automatically!
    ORIG_MODEL_CAPS = null;
    initBodyCapsulesFromDefault();
    document.getElementById('mergeDefBodyChk').checked = ['AUTO_ARMOR','AUTO_FULL_BODY','CHEST','STOMACH','HIP'].includes(document.getElementById('rigMode').value);
    buildDefaultCharacterBuffers();
    return 0;
  }
}

function restoreLoadedArmorCaps() {
  if (!ORIG_MODEL_CAPS || !ORIG_MODEL_CAPS.length) return setStatus('Abhi koi loaded armor XML capsules nahi hain (Default body active hai).');
  pushUndo();
  BODY_CAPS = JSON.parse(JSON.stringify(ORIG_MODEL_CAPS));
  CAPS_FROM_MODEL = true;
  ['bpGlobalScale','bpChestScale','bpStomachScale','bpArmScale','bpLegScale'].forEach(id => { const el = document.getElementById(id); if (el) el.value = '1.0'; });
  ['bpChest','bpStomach','bpArm1','bpArm2','bpLeg1','bpLeg2'].forEach(id => { document.getElementById(id).checked = true; });
  SELECTED_CAP_IDX = 0;
  refreshCapsuleDropdown(); syncSelectedCapUI(); updateCapSourceUI(); onBodyPartsChange();
  setStatus(`Restored original Loaded Armor Body (${BODY_CAPS.length} blue capsules)!`);
}

function useDefaultSf2Body() {
  pushUndo();
  ['bpGlobalScale','bpChestScale','bpStomachScale','bpArmScale','bpLegScale'].forEach(id => { const el = document.getElementById(id); if (el) el.value = '1.0'; });
  ['bpChest','bpStomach','bpArm1','bpArm2','bpLeg1','bpLeg2'].forEach(id => { document.getElementById(id).checked = true; });
  initBodyCapsulesFromDefault();
  document.getElementById('mergeDefBodyChk').checked = true;
  onBodyPartsChange();
  setStatus('Switched to Default SF2 Body (82 orange capsules attached to your armor)!');
}

function bumpGlobalCapScale(delta) {
  const el = document.getElementById('bpGlobalScale');
  if (!el) return;
  const nxt = Math.max(0.4, Math.min(2.2, (parseFloat(el.value) || 1.0) + delta));
  el.value = nxt.toFixed(2);
  onBodyPartsChange();
}

function scaleCapsuleGroup(mult) {
  const filt = document.getElementById('capGroupFilter').value;
  pushUndo();
  let count = 0;
  BODY_CAPS.forEach(c => {
    if (filt === 'ALL' || capSubGroup(c.edge) === filt) {
      c.r1 = Math.max(0.5, Math.min(45, +(c.r1 * mult).toFixed(2)));
      c.r2 = Math.max(0.5, Math.min(45, +(c.r2 * mult).toFixed(2)));
      count++;
    }
  });
  syncSelectedCapUI(); refreshCapsuleDropdown(); buildDefaultCharacterBuffers(); renderGL();
  setStatus(`Scaled ${count} capsules (${filt}) by ${Math.round(mult * 100)}%!`);
}

function toggleCapsuleGroup(state) {
  const filt = document.getElementById('capGroupFilter').value;
  pushUndo();
  let count = 0;
  BODY_CAPS.forEach(c => {
    if (filt === 'ALL' || capSubGroup(c.edge) === filt) { c.on = !!state; count++; }
  });
  syncSelectedCapUI(); refreshCapsuleDropdown(); updateCapSourceUI(); buildDefaultCharacterBuffers(); renderGL();
  setStatus(`Set ${count} capsules (${filt}) -> ${state ? 'ON' : 'OFF'}!`);
}

function resetSingleCapsule() {
  const c = BODY_CAPS[SELECTED_CAP_IDX];
  if (!c) return;
  const resetOne = (idx) => {
    const item = BODY_CAPS[idx]; if (!item) return;
    if (CAPS_FROM_MODEL && ORIG_MODEL_CAPS && ORIG_MODEL_CAPS[idx]) {
      const o = ORIG_MODEL_CAPS[idx];
      item.r1 = o.r1; item.r2 = o.r2; item.m1 = o.m1; item.m2 = o.m2; item.on = true;
      return;
    }
    const def = (DEF_BODY?.caps || []).find(d => d[0] === item.name) || (DEF_BODY?.caps || []).find(d => d[1] === item.edge);
    if (def) { item.r1 = Number(def[2]); item.r2 = Number(def[3]); item.m1 = Number(def[4]); item.m2 = Number(def[5]); item.on = true; }
  };
  pushUndo();
  resetOne(SELECTED_CAP_IDX);
  if (document.getElementById('capMirrorLR').checked) {
    const mi = findMirrorCapIndex(SELECTED_CAP_IDX);
    if (mi !== -1) resetOne(mi);
  }
  syncSelectedCapUI(); refreshCapsuleDropdown(); buildDefaultCharacterBuffers(); renderGL();
  setStatus(`Reset capsule ${c.name} to original size!`);
}

function applyBodyPreset(kind) {
  pushUndo();
  const setVal = (id, v) => { const el = document.getElementById(id); if (el) el.value = String(v); };
  if (kind === 'slim') {
    setVal('bpGlobalScale', '0.85'); setVal('bpChestScale', '0.90'); setVal('bpStomachScale', '0.85'); setVal('bpArmScale', '0.85'); setVal('bpLegScale', '0.90');
  } else if (kind === 'normal') {
    setVal('bpGlobalScale', '1.00'); setVal('bpChestScale', '1.00'); setVal('bpStomachScale', '1.00'); setVal('bpArmScale', '1.00'); setVal('bpLegScale', '1.00');
  } else if (kind === 'heavy') {
    setVal('bpGlobalScale', '1.15'); setVal('bpChestScale', '1.25'); setVal('bpStomachScale', '1.10'); setVal('bpArmScale', '1.15'); setVal('bpLegScale', '1.10');
  } else if (kind === 'titan') {
    setVal('bpGlobalScale', '1.40'); setVal('bpChestScale', '1.35'); setVal('bpStomachScale', '1.25'); setVal('bpArmScale', '1.35'); setVal('bpLegScale', '1.25');
  }
  onBodyPartsChange();
  setStatus(`Applied Body Capsule Preset: ${kind.toUpperCase()}!`);
}

// ========== ACTIVE / IMPORTED FLAG EDITOR (MOVE, ROTATE, ROUND, CURVE, WAVE, SUBDIVIDE) ==========
function nudgeActivePart(sx, sy, sz) {
  const arr = getActiveNodes(); if (!arr.length) return setStatus('Koi flag/part nahi mila! Pehle import karein ya naya flag banayein.');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const step = parseFloat(document.getElementById('flagEditStep')?.value) || 2.5;
  arr.forEach(n => { n.x += sx*step; n.y += sy*step; n.z += sz*step; n.children = []; n.lcc = []; });
  rebuildModelBuffers(); refreshSelectedNodeUI();
}

function rotateActivePart(axis, deg) {
  const arr = getActiveNodes(); if (!arr.length) return setStatus('Koi flag/part nahi mila!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const b = getBounds(arr), r = deg * Math.PI / 180, cs = Math.cos(r), sn = Math.sin(r);
  arr.forEach(n => {
    let x = n.x - b.cx, y = n.y - b.cy, z = n.z - b.cz;
    if (axis === 'y') { const nx = x*cs + z*sn, nz = -x*sn + z*cs; x = nx; z = nz; }
    else if (axis === 'x') { const ny = y*cs - z*sn, nz = y*sn + z*cs; y = ny; z = nz; }
    else { const nx = x*cs - y*sn, ny = x*sn + y*cs; x = nx; y = ny; }
    n.x = b.cx + x; n.y = b.cy + y; n.z = b.cz + z;
    n.children = []; n.lcc = [];
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
}

function roundActiveFlagCorners() {
  const arr = getActiveNodes(); if (arr.length < 4) return setStatus('Round karne ke liye kam se kam 4 dots wala flag/part chahiye!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const targetNames = new Set(arr.map(n => n.name));
  const byName = {}, adj = new Map(), edgeCnt = new Map();
  MODEL.nodes.forEach(n => { byName[n.name] = n; adj.set(n.name, new Set()); });
  MODEL.tris.forEach(t => {
    if (!targetNames.has(t.n1) || !targetNames.has(t.n2) || !targetNames.has(t.n3)) return;
    [[t.n1,t.n2],[t.n2,t.n3],[t.n3,t.n1]].forEach(([a,b]) => {
      const key = a < b ? `${a}|${b}` : `${b}|${a}`;
      edgeCnt.set(key, (edgeCnt.get(key) || 0) + 1);
      adj.get(a).add(b); adj.get(b).add(a);
    });
  });
  const border = new Set();
  edgeCnt.forEach((cnt, key) => { if (cnt === 1) { const [a, b] = key.split('|'); border.add(a); border.add(b); } });
  const b = getBounds(arr);
  const rx = Math.max(1e-3, (b.maxX - b.minX) * 0.5);
  const ry = Math.max(1e-3, (b.maxY - b.minY) * 0.5);
  const rz = Math.max(1e-3, (b.maxZ - b.minZ) * 0.5);
  // Pick the 2 widest axes of the flag plane so corners get smoothly pulled into a round/oval contour
  const spans = [{k:'x',r:rx,c:b.cx},{k:'y',r:ry,c:b.cy},{k:'z',r:rz,c:b.cz}].sort((a,b) => b.r - a.r);
  const a1 = spans[0], a2 = spans[1];

  // Pass 1: pull sharp outer corners radially toward an ellipse contour
  arr.forEach(n => {
    const u = (n[a1.k] - a1.c) / a1.r;
    const v = (n[a2.k] - a2.c) / a2.r;
    const rad = Math.hypot(u, v);
    if (rad > 1.0) {
      const pull = 1.0 - (1.0 - 1.0 / rad) * 0.65;
      n[a1.k] = a1.c + (n[a1.k] - a1.c) * pull;
      n[a2.k] = a2.c + (n[a2.k] - a2.c) * pull;
    }
    n.children = []; n.lcc = [];
  });
  // Pass 2: smooth boundary loop so corners curve smoothly
  for (let it = 0; it < 2; it++) {
    const next = {};
    arr.forEach(n => {
      const nbs = Array.from(adj.get(n.name) || []).filter(nm => targetNames.has(nm));
      if (nbs.length < 2) return;
      const bNbs = border.has(n.name) ? nbs.filter(nm => border.has(nm)) : nbs;
      const useNbs = bNbs.length >= 2 ? bNbs : nbs;
      let ax = 0, ay = 0, az = 0;
      useNbs.forEach(nm => { ax += byName[nm].x; ay += byName[nm].y; az += byName[nm].z; });
      const w = border.has(n.name) ? 0.42 : 0.20;
      next[n.name] = [n.x*(1-w)+(ax/useNbs.length)*w, n.y*(1-w)+(ay/useNbs.length)*w, n.z*(1-w)+(az/useNbs.length)*w];
    });
    Object.keys(next).forEach(nm => { byName[nm].x = next[nm][0]; byName[nm].y = next[nm][1]; byName[nm].z = next[nm][2]; });
  }
  rebuildModelBuffers();
  setStatus('Rounded flag corners & smoothed edges (aur gol karne ke liye dobara tap karein)!');
}

function bendActiveFlag(angleDeg) {
  const arr = getActiveNodes(); if (arr.length < 3) return setStatus('Curve karne ke liye flag/part chahiye!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const b = getBounds(arr);
  const spX = b.maxX - b.minX, spY = b.maxY - b.minY, spZ = b.maxZ - b.minZ;
  let ax = document.getElementById('flagBendAxis')?.value || 'auto';
  if (ax === 'auto') {
    // Bend along the widest horizontal axis, deflecting along the thinnest axis
    ax = (spZ >= spX) ? 'z' : 'x';
  }
  let defAx = 'x';
  if (ax === 'z') defAx = (spX <= spY) ? 'x' : 'y';
  else if (ax === 'x') defAx = (spZ <= spY) ? 'z' : 'y';
  else defAx = (spZ <= spX) ? 'z' : 'x';

  const span = Math.max(1e-3, ax === 'x' ? spX : (ax === 'y' ? spY : spZ));
  const cMain = ax === 'x' ? b.cx : (ax === 'y' ? b.cy : b.cz);
  const cDef = defAx === 'x' ? b.cx : (defAx === 'y' ? b.cy : b.cz);
  const radTot = angleDeg * Math.PI / 180;
  const R = span / Math.max(0.05, Math.abs(radTot));
  const sgn = radTot >= 0 ? 1 : -1;

  arr.forEach(n => {
    const t = n[ax] - cMain;
    const th = (t / span) * radTot;
    const d0 = n[defAx] - cDef;
    const rEff = R + sgn * d0;
    n[ax] = cMain + sgn * rEff * Math.sin(Math.abs(th)) * (th >= 0 ? 1 : -1);
    n[defAx] = cDef + d0 + sgn * (R - R * Math.cos(th));
    n.children = []; n.lcc = [];
  });
  rebuildModelBuffers();
  setStatus(`Curved active flag (${angleDeg > 0 ? '+' : ''}${angleDeg}° arc)!`);
}

function waveActiveFlag() {
  const arr = getActiveNodes(); if (arr.length < 4) return setStatus('Wave ke liye flag/part chahiye!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const b = getBounds(arr);
  const spX = b.maxX - b.minX, spY = b.maxY - b.minY, spZ = b.maxZ - b.minZ;
  const spans = [{k:'x',s:spX,min:b.minX},{k:'y',s:spY,min:b.minY},{k:'z',s:spZ,min:b.minZ}].sort((a,b) => b.s - a.s);
  const uAx = spans[0], vAx = spans[1], nAx = spans[2];
  arr.forEach(n => {
    const u = (n[uAx.k] - uAx.min) / Math.max(1e-3, uAx.s);
    const v = (n[vAx.k] - vAx.min) / Math.max(1e-3, vAx.s);
    const amp = 2.6 * (0.35 + 0.65 * v);
    n[nAx.k] += Math.sin(u * Math.PI * 2.2 + v * Math.PI * 1.4) * amp;
    n.children = []; n.lcc = [];
  });
  rebuildModelBuffers();
  setStatus('Added smooth wind-wave ripple to active flag!');
}

function subdivideAndRoundActive() {
  const arr = getActiveNodes(); if (!arr.length) return setStatus('Koi flag/part nahi mila!');
  const targetNames = new Set(arr.map(n => n.name));
  const partTris = MODEL.tris.filter(t => targetNames.has(t.n1) && targetNames.has(t.n2) && targetNames.has(t.n3));
  if (!partTris.length) return setStatus('Is part mein koi triangle nahi hai!');
  if (partTris.length > 350) { smoothRoundify(2); return; }

  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const byName = {}; MODEL.nodes.forEach(n => { byName[n.name] = n; });
  const midCache = new Map();
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'S' + (PART_COUNTER++) + '_';
  let midCnt = 1;
  const getMid = (aNm, bNm) => {
    const key = aNm < bNm ? `${aNm}|${bNm}` : `${bNm}|${aNm}`;
    if (midCache.has(key)) return midCache.get(key);
    const a = byName[aNm], b = byName[bNm];
    const isCl = !!(a.cloth || b.cloth);
    const nn = {
      name: `${pref}N${midCnt++}`, type: isCl ? 'Node' : 'MacroNode',
      x: (a.x+b.x)*0.5, y: (a.y+b.y)*0.5, z: (a.z+b.z)*0.5,
      mass: isCl ? (parseFloat(document.getElementById('clMass').value)||0.08) : 1.0,
      fixed: false, cloth: isCl, attenuation: parseFloat(document.getElementById('clAtten').value)||0.35,
      children: [], lcc: [], part: a.part || 'Main', rig_override: a.rig_override || 'CHEST'
    };
    MODEL.nodes.push(nn); byName[nn.name] = nn; midCache.set(key, nn.name);
    return nn.name;
  };
  const keepTris = MODEL.tris.filter(t => !(targetNames.has(t.n1) && targetNames.has(t.n2) && targetNames.has(t.n3)));
  let tIdx = 1;
  partTris.forEach(t => {
    const ab = getMid(t.n1, t.n2), bc = getMid(t.n2, t.n3), ca = getMid(t.n3, t.n1);
    keepTris.push(
      { name: `${pref}T${tIdx++}`, n1: t.n1, n2: ab, n3: ca },
      { name: `${pref}T${tIdx++}`, n1: ab, n2: t.n2, n3: bc },
      { name: `${pref}T${tIdx++}`, n1: ca, n2: bc, n3: t.n3 },
      { name: `${pref}T${tIdx++}`, n1: ab, n2: bc, n3: ca }
    );
  });
  MODEL.tris = keepTris;
  MODEL.nodes.forEach(n => { if (targetNames.has(n.name)) { n.children = []; n.lcc = []; } });
  refreshPartDropdown();
  roundActiveFlagCorners();
  setStatus(`Subdivided & rounded flag cleanly (${MODEL.nodes.length} dots, ${MODEL.tris.length} tris)!`);
}

function autoFlagClothActive() {
  const arr = getActiveNodes(); if (arr.length < 3) return;
  pushUndo();
  const b = getBounds(arr);
  const clMass = parseFloat(document.getElementById('clMass').value) || 0.08;
  const clAtten = parseFloat(document.getElementById('clAtten').value) || 0.35;
  // Pin the front/inner edge closest to character's back (highest Z), make outer trailing side cloth=1
  const zThresh = b.maxZ - Math.max(3.5, (b.maxZ - b.minZ) * 0.22);
  let clCnt = 0;
  arr.forEach(n => {
    if (n.z >= zThresh) { n.cloth = false; n.mass = 1.0; n.rig_override = 'CHEST'; }
    else { n.cloth = true; n.mass = clMass; n.attenuation = clAtten; clCnt++; }
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Auto Flag Cloth applied: ${arr.length - clCnt} pinned to pole/back, ${clCnt} waving cloth!`);
}

function lockActivePartToChest() {
  const arr = getActiveNodes(); if (!arr.length) return;
  pushUndo();
  arr.forEach(n => { if (!n.cloth) { n.rig_override = 'CHEST'; n.children = []; n.lcc = []; } });
  rebuildModelBuffers();
  setStatus(`Locked ${arr.length} dots of active part to CHEST bone!`);
}

// ========== v13 PRECISION DOT HELPERS + SNAP ZONES ==========
function focusSelectedDot() {
  if (!SELECTED_INDICES.length) return setStatus('Pehle Pick Dot se koi point select karein!');
  const n = MODEL.nodes[SELECTED_INDICES[0]]; if (!n) return;
  cam.tx = n.x; cam.ty = n.y; cam.tz = n.z; cam.dist = Math.min(cam.dist, 95);
  renderGL();
  setStatus(`Zoomed onto ${n.name} — ab 0.1 micro-step se barik edit karein!`);
}

function selectActivePartDots() {
  SELECTED_INDICES = [];
  MODEL.nodes.forEach((n, i) => {
    const pt = n.part || 'Main';
    if (HIDDEN_PARTS.has(pt)) return;
    if (ACTIVE_PART === 'ALL' || pt === ACTIVE_PART) SELECTED_INDICES.push(i);
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Selected ${SELECTED_INDICES.length} dots of ${ACTIVE_PART}!`);
}

function growDotSelection() {
  if (!SELECTED_INDICES.length) return setStatus('Pehle 1+ dot select karein!');
  const nameToIdx = new Map();
  MODEL.nodes.forEach((n, i) => nameToIdx.set(n.name, i));
  const curNames = new Set(SELECTED_INDICES.map(i => MODEL.nodes[i]?.name).filter(Boolean));
  const nextSet = new Set(SELECTED_INDICES);
  MODEL.tris.forEach(t => {
    const hit = curNames.has(t.n1) || curNames.has(t.n2) || curNames.has(t.n3);
    if (hit) {
      [t.n1, t.n2, t.n3].forEach(nm => { const idx = nameToIdx.get(nm); if (idx !== undefined) nextSet.add(idx); });
    }
  });
  MODEL.edges.forEach(e => {
    if (curNames.has(e.end1) || curNames.has(e.end2)) {
      [e.end1, e.end2].forEach(nm => { const idx = nameToIdx.get(nm); if (idx !== undefined) nextSet.add(idx); });
    }
  });
  SELECTED_INDICES = Array.from(nextSet);
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Expanded selection to ${SELECTED_INDICES.length} connected dots!`);
}

function selectClothDotsInPart() {
  SELECTED_INDICES = [];
  MODEL.nodes.forEach((n, i) => {
    const pt = n.part || 'Main';
    if (HIDDEN_PARTS.has(pt)) return;
    if ((ACTIVE_PART === 'ALL' || pt === ACTIVE_PART) && n.cloth) SELECTED_INDICES.push(i);
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Selected ${SELECTED_INDICES.length} Cloth dots in ${ACTIVE_PART}!`);
}

function flattenSelectedDots(axis) {
  if (SELECTED_INDICES.length < 2) return setStatus('Flatten ke liye Multi-Pick se 2+ dots select karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  let sum = 0;
  SELECTED_INDICES.forEach(i => { sum += MODEL.nodes[i][axis]; });
  const avg = sum / SELECTED_INDICES.length;
  SELECTED_INDICES.forEach(i => { MODEL.nodes[i][axis] = avg; MODEL.nodes[i].children = []; MODEL.nodes[i].lcc = []; });
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Aligned ${SELECTED_INDICES.length} dots flat on ${axis.toUpperCase()} = ${avg.toFixed(2)}!`);
}

function smoothSelectedDots() {
  if (!SELECTED_INDICES.length) return setStatus('Pehle 1+ dot select karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const byName = {}, adj = new Map();
  MODEL.nodes.forEach(n => { byName[n.name] = n; adj.set(n.name, new Set()); });
  MODEL.tris.forEach(t => {
    if (adj.has(t.n1) && adj.has(t.n2) && adj.has(t.n3)) {
      adj.get(t.n1).add(t.n2); adj.get(t.n1).add(t.n3);
      adj.get(t.n2).add(t.n1); adj.get(t.n2).add(t.n3);
      adj.get(t.n3).add(t.n1); adj.get(t.n3).add(t.n2);
    }
  });
  const next = {};
  SELECTED_INDICES.forEach(i => {
    const n = MODEL.nodes[i]; if (!n) return;
    const nbs = Array.from(adj.get(n.name) || []).filter(nm => byName[nm]);
    if (nbs.length < 2) return;
    let ax = 0, ay = 0, az = 0;
    nbs.forEach(nm => { ax += byName[nm].x; ay += byName[nm].y; az += byName[nm].z; });
    next[n.name] = [n.x*0.5 + (ax/nbs.length)*0.5, n.y*0.5 + (ay/nbs.length)*0.5, n.z*0.5 + (az/nbs.length)*0.5];
  });
  Object.keys(next).forEach(nm => {
    byName[nm].x = next[nm][0]; byName[nm].y = next[nm][1]; byName[nm].z = next[nm][2];
    byName[nm].children = []; byName[nm].lcc = [];
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Smoothed ${Object.keys(next).length} selected dot(s)!`);
}

function splitSelectedEdge() {
  if (SELECTED_INDICES.length !== 2) return setStatus('Split Edge ke liye Multi-Pick se exactly 2 connected dots select karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const a = MODEL.nodes[SELECTED_INDICES[0]], b = MODEL.nodes[SELECTED_INDICES[1]];
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'Sp' + (PART_COUNTER++) + '_';
  const isCl = !!(a.cloth || b.cloth);
  const midNode = {
    name: `${pref}Dot`, type: isCl ? 'Node' : 'MacroNode',
    x: (a.x+b.x)*0.5, y: (a.y+b.y)*0.5, z: (a.z+b.z)*0.5,
    mass: isCl ? (parseFloat(document.getElementById('clMass').value)||0.08) : 1.0,
    fixed: false, cloth: isCl, attenuation: parseFloat(document.getElementById('clAtten').value)||0.35,
    children: [], lcc: [], part: a.part || 'Main', rig_override: a.rig_override || ''
  };
  MODEL.nodes.push(midNode);
  const newTris = [];
  let splitCnt = 0;
  MODEL.tris.forEach(t => {
    const ns = [t.n1, t.n2, t.n3];
    if (ns.includes(a.name) && ns.includes(b.name)) {
      const cName = ns.find(x => x !== a.name && x !== b.name);
      newTris.push(
        { name: `${pref}T${++splitCnt}`, n1: a.name, n2: midNode.name, n3: cName },
        { name: `${pref}T${++splitCnt}`, n1: midNode.name, n2: b.name, n3: cName }
      );
    } else newTris.push(t);
  });
  MODEL.tris = newTris;
  SELECTED_INDICES = [MODEL.nodes.length - 1];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Inserted new midpoint dot "${midNode.name}" (split ${splitCnt/2} face(s)) — ab usse manually move karein!`);
}

function snapActivePartToZone(zone) {
  const arr = getActiveNodes();
  if (!arr.length) return setStatus('Pehle koi part/armor/weapon select karein!');
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const b = getBounds(arr), ch = BASE_BONES.NChest, st = BASE_BONES.NStomach, hd = BASE_BONES.NHead;
  let target = [ch[0], ch[1] + 6, ch[2] - 18], rig = 'CHEST';
  if (zone === 'chest') { target = [ch[0], ch[1], ch[2] + 12]; rig = 'CHEST'; }
  else if (zone === 'back') { target = [ch[0], ch[1] + 6, ch[2] - 18 - (b.maxZ - b.minZ) * 0.35]; rig = 'CHEST'; }
  else if (zone === 'rhand') { target = BASE_BONES['Weapon-Node2_1'] || BASE_BONES.NWrist_1 || ch; rig = 'WEAPON_1'; }
  else if (zone === 'lhand') { target = BASE_BONES['Weapon-Node2_2'] || BASE_BONES.NWrist_2 || ch; rig = 'WEAPON_2'; }
  else if (zone === 'waist') { target = [st[0], st[1] - 16, st[2]]; rig = 'HIP'; }
  else if (zone === 'head') { target = [hd[0], hd[1] + 4, hd[2]]; rig = 'HELMET'; }
  const dx = target[0] - b.cx, dy = target[1] - b.cy, dz = target[2] - b.cz;
  arr.forEach(n => {
    n.x += dx; n.y += dy; n.z += dz;
    n.children = []; n.lcc = [];
    if (!n.cloth) n.rig_override = rig;
  });
  rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Snapped "${ACTIVE_PART}" to ${zone.toUpperCase()} & locked rig to ${rig}!`);
}

// ========== CUSTOM BACK FLAG BUILDER (11 STYLES + PER-FLAG CONFIG MEMORY!) ==========
function loadFlagConfigToUI(cfg) {
  if (!cfg) return;
  const set = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.value = String(v); };
  set('flagStyle', cfg.style); set('flagPinMode', cfg.pinMode); set('flagGrid', cfg.grid);
  set('flRound', cfg.round); set('flCurve', cfg.curve); set('flWave', cfg.wave);
  set('flW', cfg.w); set('flH', cfg.h); set('flPoleH', cfg.poleH); set('flPoleR', cfg.poleR);
  set('flBackZ', cfg.backZ); set('flOffY', cfg.offY); set('flSideX', cfg.sideX);
  set('flYaw', cfg.yaw); set('flTilt', cfg.tilt); set('flLean', cfg.lean);
  readFlagUI();
}

function readFlagUI() {
  const g = id => parseFloat(document.getElementById(id).value);
  const cfg = {
    style: document.getElementById('flagStyle').value,
    pinMode: document.getElementById('flagPinMode').value,
    grid: document.getElementById('flagGrid').value,
    round: g('flRound'), curve: g('flCurve'), wave: g('flWave'),
    w: g('flW'), h: g('flH'), poleH: g('flPoleH'), poleR: g('flPoleR'),
    backZ: g('flBackZ'), offY: g('flOffY'), sideX: g('flSideX'),
    yaw: g('flYaw'), tilt: g('flTilt'), lean: g('flLean')
  };
  document.getElementById('vFlRound').textContent = cfg.round + '%';
  document.getElementById('vFlCurve').textContent = cfg.curve + '°';
  document.getElementById('vFlWave').textContent = cfg.wave.toFixed(1);
  document.getElementById('vFlW').textContent = cfg.w;
  document.getElementById('vFlH').textContent = cfg.h;
  document.getElementById('vFlPoleH').textContent = cfg.poleH;
  document.getElementById('vFlPoleR').textContent = cfg.poleR.toFixed(1);
  document.getElementById('vFlBackZ').textContent = cfg.backZ;
  document.getElementById('vFlOffY').textContent = cfg.offY;
  document.getElementById('vFlSideX').textContent = cfg.sideX;
  document.getElementById('vFlYaw').textContent = cfg.yaw + '°';
  document.getElementById('vFlTilt').textContent = cfg.tilt + '°';
  document.getElementById('vFlLean').textContent = cfg.lean + '°';
  return cfg;
}

function removePartByName(partLabel) {
  const rem = new Set(MODEL.nodes.filter(n => (n.part || 'Main') === partLabel).map(n => n.name));
  if (!rem.size) return false;
  MODEL.nodes = MODEL.nodes.filter(n => !rem.has(n.name));
  MODEL.tris = MODEL.tris.filter(t => !rem.has(t.n1) && !rem.has(t.n2) && !rem.has(t.n3));
  MODEL.edges = MODEL.edges.filter(e => !rem.has(e.end1) && !rem.has(e.end2));
  return true;
}

function buildCustomBackFlag(forceNew = false, skipUndo = false) {
  const cfg = readFlagUI();
  const ch = BASE_BONES.NChest;
  let partLabel;
  if (forceNew) {
    partLabel = `Flag_${PART_COUNTER++}`;
  } else if (FLAG_CONFIGS[ACTIVE_PART]) {
    partLabel = ACTIVE_PART;
  } else {
    const existingFlag = Object.keys(FLAG_CONFIGS).find(k => MODEL.nodes.some(n => (n.part || 'Main') === k));
    partLabel = existingFlag || `Flag_${PART_COUNTER++}`;
  }
  if (!skipUndo) pushUndo();
  XF_BASE = null; resetXfSlidersUI();
  if (!forceNew) removePartByName(partLabel);
  FLAG_CONFIGS[partLabel] = Object.assign({}, cfg);

  const [rows, cols] = cfg.grid.split('x').map(Number);
  const tiltRad = cfg.tilt * Math.PI / 180;
  const yawRad = cfg.yaw * Math.PI / 180;
  const curveRad = cfg.curve * Math.PI / 180;
  const roundAmt = (cfg.round || 0) / 100.0;
  const verts = [], faces = [], clothSet = new Set();

  const addOneFlag = (ox, oy, oz, leanDeg) => {
    const leanRad = leanDeg * Math.PI / 180;
    const ct = Math.cos(tiltRad), st = Math.sin(tiltRad);
    const cl = Math.cos(leanRad), sl = Math.sin(leanRad);
    const cy = Math.cos(yawRad), sy = Math.sin(yawRad);
    const xf = (lx, ly, lz) => {
      const x0 = lx * cy + lz * sy;
      const z0 = -lx * sy + lz * cy;
      const y1 = ly * ct + z0 * st;
      const z1 = -ly * st + z0 * ct;
      const x2 = x0 * cl + y1 * sl;
      const y2 = -x0 * sl + y1 * cl;
      return [ox + x2, oy + y2, oz + z1];
    };
    const addLocalCyl = (pA, pB, rad, segs = 6) => {
      if (rad < 0.2) return;
      const dx = pB[0]-pA[0], dy = pB[1]-pA[1], dz = pB[2]-pA[2], len = Math.hypot(dx,dy,dz) || 1;
      const ux = dx/len, uy = dy/len, uz = dz/len;
      let ax = 0, ay = 1, az = 0;
      if (Math.abs(uy) > 0.9) { ax = 1; ay = 0; az = 0; }
      let v1x = ay*uz - az*uy, v1y = az*ux - ax*uz, v1z = ax*uy - ay*ux;
      const v1l = Math.hypot(v1x, v1y, v1z) || 1; v1x /= v1l; v1y /= v1l; v1z /= v1l;
      const v2x = uy*v1z - uz*v1y, v2y = uz*v1x - ux*v1z, v2z = ux*v1y - uy*v1x;
      const base = verts.length;
      for (let s = 0; s < segs; s++) {
        const th = (s / segs) * Math.PI * 2, cs = Math.cos(th)*rad, sn = Math.sin(th)*rad;
        const rx = v1x*cs + v2x*sn, ry = v1y*cs + v2y*sn, rz = v1z*cs + v2z*sn;
        verts.push(xf(pA[0]+rx, pA[1]+ry, pA[2]+rz), xf(pB[0]+rx, pB[1]+ry, pB[2]+rz));
      }
      const cA = verts.length; verts.push(xf(pA[0], pA[1], pA[2]));
      const cB = verts.length; verts.push(xf(pB[0], pB[1], pB[2]));
      for (let s = 0; s < segs; s++) {
        const ns = (s + 1) % segs, b1 = base+s*2, t1 = b1+1, b2 = base+ns*2, t2 = b2+1;
        faces.push([b1, b2, t2], [b1, t2, t1], [cA, b2, b1], [cB, t1, t2]);
      }
    };

    if (cfg.style === 'double_ribbon') {
      // Twin flowing royal streamers hanging from a compact back mount!
      if (cfg.poleR >= 0.2) addLocalCyl([-7, cfg.poleH*0.55, 0], [7, cfg.poleH*0.55, 0], cfg.poleR*1.1, 6);
      [-5.5, 5.5].forEach(rxOff => {
        const fBase = verts.length, rCols = 3;
        for (let r = 0; r < rows; r++) {
          const vr = r / (rows - 1);
          const ly = (cfg.poleH * 0.55) - vr * cfg.h;
          const lz = -cfg.poleR - vr * (cfg.w * 0.55) - Math.sin(vr * 4.2) * cfg.wave;
          const rw = (3.5 + (1 - vr * 0.4) * (cfg.w * 0.14));
          for (let c = 0; c < rCols; c++) {
            const u = (c / (rCols - 1)) * 2 - 1;
            const lx = rxOff + u * rw + (vr > 0 ? Math.sin(vr * 3.5 + rxOff) * cfg.wave * 0.6 : 0);
            const idx = verts.length;
            verts.push(xf(lx, ly, lz));
            if (cfg.pinMode !== 'rigid' && r > 0) clothSet.add(idx);
          }
        }
        for (let r = 0; r < rows - 1; r++) for (let c = 0; c < rCols - 1; c++) {
          const a = fBase + r*rCols + c, b = a+1, d = a+rCols, e = d+1;
          faces.push([a, b, e], [a, e, d]);
        }
      });
      return;
    }

    if (cfg.poleR >= 0.2) {
      addLocalCyl([0, -10, 0], [0, cfg.poleH, 0], cfg.poleR, 6);
      const needTopBar = (cfg.style === 'sashimono' || cfg.style === 'twin_flags' || cfg.style === 'triple_fan' || cfg.pinMode === 'top');
      if (needTopBar) {
        addLocalCyl([0, cfg.poleH - 1.5, 0], [0, cfg.poleH - 1.5, -(cfg.w + cfg.poleR)], Math.max(0.6, cfg.poleR * 0.75), 6);
      }
    }

    const fBase = verts.length;
    const yTop = cfg.poleH - 2;
    const yMid = yTop - cfg.h * 0.5;
    for (let r = 0; r < rows; r++) {
      const vr = r / (rows - 1);
      const vNorm = vr * 2 - 1;
      for (let c = 0; c < cols; c++) {
        const uc = c / (cols - 1);
        const uNorm = uc * 2 - 1;
        let isPinned = false;
        if (cfg.pinMode === 'rigid') isPinned = true;
        else if (cfg.pinMode === 'top') isPinned = (r === 0);
        else if (cfg.pinMode === 'pole') isPinned = (c === 0);
        else isPinned = (cfg.style === 'sashimono' || cfg.style === 'twin_flags' || cfg.style === 'triple_fan') ? (r === 0 || c === 0) : (c === 0);

        let uEff = uc, vEff = vNorm;
        if (cfg.style === 'oval_shield') {
          const du = uNorm * Math.sqrt(Math.max(0.0, 1.0 - 0.5 * vNorm * vNorm));
          const dv = vNorm * Math.sqrt(Math.max(0.0, 1.0 - 0.5 * uNorm * uNorm));
          uEff = (du + 1.0) * 0.5; vEff = dv;
        } else if (cfg.style === 'rounded') {
          uEff = uc * (1.0 - roundAmt * 0.42 * (vNorm * vNorm));
          vEff = vNorm * (1.0 - roundAmt * 0.25 * (uc * uc));
        } else if (cfg.style === 'crescent') {
          const bow = (1.0 - vNorm * vNorm) * 0.55;
          uEff = uc * (0.45 + bow) + (vNorm * vNorm) * 0.28;
          vEff = vNorm;
        } else if (roundAmt > 0.01 && cfg.style !== 'tattered') {
          const rad = Math.hypot(uNorm, vNorm);
          if (rad > 1.0) {
            const shrink = 1.0 - (1.0 - 1.0 / rad) * (roundAmt * 0.72);
            uEff = (c === 0) ? 0 : (uNorm * shrink + 1.0) * 0.5;
            vEff = vNorm * shrink;
          }
        }

        let zSpan = cfg.w;
        if (cfg.style === 'swallowtail') {
          const edgeDist = Math.abs(vr - 0.5) * 2.0;
          zSpan = cfg.w * (1.0 - (1.0 - edgeDist) * 0.36);
        } else if (cfg.style === 'tattered' && c === cols - 1) {
          zSpan = cfg.w * (0.72 + ((r % 2) ? 0.32 : -0.14) * (0.7 + roundAmt * 0.4));
        }

        let ly;
        if (cfg.style === 'pennant') {
          const halfH = (cfg.h * 0.5) * (1.0 - uEff * 0.90);
          ly = yMid - vEff * halfH;
        } else {
          ly = yMid - vEff * (cfg.h * 0.5);
          if (cfg.style === 'tattered' && r === rows - 1 && c > 0) {
            ly -= ((c % 2) ? 7.5 : -4.0);
          }
        }

        let lz = -cfg.poleR - uEff * zSpan;
        let lx = 0;

        if (Math.abs(curveRad) > 0.01) {
          const ang = uEff * curveRad;
          const arcR = zSpan / Math.abs(curveRad);
          const sgn = curveRad >= 0 ? 1 : -1;
          lz = -cfg.poleR - arcR * Math.sin(Math.abs(ang));
          lx += sgn * arcR * (1.0 - Math.cos(Math.abs(ang)));
        }
        if (!isPinned && cfg.wave > 0) {
          lx += Math.sin(vr * 3.8 + uc * 4.8) * cfg.wave * (0.35 + 0.65 * uc);
        }

        const idx = verts.length;
        verts.push(xf(lx, ly, lz));
        if (!isPinned) clothSet.add(idx);
      }
    }
    for (let r = 0; r < rows - 1; r++) {
      for (let c = 0; c < cols - 1; c++) {
        const a = fBase + r*cols + c, b = a + 1, d = a + cols, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    }
  };

  if (cfg.style === 'twin_flags') {
    const spX = Math.max(8, Math.abs(cfg.sideX) || 10);
    const ln = Math.abs(cfg.lean) >= 3 ? Math.abs(cfg.lean) : 18;
    addOneFlag(ch[0] + spX, ch[1] + cfg.offY, ch[2] + cfg.backZ, ln);
    addOneFlag(ch[0] - spX, ch[1] + cfg.offY, ch[2] + cfg.backZ, -ln);
  } else if (cfg.style === 'triple_fan') {
    const ln = Math.abs(cfg.lean) >= 5 ? Math.abs(cfg.lean) : 24;
    addOneFlag(ch[0] + cfg.sideX, ch[1] + cfg.offY + 4, ch[2] + cfg.backZ, 0);
    addOneFlag(ch[0] + cfg.sideX + 10, ch[1] + cfg.offY, ch[2] + cfg.backZ - 2, ln);
    addOneFlag(ch[0] + cfg.sideX - 10, ch[1] + cfg.offY, ch[2] + cfg.backZ - 2, -ln);
  } else {
    addOneFlag(ch[0] + cfg.sideX, ch[1] + cfg.offY, ch[2] + cfg.backZ, cfg.lean);
  }

  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'Fl' + (PART_COUNTER++) + '_';
  const baseNames = [];
  const clMass = parseFloat(document.getElementById('clMass').value) || 0.08;
  const clAtten = parseFloat(document.getElementById('clAtten').value) || 0.35;
  verts.forEach((v, i) => {
    const nm = `${pref}N${i+1}`; baseNames.push(nm);
    const isCl = clothSet.has(i);
    MODEL.nodes.push({
      name: nm, type: isCl ? 'Node' : 'MacroNode', x: v[0], y: v[1], z: v[2],
      mass: isCl ? clMass : 1.0, fixed: false, cloth: isCl, attenuation: clAtten,
      children: [], lcc: [], part: partLabel, rig_override: 'CHEST'
    });
  });
  faces.forEach((f, i) => {
    MODEL.tris.push({ name: `${pref}T${i+1}`, n1: baseNames[f[0]], n2: baseNames[f[1]], n3: baseNames[f[2]] });
  });
  ACTIVE_PART = partLabel; SELECTED_INDICES = [];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Flag "${partLabel}" (${cfg.style}) ready — ${verts.length} dots, ${clothSet.size} cloth! Strip se kisi bhi flag par switch karein.`);
}

function liveUpdateBackFlag() {
  readFlagUI();
  if (!document.getElementById('flagLiveChk').checked) return;
  if (FLAG_CONFIGS[ACTIVE_PART] && MODEL.nodes.some(n => (n.part || 'Main') === ACTIVE_PART)) {
    buildCustomBackFlag(false, true);
  }
}

function deleteCustomBackFlag() {
  if (ACTIVE_PART !== 'ALL' && MODEL.nodes.some(n => (n.part || 'Main') === ACTIVE_PART)) {
    deletePartByName(ACTIVE_PART);
    return;
  }
  const anyFlag = Object.keys(FLAG_CONFIGS).find(k => MODEL.nodes.some(n => (n.part || 'Main') === k));
  if (anyFlag) deletePartByName(anyFlag);
  else setStatus('Pehle Parts Strip se koi flag select karein jise delete karna hai.');
}

function snapActivePartToBack() { snapActivePartToZone('back'); }


// ========== v14 NEW CAPSULE LOOKS + LIMB LOOSE CLOTH + DANGLING ORNAMENTS ==========
let CAP_LOOK_BASE = null;

function captureCapLookBase() {
  CAP_LOOK_BASE = BODY_CAPS.map(c => ({ r1: c.r1, r2: c.r2, m1: c.m1, m2: c.m2, on: c.on }));
}

function resetLimbSculptSlidersUI() {
  const set = (id, v, lbl, txt) => {
    const el = document.getElementById(id), le = document.getElementById(lbl);
    if (el) el.value = String(v);
    if (le) le.textContent = txt;
  };
  set('capArmFlare', 0, 'vCapArmFlare', '0.0');
  set('capLegFlare', 0, 'vCapLegFlare', '0.0');
  set('capJointGap', 0, 'vCapJointGap', '0.00');
}

function applyCapsuleLook(style) {
  if (!BODY_CAPS.length) return;
  pushUndo();
  // Start from clean original radii so switching styles never stacks weirdly
  if (style === 'classic') {
    if (CAPS_FROM_MODEL && ORIG_MODEL_CAPS) BODY_CAPS = JSON.parse(JSON.stringify(ORIG_MODEL_CAPS));
    else initBodyCapsulesFromDefault();
    resetLimbSculptSlidersUI(); CAP_LOOK_BASE = null;
    refreshCapsuleDropdown(); syncSelectedCapUI(); buildDefaultCharacterBuffers(); renderGL();
    return setStatus('Applied Classic SF2 Capsule Look!');
  }
  if (CAPS_FROM_MODEL && ORIG_MODEL_CAPS) {
    BODY_CAPS = JSON.parse(JSON.stringify(ORIG_MODEL_CAPS));
  } else {
    BODY_CAPS = (DEF_BODY.caps || []).map(([name, edge, r1, r2, m1, m2]) => ({
      name, edge, r1: Number(r1), r2: Number(r2), m1: Number(m1), m2: Number(m2), on: true
    }));
  }

  BODY_CAPS.forEach(c => {
    const e = c.edge || '';
    const isUpper = c.m1 >= 0.35;
    const isLower = c.m2 >= 0.5;
    const isForearm = /EForearm_/.test(e);
    const isArm = /EArm_/.test(e);
    const isThigh = /EThigh_/.test(e);
    const isCalf = /ECalf_/.test(e);
    const isFoot = /Foot|Toe|Heel|Heep|Instep/.test(e);
    const isHand = /Hand|Fingers|Edge/.test(e);
    const isChest = ['EChest','EClavicle_1','EClavicle_2','Muscle115','Muscle118'].includes(e);
    const isStom = ['EStomach','EPelvisM','EGroin','Muscle116','Muscle119','Muscle117','Muscle120'].includes(e);

    if (style === 'samurai') {
      if (isChest) { c.r1 *= 1.16; c.r2 *= 1.12; }
      else if (isStom) { c.r1 *= 0.94; c.r2 *= 0.96; }
      else if (isArm) { c.r1 = isUpper ? 13.5 : 10.5; c.r2 = isUpper ? 15.0 : 9.0; }
      else if (isForearm) { c.r1 = isLower ? 10.5 : 11.5; c.r2 = isLower ? 6.5 : 12.0; }
      else if (isThigh) { c.r1 = isUpper ? 16.5 : 14.5; c.r2 = isUpper ? 19.0 : 12.0; }
      else if (isCalf) { c.r1 = isUpper ? 15.0 : 7.5; c.r2 = isUpper ? 11.5 : 12.5; }
      else if (isFoot) { c.r1 = 5.0; c.r2 = 4.2; }
    } else if (style === 'ninja') {
      if (isChest) { c.r1 *= 0.92; c.r2 *= 0.90; }
      else if (isStom) { c.r1 *= 0.84; c.r2 *= 0.84; }
      else if (isArm) { c.r1 = isUpper ? 9.5 : 8.0; c.r2 = isUpper ? 11.0 : 7.2; }
      else if (isForearm) { c.r1 = isLower ? 4.5 : 8.8; c.r2 = isLower ? 6.8 : 7.5; }
      else if (isThigh) { c.r1 = isUpper ? 12.5 : 10.2; c.r2 = isUpper ? 14.0 : 9.2; }
      else if (isCalf) { c.r1 = isUpper ? 10.5 : 6.0; c.r2 = isUpper ? 8.8 : 7.5; }
      else if (isFoot) { c.r1 = 4.2; c.r2 = 3.5; }
    } else if (style === 'shogun') {
      if (isChest) { c.r1 *= 1.32; c.r2 *= 1.28; }
      else if (isStom) { c.r1 *= 1.15; c.r2 *= 1.12; }
      else if (isArm) { c.r1 = isUpper ? 15.0 : 12.5; c.r2 = isUpper ? 17.5 : 11.5; }
      else if (isForearm) { c.r1 = isLower ? 12.5 : 13.5; c.r2 = isLower ? 9.0 : 14.5; }
      else if (isThigh) { c.r1 = isUpper ? 18.5 : 16.0; c.r2 = isUpper ? 21.0 : 14.5; }
      else if (isCalf) { c.r1 = isUpper ? 16.0 : 11.5; c.r2 = isUpper ? 14.5 : 15.0; }
      else if (isFoot) { c.r1 = 6.2; c.r2 = 5.5; }
      else if (isHand) { c.r1 *= 1.25; c.r2 *= 1.25; }
    } else if (style === 'oni') {
      if (isChest) { c.r1 *= 1.36; c.r2 *= 1.24; }
      else if (isStom) { c.r1 *= 0.86; c.r2 *= 0.92; }
      else if (isArm) { c.r1 = isUpper ? 13.5 : 11.0; c.r2 = isUpper ? 18.5 : 12.5; }
      else if (isForearm) { c.r1 = isLower ? 14.5 : 12.0; c.r2 = isLower ? 7.5 : 15.5; }
      else if (isThigh) { c.r1 = isUpper ? 17.5 : 13.5; c.r2 = isUpper ? 20.0 : 11.5; }
      else if (isCalf) { c.r1 = isUpper ? 16.5 : 8.5; c.r2 = isUpper ? 10.0 : 14.5; }
      else if (isHand) { c.r1 *= 1.35; c.r2 *= 1.15; }
    } else if (style === 'cyber') {
      if (isArm) { c.r1 = isUpper ? 13.0 : 10.5; c.r2 = isUpper ? 13.8 : 9.5; c.m1 = Math.min(0.8, c.m1 + 0.08); c.m2 = Math.min(0.8, c.m2 + 0.06); }
      else if (isForearm) { c.r1 = isLower ? 10.5 : 11.8; c.r2 = isLower ? 7.2 : 11.8; c.m1 = Math.min(0.8, c.m1 + 0.07); c.m2 = Math.min(0.8, c.m2 + 0.05); }
      else if (isThigh) { c.r1 = isUpper ? 16.0 : 13.2; c.r2 = isUpper ? 16.5 : 12.0; c.m1 = Math.min(0.8, c.m1 + 0.07); c.m2 = Math.min(0.8, c.m2 + 0.06); }
      else if (isCalf) { c.r1 = isUpper ? 13.8 : 9.5; c.r2 = isUpper ? 12.0 : 11.8; c.m1 = Math.min(0.8, c.m1 + 0.06); c.m2 = Math.min(0.8, c.m2 + 0.05); }
      else if (isChest) { c.r1 *= 1.14; c.r2 *= 1.08; }
      else if (isFoot) { c.r1 = 5.6; c.r2 = 5.0; }
    } else if (style === 'assassin') {
      if (isChest) { c.r1 *= 0.88; c.r2 *= 0.84; }
      else if (isStom) { c.r1 *= 0.74; c.r2 *= 0.78; }
      else if (isArm) { c.r1 = isUpper ? 8.2 : 6.8; c.r2 = isUpper ? 9.2 : 6.2; }
      else if (isForearm) { c.r1 = isLower ? 4.2 : 7.5; c.r2 = isLower ? 5.6 : 6.5; }
      else if (isThigh) { c.r1 = isUpper ? 13.2 : 9.6; c.r2 = isUpper ? 14.2 : 8.5; }
      else if (isCalf) { c.r1 = isUpper ? 9.8 : 5.4; c.r2 = isUpper ? 7.8 : 6.8; }
      else if (isFoot) { c.r1 = 3.6; c.r2 = 3.2; }
    } else if (style === 'gauntlets_boots') {
      // Only sculpts Arms & Legs (leaves Torso untouched!)
      if (isForearm) { c.r1 = isLower ? 12.0 : 11.5; c.r2 = isLower ? 7.0 : 13.2; }
      else if (isArm) { c.r1 = isUpper ? 12.2 : 9.8; c.r2 = isUpper ? 13.5 : 9.2; }
      else if (isCalf) { c.r1 = isUpper ? 14.5 : 10.5; c.r2 = isUpper ? 12.5 : 13.8; }
      else if (isFoot) { c.r1 = 5.8; c.r2 = 5.2; }
    }
    c.r1 = Math.max(1.5, Math.min(45, +c.r1.toFixed(2)));
    c.r2 = Math.max(1.5, Math.min(45, +c.r2.toFixed(2)));
  });

  captureCapLookBase();
  resetLimbSculptSlidersUI();
  refreshCapsuleDropdown(); syncSelectedCapUI(); buildDefaultCharacterBuffers(); renderGL();
  setStatus(`Applied New Capsule Style Look: ${style.toUpperCase()} (tapered R1≠R2 arms/legs)!`);
}

function applyLimbCapsuleSculpt() {
  if (!BODY_CAPS.length) return;
  if (!CAP_LOOK_BASE || CAP_LOOK_BASE.length !== BODY_CAPS.length) {
    pushUndo();
    captureCapLookBase();
  }
  const armF = parseFloat(document.getElementById('capArmFlare').value) || 0;
  const legF = parseFloat(document.getElementById('capLegFlare').value) || 0;
  const jGap = parseFloat(document.getElementById('capJointGap').value) || 0;
  document.getElementById('vCapArmFlare').textContent = (armF >= 0 ? '+' : '') + armF.toFixed(1);
  document.getElementById('vCapLegFlare').textContent = (legF >= 0 ? '+' : '') + legF.toFixed(1);
  document.getElementById('vCapJointGap').textContent = jGap.toFixed(2);

  BODY_CAPS.forEach((c, i) => {
    const b = CAP_LOOK_BASE[i]; if (!b) return;
    const e = c.edge || '';
    c.r1 = b.r1; c.r2 = b.r2; c.m1 = b.m1; c.m2 = b.m2;
    if (/EForearm_|EArm_/.test(e)) {
      c.r1 = Math.max(1.2, Math.min(45, +(b.r1 + armF * 0.95).toFixed(2)));
      c.r2 = Math.max(1.2, Math.min(45, +(b.r2 + armF * 0.45).toFixed(2)));
      c.m1 = Math.min(0.85, +(b.m1 + jGap * 0.7).toFixed(3));
      c.m2 = Math.min(0.85, +(b.m2 + jGap * 0.5).toFixed(3));
    } else if (/EThigh_|ECalf_/.test(e)) {
      c.r1 = Math.max(1.5, Math.min(45, +(b.r1 + legF * 0.95).toFixed(2)));
      c.r2 = Math.max(1.5, Math.min(45, +(b.r2 + legF * 0.50).toFixed(2)));
      c.m1 = Math.min(0.85, +(b.m1 + jGap * 0.7).toFixed(3));
      c.m2 = Math.min(0.85, +(b.m2 + jGap * 0.5).toFixed(3));
    }
  });
  syncSelectedCapUI(); refreshCapsuleDropdown(); buildDefaultCharacterBuffers(); renderGL();
}

// ========== LIMB GEOMETRY HELPER (WORKS IN BOTH STANDING & SF2 OFFICIAL POSE!) ==========
function makeBoneFrame(pA, pB) {
  const dx = pB[0]-pA[0], dy = pB[1]-pA[1], dz = pB[2]-pA[2];
  const len = Math.hypot(dx, dy, dz) || 1;
  const u = [dx/len, dy/len, dz/len]; // axis along bone A -> B
  // Choose reference forward vector not parallel to u
  let rx = 0, ry = 0, rz = 1;
  if (Math.abs(u[2]) > 0.88) { rx = 1; ry = 0; rz = 0; }
  let v1x = u[1]*rz - u[2]*ry, v1y = u[2]*rx - u[0]*rz, v1z = u[0]*ry - u[1]*rx;
  const l1 = Math.hypot(v1x, v1y, v1z) || 1; v1x /= l1; v1y /= l1; v1z /= l1;
  const v2x = v1y*u[2] - v1z*u[1], v2y = v1z*u[0] - v1x*u[2], v2z = v1x*u[1] - v1y*u[0];
  return { A: pA, B: pB, len, u, v1: [v1x, v1y, v1z], v2: [v2x, v2y, v2z] };
}

function appendRiggedPart(partLabel, nodeSpecs, faces, extraEdges = []) {
  pushUndo(); XF_BASE = null; resetXfSlidersUI();
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'L' + (PART_COUNTER++) + '_';
  const clMass = parseFloat(document.getElementById('clMass').value) || 0.08;
  const clAtten = parseFloat(document.getElementById('clAtten').value) || 0.35;
  const names = [];
  let clCnt = 0;
  nodeSpecs.forEach((ns, i) => {
    const nm = `${pref}N${i+1}`; names.push(nm);
    if (ns.cloth) clCnt++;
    MODEL.nodes.push({
      name: nm,
      type: ns.cloth ? 'Node' : 'MacroNode',
      x: ns.p[0], y: ns.p[1], z: ns.p[2],
      mass: ns.cloth ? (ns.mass ?? clMass) : 1.0,
      fixed: false,
      cloth: !!ns.cloth,
      attenuation: ns.atten ?? clAtten,
      children: [], lcc: [],
      part: partLabel,
      rig_override: ns.rig || 'CHEST'
    });
  });
  faces.forEach((f, i) => {
    MODEL.tris.push({ name: `${pref}T${i+1}`, n1: names[f[0]], n2: names[f[1]], n3: names[f[2]] });
  });
  extraEdges.forEach((e, i) => {
    MODEL.edges.push({ name: `${pref}E${i+1}`, end1: names[e[0]], end2: names[e[1]], collisible: false });
  });
  ACTIVE_PART = partLabel; SELECTED_INDICES = [];
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(`Added "${partLabel}" (${nodeSpecs.length} dots, ${clCnt} cloth) — ▶ Anim dabakar live movement dekhein!`);
}

function spawnLimbDesign(kind) {
  const sideMode = document.getElementById('limbSideSel')?.value || 'both';
  const loose = parseFloat(document.getElementById('limbLoose')?.value) || 1.2;
  const flow = parseFloat(document.getElementById('limbFlow')?.value) || 1.0;
  const sides = sideMode === 'right' ? [1] : (sideMode === 'left' ? [2] : [1, 2]);
  const nodeSpecs = [], faces = [];

  const addRibbonStrip = (origin, dirDown, dirBack, width, length, rows, cols, rig, pinRows = 1, curveWave = 1.6) => {
    const base = nodeSpecs.length;
    // Side vector perpendicular to dirDown and dirBack
    let sx = dirDown[1]*dirBack[2] - dirDown[2]*dirBack[1];
    let sy = dirDown[2]*dirBack[0] - dirDown[0]*dirBack[2];
    let sz = dirDown[0]*dirBack[1] - dirDown[1]*dirBack[0];
    const sl = Math.hypot(sx, sy, sz) || 1; sx /= sl; sy /= sl; sz /= sl;
    for (let r = 0; r < rows; r++) {
      const vr = r / (rows - 1);
      const wHere = width * (1.0 - vr * 0.25);
      for (let c = 0; c < cols; c++) {
        const u = (c / (cols - 1)) * 2 - 1;
        const wave = (r >= pinRows) ? Math.sin(vr * 4.5 + c) * curveWave : 0;
        const p = [
          origin[0] + dirDown[0]*vr*length + dirBack[0]*(vr*length*0.38 + wave) + sx*(u*wHere*0.5),
          origin[1] + dirDown[1]*vr*length + dirBack[1]*(vr*length*0.38 + wave) + sy*(u*wHere*0.5),
          origin[2] + dirDown[2]*vr*length + dirBack[2]*(vr*length*0.38 + wave) + sz*(u*wHere*0.5),
        ];
        nodeSpecs.push({ p, cloth: r >= pinRows, rig });
      }
    }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
      const a = base + r*cols + c, b = a + 1, d = a + cols, e = d + 1;
      faces.push([a, b, e], [a, e, d]);
    }
  };

  sides.forEach(s => {
    const suf = '_' + s;
    const sgn = (s === 1) ? 1 : -1;
    const hip = BASE_BONES['NHip' + suf], knee = BASE_BONES['NKnee' + suf], ankle = BASE_BONES['NAnkle' + suf];
    const sh = BASE_BONES['NShoulder' + suf], el = BASE_BONES['NElbow' + suf], wr = BASE_BONES['NWrist' + suf];

    if (kind === 'hakama') {
      // Full baggy pleated Samurai Hakama pants (Thigh -> Knee -> Ankle) with Cloth=1 baggy folds!
      const fTh = makeBoneFrame(hip, knee), fSh = makeBoneFrame(knee, ankle);
      const segs = 10, base = nodeSpecs.length;
      const ringSpecs = [
        { fr: fTh, t: 0.02, rad: 15.0 * Math.min(1.3, loose * 0.9), rig: 'THIGH' + suf, cloth: false, pleat: 0.4 },
        { fr: fTh, t: 0.38, rad: 18.5 * loose, rig: 'THIGH' + suf, cloth: true,  pleat: 2.2 },
        { fr: fTh, t: 0.78, rad: 21.0 * loose, rig: 'THIGH' + suf, cloth: true,  pleat: 3.0 },
        { fr: fSh, t: 0.14, rad: 19.5 * loose, rig: 'SHIN'  + suf, cloth: false, pleat: 1.5 }, // subtle knee anchor prevents stretch!
        { fr: fSh, t: 0.56, rad: 18.0 * loose, rig: 'SHIN'  + suf, cloth: true,  pleat: 2.8 },
        { fr: fSh, t: Math.min(0.96, 0.84 + 0.10 * flow), rad: 15.5 * loose, rig: 'SHIN' + suf, cloth: true, pleat: 2.4 },
      ];
      ringSpecs.forEach((rs, ri) => {
        const cx = rs.fr.A[0] + rs.fr.u[0]*rs.t*rs.fr.len;
        const cy = rs.fr.A[1] + rs.fr.u[1]*rs.t*rs.fr.len;
        const cz = rs.fr.A[2] + rs.fr.u[2]*rs.t*rs.fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          const rEff = rs.rad + ((k % 2 === 0) ? rs.pleat : -rs.pleat * 0.4);
          const ox = (rs.fr.v1[0]*Math.cos(th) + rs.fr.v2[0]*Math.sin(th)) * rEff;
          const oy = (rs.fr.v1[1]*Math.cos(th) + rs.fr.v2[1]*Math.sin(th)) * rEff;
          const oz = (rs.fr.v1[2]*Math.cos(th) + rs.fr.v2[2]*Math.sin(th)) * rEff;
          nodeSpecs.push({ p: [cx + ox, cy + oy, cz + oz], cloth: rs.cloth, rig: rs.rig });
        }
      });
      for (let r = 0; r < ringSpecs.length - 1; r++) for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + r*segs + k, b = base + r*segs + nk, c = base + (r+1)*segs + nk, d = base + (r+1)*segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
    } else if (kind === 'thigh_drape') {
      // Loose layered cloth wraps around thighs (pinned at hip, loose fluttering hem around mid/lower thigh)
      const fr = makeBoneFrame(hip, knee);
      const segs = 10, rows = 4, base = nodeSpecs.length;
      for (let r = 0; r < rows; r++) {
        const t = 0.04 + (r / (rows - 1)) * Math.min(1.08, 0.82 * flow);
        const rad = (14.5 + r * 2.8) * loose;
        const cx = fr.A[0] + fr.u[0]*t*fr.len, cy = fr.A[1] + fr.u[1]*t*fr.len, cz = fr.A[2] + fr.u[2]*t*fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          const wave = (r >= 1) ? Math.sin(k * 2.0 + r) * 1.6 : 0;
          const rEff = rad + wave;
          const p = [
            cx + (fr.v1[0]*Math.cos(th) + fr.v2[0]*Math.sin(th)) * rEff,
            cy + (fr.v1[1]*Math.cos(th) + fr.v2[1]*Math.sin(th)) * rEff,
            cz + (fr.v1[2]*Math.cos(th) + fr.v2[2]*Math.sin(th)) * rEff,
          ];
          nodeSpecs.push({ p, cloth: r >= 1, rig: 'THIGH' + suf });
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + r*segs + k, b = base + r*segs + nk, c = base + (r+1)*segs + nk, d = base + (r+1)*segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
    } else if (kind === 'shin_wraps') {
      // Shin wraps around lower leg + 2 fluttering ninja cloth streamers behind the calf!
      const fr = makeBoneFrame(knee, ankle);
      const segs = 8, rows = 3, base = nodeSpecs.length;
      for (let r = 0; r < rows; r++) {
        const t = 0.14 + (r / (rows - 1)) * 0.62;
        const rad = (11.5 - r * 1.1) * Math.min(1.35, 0.85 + loose * 0.25);
        const cx = fr.A[0] + fr.u[0]*t*fr.len, cy = fr.A[1] + fr.u[1]*t*fr.len, cz = fr.A[2] + fr.u[2]*t*fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          nodeSpecs.push({
            p: [
              cx + (fr.v1[0]*Math.cos(th) + fr.v2[0]*Math.sin(th)) * rad,
              cy + (fr.v1[1]*Math.cos(th) + fr.v2[1]*Math.sin(th)) * rad,
              cz + (fr.v1[2]*Math.cos(th) + fr.v2[2]*Math.sin(th)) * rad,
            ],
            cloth: false, rig: 'SHIN' + suf
          });
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + r*segs + k, b = base + r*segs + nk, c = base + (r+1)*segs + nk, d = base + (r+1)*segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
      // v19 Fix: Sleek, weighted calf ribbons kept cleanly above the ankle/heel (zero floor-snagging!)
      const pTop = [fr.A[0] + fr.u[0]*0.18*fr.len, fr.A[1] + fr.u[1]*0.18*fr.len, fr.A[2] + fr.u[2]*0.18*fr.len - 8.5];
      const pMid = [fr.A[0] + fr.u[0]*0.40*fr.len + sgn*4.2, fr.A[1] + fr.u[1]*0.40*fr.len, fr.A[2] + fr.u[2]*0.40*fr.len - 7.8];
      addRibbonStrip(pTop, [0, -0.92, -0.38], [sgn*0.20, 0, -0.98], 5.8 * loose, 18 * flow, 4, 3, 'SHIN' + suf, 1, 0.9);
      addRibbonStrip(pMid, [sgn*0.14, -0.90, -0.42], [0, 0, -1], 4.8 * loose, 14 * flow, 4, 3, 'SHIN' + suf, 1, 0.7);
    } else if (kind === 'kimono_sleeves') {
      // Wide flowing Ronin / Kimono sleeve draping down from Shoulder -> Elbow -> Wrist (top pinned, wide hanging belly Cloth=1!)
      const fUp = makeBoneFrame(sh, el), fLo = makeBoneFrame(el, wr);
      const segs = 10, base = nodeSpecs.length;
      const rings = [
        { fr: fUp, t: 0.10, rad: 12.0 * Math.min(1.3, loose), sag: 4.0 * flow,  rig: 'UPPERARM' + suf, pinAll: true },
        { fr: fUp, t: 0.55, rad: 14.5 * loose, sag: 14.0 * flow, rig: 'UPPERARM' + suf, pinAll: false },
        { fr: fUp, t: 0.96, rad: 16.5 * loose, sag: 22.0 * flow, rig: 'FOREARM'  + suf, pinAll: false },
        { fr: fLo, t: 0.45, rad: 16.0 * loose, sag: 24.0 * flow, rig: 'FOREARM'  + suf, pinAll: false },
        { fr: fLo, t: 0.85, rad: 14.0 * loose, sag: 20.0 * flow, rig: 'FOREARM'  + suf, pinAll: false },
      ];
      rings.forEach((rg) => {
        const cx = rg.fr.A[0] + rg.fr.u[0]*rg.t*rg.fr.len;
        const cy = rg.fr.A[1] + rg.fr.u[1]*rg.t*rg.fr.len;
        const cz = rg.fr.A[2] + rg.fr.u[2]*rg.t*rg.fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          const dx = rg.fr.v1[0]*Math.cos(th) + rg.fr.v2[0]*Math.sin(th);
          const dy = rg.fr.v1[1]*Math.cos(th) + rg.fr.v2[1]*Math.sin(th);
          const dz = rg.fr.v1[2]*Math.cos(th) + rg.fr.v2[2]*Math.sin(th);
          const downFactor = Math.max(0, -dy); // Points facing downward sag dramatically like kimono cloth!
          const sagY = downFactor * downFactor * rg.sag;
          const isCloth = !rg.pinAll && (downFactor > 0.18 || dy < 0.05);
          nodeSpecs.push({ p: [cx + dx*rg.rad, cy + dy*rg.rad - sagY, cz + dz*rg.rad], cloth: isCloth, rig: rg.rig });
        }
      });
      for (let r = 0; r < rings.length - 1; r++) for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + r*segs + k, b = base + r*segs + nk, c = base + (r+1)*segs + nk, d = base + (r+1)*segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
    } else if (kind === 'elbow_ribbons') {
      // Stylish cloth band wrapped at the elbow + twin waving cloth streamers hanging from NElbow!
      const fr = makeBoneFrame(sh, el);
      const segs = 8, rows = 2, base = nodeSpecs.length;
      for (let r = 0; r < rows; r++) {
        const t = 0.86 + r * 0.14;
        const rad = 10.5 * Math.min(1.3, 0.85 + loose * 0.2);
        const cx = fr.A[0] + fr.u[0]*t*fr.len, cy = fr.A[1] + fr.u[1]*t*fr.len, cz = fr.A[2] + fr.u[2]*t*fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          nodeSpecs.push({
            p: [cx + (fr.v1[0]*Math.cos(th)+fr.v2[0]*Math.sin(th))*rad, cy + (fr.v1[1]*Math.cos(th)+fr.v2[1]*Math.sin(th))*rad, cz + (fr.v1[2]*Math.cos(th)+fr.v2[2]*Math.sin(th))*rad],
            cloth: false, rig: 'FOREARM' + suf
          });
        }
      }
      for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + k, b = base + nk, c = base + segs + nk, d = base + segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
      addRibbonStrip([el[0] + sgn*4, el[1] - 4, el[2] - 6], [sgn*0.15, -0.88, -0.45], [0, 0, -1], 6.5 * loose, 30 * flow, 5, 3, 'FOREARM' + suf, 1, 1.8);
      addRibbonStrip([el[0] - sgn*2, el[1] - 5, el[2] - 7], [-sgn*0.1, -0.92, -0.38], [0, 0, -1], 5.0 * loose, 22 * flow, 4, 3, 'FOREARM' + suf, 1, 1.5);
    } else if (kind === 'wrist_streamers') {
      // Wrist cloth cuff + flowing battle streamer on NWrist!
      const fr = makeBoneFrame(el, wr);
      const segs = 8, rows = 2, base = nodeSpecs.length;
      for (let r = 0; r < rows; r++) {
        const t = 0.78 + r * 0.18, rad = 7.6 * Math.min(1.3, 0.85 + loose * 0.2);
        const cx = fr.A[0] + fr.u[0]*t*fr.len, cy = fr.A[1] + fr.u[1]*t*fr.len, cz = fr.A[2] + fr.u[2]*t*fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          nodeSpecs.push({
            p: [cx + (fr.v1[0]*Math.cos(th)+fr.v2[0]*Math.sin(th))*rad, cy + (fr.v1[1]*Math.cos(th)+fr.v2[1]*Math.sin(th))*rad, cz + (fr.v1[2]*Math.cos(th)+fr.v2[2]*Math.sin(th))*rad],
            cloth: false, rig: 'FOREARM' + suf
          });
        }
      }
      for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + k, b = base + nk, c = base + segs + nk, d = base + segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
      addRibbonStrip([wr[0] + sgn*3, wr[1] - 3, wr[2] - 4], [sgn*0.2, -0.82, -0.54], [0, 0, -1], 5.5 * loose, 26 * flow, 5, 3, 'FOREARM' + suf, 1, 1.9);
    } else if (kind === 'pro_hakama_tails') {
      // v25 Pro Wide Hakama Pants + Flowing Waist-to-Knee Belt Tails (zero leg clipping!)
      const fTh = makeBoneFrame(hip, knee), fSh = makeBoneFrame(knee, ankle);
      const segs = 12, base = nodeSpecs.length;
      const ringSpecs = [
        { fr: fTh, t: 0.00, rad: 15.5 * Math.min(1.35, loose * 0.92), rig: 'THIGH' + suf, cloth: false, pleat: 0.5 },
        { fr: fTh, t: 0.35, rad: 19.5 * loose, rig: 'THIGH' + suf, cloth: true, pleat: 2.2 },
        { fr: fTh, t: 0.72, rad: 22.5 * loose, rig: 'THIGH' + suf, cloth: true, pleat: 3.0 },
        { fr: fSh, t: 0.12, rad: 24.5 * loose, rig: 'SHIN' + suf, cloth: true, pleat: 3.4 },
        { fr: fSh, t: 0.55, rad: 21.5 * loose, rig: 'SHIN' + suf, cloth: true, pleat: 2.8 },
        { fr: fSh, t: 0.90, rad: 16.5 * loose, rig: 'SHIN' + suf, cloth: true, pleat: 1.6 },
      ];
      ringSpecs.forEach((rs, ri) => {
        const c = [rs.fr.a[0] + rs.fr.d[0]*rs.t, rs.fr.a[1] + rs.fr.d[1]*rs.t, rs.fr.a[2] + rs.fr.d[2]*rs.t];
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          const rHere = rs.rad + Math.cos(th * 6) * rs.pleat;
          const p = [
            c[0] + (rs.fr.u[0]*Math.cos(th) + rs.fr.v[0]*Math.sin(th)) * rHere,
            c[1] + (rs.fr.u[1]*Math.cos(th) + rs.fr.v[1]*Math.sin(th)) * rHere,
            c[2] + (rs.fr.u[2]*Math.cos(th) + rs.fr.v[2]*Math.sin(th)) * rHere,
          ];
          nodeSpecs.push({ p, cloth: rs.cloth, rig: rs.rig });
        }
        if (ri > 0) {
          for (let k = 0; k < segs; k++) {
            const nk = (k + 1) % segs;
            const a = base + (ri - 1)*segs + k, b = base + (ri - 1)*segs + nk;
            const d = base + ri*segs + k, e = base + ri*segs + nk;
            faces.push([a, b, e], [a, e, d]);
          }
        }
      });
      const tailOrigin = [hip[0] + sgn * 16.5, hip[1] + 2, hip[2] - 4];
      addRibbonStrip(tailOrigin, [sgn * 0.14, -0.96, -0.22], [sgn * 0.25, -0.1, -0.95], 9.0 * loose, 54 * flow, 7, 3, 'THIGH' + suf, 1, 2.6);
    } else if (kind === 'arm_capelets') {
      const elOrig = [el[0] + sgn * 3.5, el[1] - 1.5, el[2] - 3.5];
      addRibbonStrip(elOrig, [sgn * 0.18, -0.94, -0.28], [sgn * 0.2, -0.15, -0.96], 14.5 * loose, 48 * flow, 7, 4, 'FOREARM' + suf, 1, 2.8);
      const wrOrig = [wr[0] + sgn * 2.0, wr[1] - 1.0, wr[2] - 2.5];
      addRibbonStrip(wrOrig, [sgn * 0.12, -0.95, -0.28], [0, -0.1, -0.99], 9.0 * loose, 34 * flow, 6, 3, 'FOREARM' + suf, 1, 2.2);
    } else if (kind === 'capsule_wrist_ribbons') {
      const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'CapLimb' + (PART_COUNTER++) + '_';
      if (!MODEL.capsules) MODEL.capsules = [];
      const partName = `CapsuleLimbRibbons_${PART_COUNTER}`;
      [[wr, 'FOREARM' + suf, 34 * flow, 3.0], [ankle, 'SHIN' + suf, 26 * flow, 2.8]].forEach(([orig, rig, len, rad], ci) => {
        const segs = 5;
        let prevN = null;
        for (let k = 0; k <= segs; k++) {
          const t = k / segs;
          const nn = `${pref}${s}_${ci}_${k}`;
          MODEL.nodes.push({
            name: nn, type: 'MacroNode',
            x: orig[0] + sgn * (3 + t * 5), y: orig[1] - t * len * 0.85, z: orig[2] - 3 - t * len * 0.55,
            mass: k === 0 ? 1.0 : +(0.12 + t * 0.14).toFixed(2), fixed: false, cloth: k > 0,
            attenuation: +(0.35 + t * 0.35).toFixed(2), children: [], lcc: [], part: partName, rig_override: rig
          });
          if (prevN) {
            const en = `${pref}E_${s}_${ci}_${k}`;
            const pA = MODEL.nodes[MODEL.nodes.length - 2], pB = MODEL.nodes[MODEL.nodes.length - 1];
            const elen = Math.max(2, Math.hypot(pB.x - pA.x, pB.y - pA.y, pB.z - pA.z));
            MODEL.edges.push({ name: en, end1: prevN, end2: nn, length: +elen.toFixed(2), cloth: true });
            const r1 = +(rad * (1.0 - (k - 1) / segs * 0.55)).toFixed(2);
            const r2 = +(rad * (1.0 - k / segs * 0.65)).toFixed(2);
            MODEL.capsules.push({ name: `${pref}Cap_${s}_${ci}_${k}`, edge: en, r1, r2, m1: 0, m2: 1, part: partName });
          }
          prevN = nn;
        }
      });
    } else if (kind === 'arm_gauntlets') {
      // Sculpted Flared Warrior Gauntlets (Forearm bracer + flared blade fin)
      const fr = makeBoneFrame(el, wr);
      const segs = 8, base = nodeSpecs.length;
      const rings = [
        { t: 0.08, rad: 12.6 * loose, fin: 5.5 },
        { t: 0.42, rad: 11.4 * loose, fin: 4.5 },
        { t: 0.82, rad: 8.6 * loose,  fin: 1.5 },
        { t: 0.96, rad: 9.8 * loose,  fin: 2.2 },
      ];
      rings.forEach(rg => {
        const cx = fr.A[0] + fr.u[0]*rg.t*fr.len, cy = fr.A[1] + fr.u[1]*rg.t*fr.len, cz = fr.A[2] + fr.u[2]*rg.t*fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          const rEff = rg.rad + (k === 0 ? rg.fin : 0);
          nodeSpecs.push({
            p: [cx + (fr.v1[0]*Math.cos(th)+fr.v2[0]*Math.sin(th))*rEff, cy + (fr.v1[1]*Math.cos(th)+fr.v2[1]*Math.sin(th))*rEff, cz + (fr.v1[2]*Math.cos(th)+fr.v2[2]*Math.sin(th))*rEff],
            cloth: false, rig: 'FOREARM' + suf
          });
        }
      });
      for (let r = 0; r < rings.length - 1; r++) for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + r*segs + k, b = base + r*segs + nk, c = base + (r+1)*segs + nk, d = base + (r+1)*segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
    } else if (kind === 'elbow_guards') {
      // Spiked Elbow Armor Caps on NElbow!
      const fr = makeBoneFrame(sh, el);
      const segs = 8, base = nodeSpecs.length;
      const tip = [el[0] + fr.u[0]*6 + sgn*8, el[1] + fr.u[1]*6 - 4, el[2] + fr.u[2]*6 - 12];
      const rad = 11.5 * Math.min(1.5, loose);
      for (let k = 0; k < segs; k++) {
        const th = (k / segs) * Math.PI * 2;
        nodeSpecs.push({
          p: [el[0] + (fr.v1[0]*Math.cos(th)+fr.v2[0]*Math.sin(th))*rad, el[1] + (fr.v1[1]*Math.cos(th)+fr.v2[1]*Math.sin(th))*rad, el[2] + (fr.v1[2]*Math.cos(th)+fr.v2[2]*Math.sin(th))*rad],
          cloth: false, rig: 'FOREARM' + suf
        });
      }
      const tipIdx = nodeSpecs.length;
      nodeSpecs.push({ p: tip, cloth: false, rig: 'FOREARM' + suf });
      for (let k = 0; k < segs; k++) faces.push([base + k, base + (k + 1) % segs, tipIdx]);
    } else if (kind === 'leg_greaves') {
      // Sculpted Flared Shin Armor Greaves (Knee -> Ankle)
      const fr = makeBoneFrame(knee, ankle);
      const segs = 8, base = nodeSpecs.length;
      const rings = [
        { t: 0.04, rad: 15.2 * loose, ridge: 4.5 },
        { t: 0.35, rad: 13.8 * loose, ridge: 3.5 },
        { t: 0.72, rad: 11.2 * loose, ridge: 2.2 },
        { t: 0.94, rad: 12.8 * loose, ridge: 3.0 },
      ];
      rings.forEach(rg => {
        const cx = fr.A[0] + fr.u[0]*rg.t*fr.len, cy = fr.A[1] + fr.u[1]*rg.t*fr.len, cz = fr.A[2] + fr.u[2]*rg.t*fr.len;
        for (let k = 0; k < segs; k++) {
          const th = (k / segs) * Math.PI * 2;
          const rEff = rg.rad + (k === 2 ? rg.ridge : 0);
          nodeSpecs.push({
            p: [cx + (fr.v1[0]*Math.cos(th)+fr.v2[0]*Math.sin(th))*rEff, cy + (fr.v1[1]*Math.cos(th)+fr.v2[1]*Math.sin(th))*rEff, cz + (fr.v1[2]*Math.cos(th)+fr.v2[2]*Math.sin(th))*rEff],
            cloth: false, rig: 'SHIN' + suf
          });
        }
      });
      for (let r = 0; r < rings.length - 1; r++) for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs, a = base + r*segs + k, b = base + r*segs + nk, c = base + (r+1)*segs + nk, d = base + (r+1)*segs + k;
        faces.push([a, b, c], [a, c, d]);
      }
    } else if (kind === 'knee_plates') {
      // Sculpted Armored Knee Shields in front of NKnee!
      const fr = makeBoneFrame(hip, knee);
      const rad = 11.5 * Math.min(1.5, loose), base = nodeSpecs.length;
      const pts = [
        [knee[0], knee[1] + rad*1.15, knee[2] + 13],
        [knee[0] + rad*0.95, knee[1] + rad*0.2, knee[2] + 9],
        [knee[0] + rad*0.65, knee[1] - rad*0.95, knee[2] + 11],
        [knee[0] - rad*0.65, knee[1] - rad*0.95, knee[2] + 11],
        [knee[0] - rad*0.95, knee[1] + rad*0.2, knee[2] + 9],
        [knee[0], knee[1] + 1, knee[2] + 17.5]
      ];
      pts.forEach(p => nodeSpecs.push({ p, cloth: false, rig: 'THIGH' + suf }));
      for (let k = 0; k < 5; k++) faces.push([base + k, base + (k + 1) % 5, base + 5]);
    }
  });

  if (!nodeSpecs.length) return setStatus('Limb design generate nahi ho paya.');
  const labelMap = {
    hakama: 'HakamaPants', thigh_drape: 'ThighCloth', shin_wraps: 'ShinWraps',
    kimono_sleeves: 'KimonoSleeves', pro_hakama_tails: 'ProHakamaTails', arm_capelets: 'ArmCapelets', capsule_wrist_ribbons: 'CapsuleWristRibbons', elbow_ribbons: 'ElbowRibbons', wrist_streamers: 'WristBands',
    arm_gauntlets: 'ArmGauntlets', elbow_guards: 'ElbowGuards', leg_greaves: 'LegGreaves', knee_plates: 'KneePlates'
  };
  appendRiggedPart(`${labelMap[kind] || kind}_${PART_COUNTER}`, nodeSpecs, faces);
}

// ========== DANGLING / SWINGING ORNAMENTS STUDIO (HEAD, CLOTHES, ARMS & LEGS) ==========
function resolveOrnamentAnchors() {
  const mount = document.getElementById('ornMountSel')?.value || 'head_sides';
  const sideMode = document.getElementById('ornSideSel')?.value || 'auto';
  const ox = parseFloat(document.getElementById('ornOffX')?.value) || 0;
  const oy = parseFloat(document.getElementById('ornOffY')?.value) || 0;
  const oz = parseFloat(document.getElementById('ornOffZ')?.value) || 0;
  const hd = BASE_BONES.NHead, h1 = BASE_BONES.NHeadS_1, h2 = BASE_BONES.NHeadS_2, hf = BASE_BONES.NHeadF, top = BASE_BONES.NTop;
  const ch = BASE_BONES.NChest, hp1 = BASE_BONES.NHip_1, hp2 = BASE_BONES.NHip_2;

  if (mount === 'selected_dot') {
    if (!SELECTED_INDICES.length) {
      setStatus('Pehle Pick Dot se kapde/armor/flag par koi dot select karein!');
      return [];
    }
    return SELECTED_INDICES.map(i => {
      const n = MODEL.nodes[i];
      let rig = n.rig_override || '';
      if (!rig) {
        if (n.y >= BASE_BONES.NNeck[1] + 4) rig = 'HELMET';
        else if (n.y >= BASE_BONES.NChest[1] - 8) rig = 'CHEST';
        else if (n.y >= BASE_BONES.NHip_1[1] - 8) rig = 'HIP';
        else rig = n.x >= BASE_BONES.NChest[0] ? 'THIGH_1' : 'THIGH_2';
      }
      return { p: [n.x + ox, n.y + oy, n.z + oz], rig, sgn: n.x >= BASE_BONES.NChest[0] ? 1 : -1 };
    });
  }

  let anchors = [];
  if (mount === 'head_sides') {
    anchors = [
      { p: [h1[0] + 4 + ox, h1[1] - 4 + oy, h1[2] + oz], rig: 'HELMET', sgn: 1 },
      { p: [h2[0] - 4 - ox, h2[1] - 4 + oy, h2[2] + oz], rig: 'HELMET', sgn: -1 },
    ];
  } else if (mount === 'head_back') {
    anchors = [{ p: [hd[0] + ox, hd[1] + 2 + oy, hd[2] - 14 + oz], rig: 'HELMET', sgn: 0 }];
  } else if (mount === 'head_front') {
    anchors = [{ p: [hf[0] + ox, top[1] - 12 + oy, hf[2] + 3 + oz], rig: 'HELMET', sgn: 0 }];
  } else if (mount === 'chest_front') {
    anchors = [{ p: [ch[0] + ox, ch[1] + 10 + oy, ch[2] + 15 + oz], rig: 'CHEST', sgn: 0 }];
  } else if (mount === 'waist_sides') {
    anchors = [
      { p: [hp1[0] + 10 + ox, hp1[1] + 4 + oy, hp1[2] + 6 + oz], rig: 'HIP', sgn: 1 },
      { p: [hp2[0] - 10 - ox, hp2[1] + 4 + oy, hp2[2] + 6 + oz], rig: 'HIP', sgn: -1 },
    ];
  } else if (mount === 'shoulders') {
    const s1 = BASE_BONES.NShoulder_1, s2 = BASE_BONES.NShoulder_2;
    anchors = [
      { p: [s1[0] + 8 + ox, s1[1] - 4 + oy, s1[2] + oz], rig: 'UPPERARM_1', sgn: 1 },
      { p: [s2[0] - 8 - ox, s2[1] - 4 + oy, s2[2] + oz], rig: 'UPPERARM_2', sgn: -1 },
    ];
  } else if (mount === 'elbows') {
    const e1 = BASE_BONES.NElbow_1, e2 = BASE_BONES.NElbow_2;
    anchors = [
      { p: [e1[0] + 5 + ox, e1[1] - 5 + oy, e1[2] - 4 + oz], rig: 'FOREARM_1', sgn: 1 },
      { p: [e2[0] - 5 - ox, e2[1] - 5 + oy, e2[2] - 4 + oz], rig: 'FOREARM_2', sgn: -1 },
    ];
  } else if (mount === 'wrists') {
    const w1 = BASE_BONES.NWrist_1, w2 = BASE_BONES.NWrist_2;
    anchors = [
      { p: [w1[0] + 4 + ox, w1[1] - 4 + oy, w1[2] + oz], rig: 'FOREARM_1', sgn: 1 },
      { p: [w2[0] - 4 - ox, w2[1] - 4 + oy, w2[2] + oz], rig: 'FOREARM_2', sgn: -1 },
    ];
  } else if (mount === 'thighs') {
    const k1 = BASE_BONES.NKnee_1, k2 = BASE_BONES.NKnee_2;
    anchors = [
      { p: [(hp1[0]+k1[0])*0.5 + 11 + ox, (hp1[1]+k1[1])*0.5 + oy, (hp1[2]+k1[2])*0.5 + oz], rig: 'THIGH_1', sgn: 1 },
      { p: [(hp2[0]+k2[0])*0.5 - 11 - ox, (hp2[1]+k2[1])*0.5 + oy, (hp2[2]+k2[2])*0.5 + oz], rig: 'THIGH_2', sgn: -1 },
    ];
  } else if (mount === 'knees') {
    const k1 = BASE_BONES.NKnee_1, k2 = BASE_BONES.NKnee_2;
    anchors = [
      { p: [k1[0] + 9 + ox, k1[1] - 2 + oy, k1[2] + 4 + oz], rig: 'SHIN_1', sgn: 1 },
      { p: [k2[0] - 9 - ox, k2[1] - 2 + oy, k2[2] + 4 + oz], rig: 'SHIN_2', sgn: -1 },
    ];
  } else if (mount === 'ankles') {
    const a1 = BASE_BONES.NAnkle_1, a2 = BASE_BONES.NAnkle_2;
    anchors = [
      { p: [a1[0] + 7 + ox, a1[1] + 5 + oy, a1[2] - 4 + oz], rig: 'SHIN_1', sgn: 1 },
      { p: [a2[0] - 7 - ox, a2[1] + 5 + oy, a2[2] - 4 + oz], rig: 'SHIN_2', sgn: -1 },
    ];
  }

  if (sideMode === 'right') return anchors.filter(a => a.sgn >= 0).slice(0, 1);
  if (sideMode === 'left') return anchors.filter(a => a.sgn <= 0).slice(-1);
  if (sideMode === 'center') return anchors.slice(0, 1);
  return anchors;
}

function spawnOrnament(kind) {
  const anchors = resolveOrnamentAnchors();
  if (!anchors.length) return;
  const sz = parseFloat(document.getElementById('ornSize')?.value) || 1.0;
  const len = parseFloat(document.getElementById('ornLen')?.value) || 18;
  const nodeSpecs = [], faces = [], edges = [];

  anchors.forEach(anc => {
    const [ax, ay, az] = anc.p;
    const rig = anc.rig;
    const driftZ = (rig === 'HELMET') ? -0.18 : -0.12;
    const addRing = (yOff, zOff, rad, segs, cloth) => {
      const b = nodeSpecs.length;
      for (let k = 0; k < segs; k++) {
        const th = (k / segs) * Math.PI * 2;
        nodeSpecs.push({
          p: [ax + rad * Math.cos(th), ay - yOff, az + zOff + rad * Math.sin(th)],
          cloth, rig, mass: 0.06, atten: 0.30
        });
      }
      return b;
    };
    const stitchRings = (rA, rB, segs) => {
      for (let k = 0; k < segs; k++) {
        const nk = (k + 1) % segs;
        faces.push([rA + k, rA + nk, rB + nk], [rA + k, rB + nk, rB + k]);
      }
    };

    if (kind === 'tassel') {
      // Knotted bead anchor (Rigid) -> flared swinging silk tassel (Cloth=1)!
      const segs = 5;
      const r0 = addRing(0, 0, 1.3 * sz, segs, false);
      const r1 = addRing(2.4 * sz, driftZ * 2, 2.3 * sz, segs, false);
      const r2 = addRing(len * 0.32, driftZ * len * 0.32, 1.8 * sz, segs, true);
      const r3 = addRing(len * 0.68, driftZ * len * 0.68, 3.2 * sz, segs, true);
      const r4 = addRing(len, driftZ * len, 4.4 * sz, segs, true);
      stitchRings(r0, r1, segs); stitchRings(r1, r2, segs); stitchRings(r2, r3, segs); stitchRings(r3, r4, segs);
    } else if (kind === 'beads') {
      // Hanging swinging chain of 4 small beads/gems (top pinned, lower 3 beads Cloth=1!)
      const segs = 4, count = 4, step = len / count;
      let prevTip = -1;
      for (let bi = 0; bi < count; bi++) {
        const y0 = bi * step, yMid = y0 + step * 0.5, y1 = y0 + step;
        const cl = bi > 0;
        const rad = (2.1 - bi * 0.12) * sz;
        const topIdx = (prevTip !== -1) ? prevTip : (nodeSpecs.push({ p: [ax, ay - y0, az + driftZ*y0], cloth: false, rig, mass: 0.06, atten: 0.28 }) - 1);
        const rMid = addRing(yMid, driftZ * yMid, rad, segs, cl);
        const botIdx = nodeSpecs.push({ p: [ax, ay - y1, az + driftZ*y1], cloth: cl, rig, mass: 0.06, atten: 0.28 }) - 1;
        for (let k = 0; k < segs; k++) {
          const nk = (k + 1) % segs;
          faces.push([topIdx, rMid + k, rMid + nk], [rMid + nk, rMid + k, botIdx]);
        }
        edges.push([topIdx, botIdx]);
        prevTip = botIdx;
      }
    } else if (kind === 'talisman') {
      // Rectangular samurai amulet / Ofuda paper charm hanging from a pin string (Cloth=1)!
      const rows = 5, cols = 3, base = nodeSpecs.length, w = 5.2 * sz;
      for (let r = 0; r < rows; r++) {
        const vr = r / (rows - 1), yOff = vr * len;
        const wHere = (r === 0) ? 1.4 * sz : w;
        for (let c = 0; c < cols; c++) {
          const u = (c / (cols - 1)) * 2 - 1;
          const wave = r >= 2 ? Math.sin(vr * 4.0) * 1.1 : 0;
          nodeSpecs.push({
            p: [ax + u * wHere * 0.5, ay - yOff, az + driftZ * yOff + wave],
            cloth: r >= 1, rig, mass: 0.05, atten: 0.28
          });
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
        const a = base + r*cols + c, b = a + 1, d = a + cols, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    } else if (kind === 'bell') {
      // Mini Bell / Ghungroo (top pinned, flared bell rim + fluttering mini ribbon tail Cloth=1!)
      const segs = 5;
      const r0 = addRing(0, 0, 1.0 * sz, segs, false);
      const r1 = addRing(3.0 * sz, driftZ * 2, 2.8 * sz, segs, true);
      const r2 = addRing(5.8 * sz, driftZ * 4, 3.8 * sz, segs, true);
      stitchRings(r0, r1, segs); stitchRings(r1, r2, segs);
      // Fluttering mini ribbon hanging out of the bell
      const rb = nodeSpecs.length, rRows = 4, rCols = 2, rw = 2.6 * sz;
      for (let r = 0; r < rRows; r++) {
        const vr = r / (rRows - 1), yOff = 4.5 * sz + vr * Math.max(8, len - 4.5 * sz);
        for (let c = 0; c < rCols; c++) {
          const u = c === 0 ? -0.5 : 0.5;
          nodeSpecs.push({
            p: [ax + u * rw, ay - yOff, az + driftZ * yOff + Math.sin(vr * 5.0) * 1.2],
            cloth: true, rig, mass: 0.05, atten: 0.25
          });
        }
      }
      faces.push([r1, rb, rb + 1]);
      for (let r = 0; r < rRows - 1; r++) {
        const a = rb + r*2, b = a + 1, d = a + 2, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    } else if (kind === 'feather') {
      // Sleek pointed Feather / Mini Kunai pendant (Cloth=1)!
      const rows = 5, base = nodeSpecs.length;
      const widths = [0.8, 2.8, 3.6, 2.2, 0.2];
      for (let r = 0; r < rows; r++) {
        const vr = r / (rows - 1), yOff = vr * len, hw = widths[r] * sz;
        const zOff = driftZ * yOff - Math.sin(vr * Math.PI) * 1.8;
        const cl = r >= 1;
        nodeSpecs.push({ p: [ax - hw, ay - yOff, az + zOff], cloth: cl, rig, mass: 0.05, atten: 0.28 });
        nodeSpecs.push({ p: [ax, ay - yOff, az + zOff + 0.8 * sz], cloth: cl, rig, mass: 0.05, atten: 0.28 });
        nodeSpecs.push({ p: [ax + hw, ay - yOff, az + zOff], cloth: cl, rig, mass: 0.05, atten: 0.28 });
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < 2; c++) {
        const a = base + r*3 + c, b = a + 1, d = a + 3, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    } else if (kind === 'ribbons') {
      // Twin slender flowing headband / hair / arm ribbons!
      [-2.0 * sz, 2.0 * sz].forEach((xOff, idx) => {
        const base = nodeSpecs.length, rows = 6, cols = 2, rw = 2.8 * sz, rLen = len * (idx === 0 ? 1.25 : 0.95);
        for (let r = 0; r < rows; r++) {
          const vr = r / (rows - 1), yOff = vr * rLen * 0.72, zOff = -vr * rLen * 0.65;
          const sway = r >= 1 ? Math.sin(vr * 4.8 + idx * 1.8) * (1.8 * sz) : 0;
          for (let c = 0; c < cols; c++) {
            const u = c === 0 ? -0.5 : 0.5;
            nodeSpecs.push({
              p: [ax + xOff + u * rw + sway, ay - yOff, az + zOff],
              cloth: r >= 1, rig, mass: 0.05, atten: 0.26
            });
          }
        }
        for (let r = 0; r < rows - 1; r++) {
          const a = base + r*2, b = a + 1, d = a + 2, e = d + 1;
          faces.push([a, b, e], [a, e, d]);
        }
      });
    }
  });

  if (!nodeSpecs.length) return;
  const mTag = (document.getElementById('ornMountSel')?.value || 'orn').replace(/_/g, '');
  appendRiggedPart(`Orn_${kind}_${mTag}_${PART_COUNTER}`, nodeSpecs, faces, edges);
}


// ========== ALL-IN-ONE BRIDGE (Model Editor <-> Bundle Studio + presets.json) ==========
let PRESETS_INFO = null;

async function loadPresetsInfo() {
  try {
    const res = await fetch('/mdl/api/presets_info');
    const data = await res.json();
    PRESETS_INFO = data;
    const stEl = document.getElementById('presetsStatus');
    if (!data.found) {
      if (stEl) stEl.textContent = 'presets.json nahi mila — /sdcard/SF2/presets.json mein rakhein aur refresh karein.';
      return;
    }
    if (stEl) stEl.textContent = `Loaded presets.json (${data.weapon_count} Weapons, ${data.ranged_count} Ranged) from ${data.path}`;
    onPresetCatChange();
  } catch (e) {}
}

function onPresetCatChange() {
  if (!PRESETS_INFO || !PRESETS_INFO.found) return;
  const cat = document.getElementById('presetCatSel').value;
  const list = (PRESETS_INFO.subtypes && PRESETS_INFO.subtypes[cat]) || [];
  const sel = document.getElementById('presetSubSel');
  sel.innerHTML = list.map(s => `<option value="${escapeAttr(s.name)}">${escapeAttr(s.name)} (${s.edge_names.length} edges${s.paired ? ', Dual' : ''})</option>`).join('');
  onPresetSubChange();
}

function onPresetSubChange() {
  if (!PRESETS_INFO || !PRESETS_INFO.found) return;
  const cat = document.getElementById('presetCatSel').value;
  const sub = document.getElementById('presetSubSel').value;
  const list = (PRESETS_INFO.subtypes && PRESETS_INFO.subtypes[cat]) || [];
  const item = list.find(x => x.name === sub);
  const box = document.getElementById('presetEdgePreview');
  if (!box) return;
  if (!item || !item.edge_names.length) {
    box.textContent = 'Is subtype mein koi special attack edge nahi hai.';
    return;
  }
  box.innerHTML = `<b>Ref:</b> ${escapeAttr(item.ref || '-')} &nbsp;|&nbsp; <b>Edges:</b> <span style="color:#34d399;">${item.edge_names.map(escapeAttr).join(', ')}</span>`;
}

async function applyPresetEdges() {
  if (!PRESETS_INFO || !PRESETS_INFO.found) return setStatus('presets.json nahi mila!');
  if (!MODEL.nodes.length) return setStatus('Pehle koi weapon/ranged model import ya create karein!');
  const cat = document.getElementById('presetCatSel').value;
  const sub = document.getElementById('presetSubSel').value;
  if (!sub) return;
  pushUndo();
  setStatus(`Applying official ${sub} attack edges from presets.json...`);
  const res = await fetch('/mdl/api/apply_preset_edges', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model: MODEL, category: cat, subtype: sub })
  });
  const data = await res.json();
  if (data.error) return setStatus('Preset Edge Error: ' + data.error);
  MODEL = data.model;
  refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
  setStatus(data.status || `Injected ${sub} attack edges!`);
}

async function sendModelToBundleQueue() {
  const mname = (document.getElementById('modelName').value.trim() || 'custom_model').replace(/\.xml$/i, '');
  if (!MODEL.nodes.length && !document.getElementById('mergeDefBodyChk').checked && !document.getElementById('mergeDefHeadChk')?.checked) {
    return alert('Pehle koi model load ya create karein!');
  }
  setStatus('Building SF2 XML & sending to Bundle Queue...');
  const res = await fetch('/mdl/api/export_xml', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model: MODEL, name: mname, pose: POSE_MODE,
      rig_mode: document.getElementById('rigMode').value,
      cloth_opts: getClothOpts(),
      body_parts: getBodyPartsState(),
      body_capsules: BODY_CAPS,
      head_opts: getHeadOpts(),
      compact: document.getElementById('compactXml').checked,
      save_direct: false
    })
  });
  const data = await res.json();
  if (data.error) return setStatus('Export Error: ' + data.error);
  if (window.parent && window.parent !== window) {
    window.parent.postMessage({
      type: 'SF2_ADD_MODEL_TO_BUNDLE',
      name: mname,
      path: 'gamedata/models/' + mname,
      xml: data.xml
    }, '*');
    setStatus(`Sent "${mname}" to Bundle Studio Queue (gamedata/models/${mname})!`);
  } else {
    setStatus('Standalone /mdl mode — Save XML button use karein ya Main Studio (/) se kholein.');
  }
}

window.addEventListener('message', async (ev) => {
  const msg = ev.data || {};
  if (msg.type === 'SF2_LOAD_MODEL_IN_MDL' && msg.xml) {
    const partNm = (msg.name || 'BundleModel').replace(/\.xml$/i, '');
    setStatus(`Loading "${partNm}" from Bundle Studio...`);
    const res = await fetch('/mdl/api/parse_xml?pose=' + POSE_MODE + '&part=' + encodeURIComponent(partNm), {
      method: 'POST', body: msg.xml
    });
    const data = await res.json();
    if (data.error) return setStatus('XML Parse Error: ' + data.error);
    MODEL = data.model; UNDO_STACK = []; SELECTED_INDICES = []; HIDDEN_PARTS = new Set(); FLAG_CONFIGS = {};
    ACTIVE_PART = partNm; XF_BASE = null; resetXfSlidersUI();
    const syncedCaps = syncImportedCapsulesToEditor(MODEL);
    document.getElementById('modelName').value = partNm;
    refreshPartDropdown(); rebuildModelBuffers(); refreshSelectedNodeUI();
    setStatus(`Opened "${partNm}" from Bundle (${MODEL.nodes.length} dots${syncedCaps ? ', ' + syncedCaps + ' caps' : ''})!`);
  }
});


// ==============================================================================
// v15 ENGINES: CUSTOM CAPSULE BUILDER + SAMURAI KASA HAT + SIGNATURE CLOTH + SAFETY CHECK
// ==============================================================================
let CC_CONFIGS = {};
let KASA_CONFIGS = {};

function onCustomCapPresetZone() {
  const z = document.getElementById('ccZoneSel').value;
  if (z === 'head_top') { document.getElementById('ccOffY').value = '12'; document.getElementById('ccOffZ').value = '0'; document.getElementById('ccMirrorChk').checked = false; }
  else if (z === 'head_front') { document.getElementById('ccOffY').value = '0'; document.getElementById('ccOffZ').value = '10'; document.getElementById('ccMirrorChk').checked = false; }
  else if (z === 'shoulders' || z === 'forearms' || z === 'shins') { document.getElementById('ccOffY').value = '0'; document.getElementById('ccOffZ').value = '0'; document.getElementById('ccMirrorChk').checked = true; }
  else if (z === 'chest_back') { document.getElementById('ccOffY').value = '4'; document.getElementById('ccOffZ').value = '-15'; document.getElementById('ccMirrorChk').checked = false; }
  else { document.getElementById('ccOffY').value = '0'; document.getElementById('ccOffZ').value = '0'; }
  liveUpdateCustomCap();
}

function applyCustomCapTemplate() {
  const p = document.getElementById('ccPresetSel').value;
  if (p === 'hat_cone') {
    document.getElementById('ccR1').value = 26; document.getElementById('ccR2').value = 2.0; document.getElementById('ccLen').value = 18;
    document.getElementById('ccTiltX').value = 0; document.getElementById('ccLeanZ').value = 0;
  } else if (p === 'round_dome') {
    document.getElementById('ccR1').value = 18; document.getElementById('ccR2').value = 14; document.getElementById('ccLen').value = 10;
  } else if (p === 'bracer') {
    document.getElementById('ccR1').value = 9.5; document.getElementById('ccR2').value = 13.5; document.getElementById('ccLen').value = 24;
  } else if (p === 'boot_greave') {
    document.getElementById('ccR1').value = 10.5; document.getElementById('ccR2').value = 15.0; document.getElementById('ccLen').value = 34;
  } else if (p === 'horn_spike') {
    document.getElementById('ccR1').value = 7.0; document.getElementById('ccR2').value = 0.8; document.getElementById('ccLen').value = 30;
    document.getElementById('ccTiltX').value = -24; document.getElementById('ccLeanZ').value = 28;
  } else {
    document.getElementById('ccR1').value = 12; document.getElementById('ccR2').value = 12; document.getElementById('ccLen').value = 26;
  }
  liveUpdateCustomCap();
}

function readCustomCapUI() {
  const cfg = {
    zone: document.getElementById('ccZoneSel').value,
    preset: document.getElementById('ccPresetSel').value,
    mirror: document.getElementById('ccMirrorChk').checked,
    physics: !!document.getElementById('ccPhysicsChk')?.checked,
    r1: parseFloat(document.getElementById('ccR1').value) || 16,
    r2: parseFloat(document.getElementById('ccR2').value) || 4,
    len: parseFloat(document.getElementById('ccLen').value) || 18,
    tiltX: parseFloat(document.getElementById('ccTiltX').value) || 0,
    leanZ: parseFloat(document.getElementById('ccLeanZ').value) || 0,
    offX: parseFloat(document.getElementById('ccOffX').value) || 0,
    offY: parseFloat(document.getElementById('ccOffY').value) || 0,
    offZ: parseFloat(document.getElementById('ccOffZ').value) || 0,
  };
  document.getElementById('vCcR1').textContent = cfg.r1.toFixed(1);
  document.getElementById('vCcR2').textContent = cfg.r2.toFixed(1);
  document.getElementById('vCcLen').textContent = Math.round(cfg.len);
  document.getElementById('vCcTiltX').textContent = Math.round(cfg.tiltX) + '°';
  document.getElementById('vCcLeanZ').textContent = Math.round(cfg.leanZ) + '°';
  return cfg;
}

function loadCustomCapToUI(cfg) {
  if (!cfg) return;
  document.getElementById('ccZoneSel').value = cfg.zone || 'head_top';
  document.getElementById('ccPresetSel').value = cfg.preset || 'hat_cone';
  document.getElementById('ccMirrorChk').checked = !!cfg.mirror;
  if (document.getElementById('ccPhysicsChk')) document.getElementById('ccPhysicsChk').checked = !!cfg.physics;
  document.getElementById('ccR1').value = cfg.r1;
  document.getElementById('ccR2').value = cfg.r2;
  document.getElementById('ccLen').value = cfg.len;
  document.getElementById('ccTiltX').value = cfg.tiltX;
  document.getElementById('ccLeanZ').value = cfg.leanZ;
  document.getElementById('ccOffX').value = cfg.offX;
  document.getElementById('ccOffY').value = cfg.offY;
  document.getElementById('ccOffZ').value = cfg.offZ;
  readCustomCapUI();
}

function refreshCustomCapDropdown() {
  const sel = document.getElementById('ccListSel');
  if (!sel) return;
  const keys = Object.keys(CC_CONFIGS);
  sel.innerHTML = `<option value="">Custom Capsules (${keys.length})</option>` +
    keys.map(k => `<option value="${escapeAttr(k)}" ${k === ACTIVE_PART ? 'selected' : ''}>${escapeAttr(k)}</option>`).join('');
}

function onSelectCustomCap(pName) {
  if (!pName || !CC_CONFIGS[pName]) return;
  selectPartByName(pName);
  loadCustomCapToUI(CC_CONFIGS[pName]);
}

function liveUpdateCustomCap() {
  readCustomCapUI();
  if (!document.getElementById('ccLiveChk')?.checked) return;
  if (CC_CONFIGS[ACTIVE_PART]) buildCustomCapsule(false, true);
}

function getCustomCapAnchors(zone, mirror) {
  const B = BASE_BONES;
  const mid = (a, b) => [(a[0]+b[0])*0.5, (a[1]+b[1])*0.5, (a[2]+b[2])*0.5];
  if (zone === 'head_top') return [{ pos: [...B.NHead], rig: 'HELMET', sgn: 1 }];
  if (zone === 'head_front') return [{ pos: [...B.NHeadF], rig: 'HELMET', sgn: 1 }];
  if (zone === 'chest_front') return [{ pos: [B.NChest[0], B.NChest[1], B.NChest[2] + 10], rig: 'CHEST', sgn: 1 }];
  if (zone === 'chest_back') return [{ pos: [B.NChest[0], B.NChest[1], B.NChest[2] - 12], rig: 'CHEST', sgn: 1 }];
  if (zone === 'waist') return [{ pos: mid(B.NHip_1, B.NHip_2), rig: 'HIP', sgn: 1 }];
  if (zone === 'weapon_1') return [{ pos: [...(B['Weapon-Node2_1'] || B.NWrist_1)], rig: 'WEAPON_1', sgn: 1 }];
  if (zone === 'weapon_2') return [{ pos: [...(B['Weapon-Node2_2'] || B.NWrist_2)], rig: 'WEAPON_2', sgn: -1 }];
  if (zone === 'shoulders') {
    const out = [{ pos: [...B.NShoulder_1], rig: 'CHEST', sgn: 1 }];
    if (mirror) out.push({ pos: [...B.NShoulder_2], rig: 'CHEST', sgn: -1 });
    return out;
  }
  if (zone === 'forearms') {
    const out = [{ pos: mid(B.NElbow_1, B.NWrist_1), rig: 'FOREARM_1', sgn: 1 }];
    if (mirror) out.push({ pos: mid(B.NElbow_2, B.NWrist_2), rig: 'FOREARM_2', sgn: -1 });
    return out;
  }
  if (zone === 'shins') {
    const out = [{ pos: mid(B.NKnee_1, B.NAnkle_1), rig: 'SHIN_1', sgn: 1 }];
    if (mirror) out.push({ pos: mid(B.NKnee_2, B.NAnkle_2), rig: 'SHIN_2', sgn: -1 });
    return out;
  }
  if (zone === 'selected_dot' && SELECTED_INDICES.length && MODEL.nodes[SELECTED_INDICES[0]]) {
    const sn = MODEL.nodes[SELECTED_INDICES[0]];
    return [{ pos: [sn.x, sn.y, sn.z], rig: sn.rig_override || 'CHEST', sgn: 1 }];
  }
  return [{ pos: [...B.NChest], rig: 'CHEST', sgn: 1 }];
}

function buildCustomCapsule(forceNew = false, skipUndo = false) {
  const cfg = readCustomCapUI();
  let partName = (!forceNew && CC_CONFIGS[ACTIVE_PART]) ? ACTIVE_PART : `CustomCap_${cfg.preset}_${PART_COUNTER++}`;
  if (!skipUndo) pushUndo();
  XF_BASE = null; resetXfSlidersUI();

  const oldNodes = new Set(MODEL.nodes.filter(n => n.part === partName).map(n => n.name));
  if (oldNodes.size) {
    const oldEdges = new Set(MODEL.edges.filter(e => oldNodes.has(e.end1) || oldNodes.has(e.end2)).map(e => e.name));
    MODEL.nodes = MODEL.nodes.filter(n => !oldNodes.has(n.name));
    MODEL.edges = MODEL.edges.filter(e => !oldNodes.has(e.end1) && !oldNodes.has(e.end2));
    MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== partName && !oldEdges.has(c.edge));
  }

  const anchors = getCustomCapAnchors(cfg.zone, cfg.mirror);
  if (cfg.mirror && anchors.length === 1 && !['shoulders','forearms','shins'].includes(cfg.zone)) {
    const a0 = anchors[0];
    const cx = BASE_BONES.NChest[0];
    anchors.push({ pos: [2*cx - a0.pos[0], a0.pos[1], a0.pos[2]], rig: a0.rig, sgn: -1 });
  }

  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'CC' + (PART_COUNTER++) + '_';
  const rx = cfg.tiltX * Math.PI / 180;
  anchors.forEach((anc, ai) => {
    const rz = (cfg.leanZ * anc.sgn) * Math.PI / 180;
    const p1 = [anc.pos[0] + cfg.offX * anc.sgn, anc.pos[1] + cfg.offY, anc.pos[2] + cfg.offZ];
    let vx = 0, vy = cfg.len, vz = 0;
    let y1 = vy * Math.cos(rx) - vz * Math.sin(rx), z1 = vy * Math.sin(rx) + vz * Math.cos(rx);
    let x2 = vx * Math.cos(rz) - y1 * Math.sin(rz), y2 = vx * Math.sin(rz) + y1 * Math.cos(rz);
    const p2 = [p1[0] + x2, p1[1] + y2, p1[2] + z1];
    const n1 = `${pref}A${ai+1}`, n2 = `${pref}B${ai+1}`, ed = `${pref}E${ai+1}`, cn = `Capsule_${pref}${ai+1}`;
    const isPhys = !!cfg.physics;
    MODEL.nodes.push(
      { name: n1, type: 'MacroNode', x: p1[0], y: p1[1], z: p1[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: anc.rig },
      { name: n2, type: isPhys ? 'Node' : 'MacroNode', x: p2[0], y: p2[1], z: p2[2], mass: isPhys ? 0.14 : 1.0, fixed: false, cloth: isPhys, attenuation: isPhys ? 0.25 : 0.35, children: [], lcc: [], part: partName, rig_override: anc.rig }
    );
    MODEL.edges.push({ name: ed, end1: n1, end2: n2, collisible: false });
    if (!MODEL.capsules) MODEL.capsules = [];
    MODEL.capsules.push({ name: cn, edge: ed, r1: cfg.r1, r2: cfg.r2, m1: 0.0, m2: 0.0, part: partName });
  });

  CC_CONFIGS[partName] = cfg;
  ACTIVE_PART = partName;
  document.getElementById('expCapsChk').checked = true;
  refreshPartDropdown(); refreshCustomCapDropdown(); rebuildModelBuffers();
  setStatus(`Custom Capsule "${partName}" ready (R1:${cfg.r1.toFixed(1)} -> R2:${cfg.r2.toFixed(1)}, Len:${cfg.len})!`);
}

function deleteSelectedCustomCap() {
  if (!CC_CONFIGS[ACTIVE_PART]) return setStatus('Pehle koi Custom Capsule select karein!');
  deletePartByName(ACTIVE_PART);
}

// ---------- SAMURAI KASA HAT & RIM JHOOMAR BUILDER ----------
function readKasaUI() {
  const cfg = {
    style: document.getElementById('kasaStyle').value,
    ornType: document.getElementById('kasaOrnType').value,
    ornCount: document.getElementById('kasaOrnCount').value,
    rad: parseFloat(document.getElementById('kasaRad').value) || 31,
    h: parseFloat(document.getElementById('kasaH').value) || 18,
    curve: parseFloat(document.getElementById('kasaCurve').value) || 3,
    offY: parseFloat(document.getElementById('kasaOffY').value) || 4,
    tilt: parseFloat(document.getElementById('kasaTilt').value) || 0,
    ornLen: parseFloat(document.getElementById('kasaOrnLen').value) || 18,
  };
  document.getElementById('vKasaRad').textContent = Math.round(cfg.rad);
  document.getElementById('vKasaH').textContent = Math.round(cfg.h);
  document.getElementById('vKasaCurve').textContent = Math.round(cfg.curve);
  document.getElementById('vKasaOffY').textContent = Math.round(cfg.offY);
  document.getElementById('vKasaTilt').textContent = Math.round(cfg.tilt) + '°';
  document.getElementById('vKasaOrnLen').textContent = Math.round(cfg.ornLen);
  return cfg;
}

function loadKasaConfigToUI(cfg) {
  if (!cfg) return;
  document.getElementById('kasaStyle').value = cfg.style || 'classic_kasa';
  document.getElementById('kasaOrnType').value = cfg.ornType || 'jhoomar';
  document.getElementById('kasaOrnCount').value = cfg.ornCount || '8';
  document.getElementById('kasaRad').value = cfg.rad;
  document.getElementById('kasaH').value = cfg.h;
  document.getElementById('kasaCurve').value = cfg.curve;
  document.getElementById('kasaOffY').value = cfg.offY;
  document.getElementById('kasaTilt').value = cfg.tilt;
  document.getElementById('kasaOrnLen').value = cfg.ornLen;
  readKasaUI();
}

function liveUpdateKasaHat() {
  readKasaUI();
  if (!document.getElementById('kasaLiveChk')?.checked) return;
  if (KASA_CONFIGS[ACTIVE_PART]) buildSamuraiKasaHat(false, true);
}

function deleteSelectedKasaHat() {
  if (!KASA_CONFIGS[ACTIVE_PART]) return setStatus('Koi Kasa Hat selected nahi hai!');
  deletePartByName(ACTIVE_PART);
}

function buildSamuraiKasaHat(forceNew = false, skipUndo = false) {
  const cfg = readKasaUI();
  let partName = (!forceNew && KASA_CONFIGS[ACTIVE_PART]) ? ACTIVE_PART : `KasaHat_${PART_COUNTER++}`;
  if (!skipUndo) pushUndo();
  XF_BASE = null; resetXfSlidersUI();

  const oldNodes = new Set(MODEL.nodes.filter(n => n.part === partName).map(n => n.name));
  if (oldNodes.size) {
    const oldEdges = new Set(MODEL.edges.filter(e => oldNodes.has(e.end1) || oldNodes.has(e.end2)).map(e => e.name));
    MODEL.nodes = MODEL.nodes.filter(n => !oldNodes.has(n.name));
    MODEL.tris = MODEL.tris.filter(t => !oldNodes.has(t.n1) && !oldNodes.has(t.n2) && !oldNodes.has(t.n3));
    MODEL.edges = MODEL.edges.filter(e => !oldNodes.has(e.end1) && !oldNodes.has(e.end2));
    MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== partName && !oldEdges.has(c.edge));
  }

  const head = BASE_BONES.NHead, top = BASE_BONES.NTop;
  const cx = (head[0] + top[0]) * 0.5;
  const baseY = top[1] - 9.0 + cfg.offY;
  const cz = (head[2] + top[2]) * 0.5 + 1.5;
  const tiltRad = cfg.tilt * Math.PI / 180;
  const cT = Math.cos(tiltRad), sT = Math.sin(tiltRad);
  const xf = (lx, ly, lz) => {
    const ry = ly * cT - lz * sT, rz = ly * sT + lz * cT;
    return [cx + lx, baseY + ry, cz + rz];
  };

  const verts = [], faces = [], clothSet = new Set();
  const segs = 16;
  const rings = 4;

  const addConeLayer = (R, H, yLift, curveVal) => {
    const apexIdx = verts.length;
    verts.push(xf(0, yLift + H, 0));
    const ringStarts = [];
    for (let r = 1; r <= rings; r++) {
      const t = r / rings;
      let rr = R * t;
      let yy;
      if (cfg.style === 'curved_shogun') {
        yy = yLift + H * Math.pow(1 - t, 1.55) - curveVal * Math.pow(t, 2.2);
      } else if (cfg.style === 'dome_kasa') {
        yy = yLift + H * Math.cos(t * Math.PI * 0.5) - curveVal * 0.5 * t * t;
      } else {
        yy = yLift + H * (1 - t) - curveVal * t * t;
      }
      const st = verts.length;
      ringStarts.push(st);
      for (let s = 0; s < segs; s++) {
        const th = (s / segs) * Math.PI * 2;
        verts.push(xf(rr * Math.cos(th), yy, rr * Math.sin(th)));
      }
    }
    const r0 = ringStarts[0];
    for (let s = 0; s < segs; s++) faces.push([apexIdx, r0 + s, r0 + (s + 1) % segs]);
    for (let r = 0; r < ringStarts.length - 1; r++) {
      const a0 = ringStarts[r], b0 = ringStarts[r + 1];
      for (let s = 0; s < segs; s++) {
        const ns = (s + 1) % segs;
        faces.push([a0 + s, b0 + s, b0 + ns], [a0 + s, b0 + ns, a0 + ns]);
      }
    }
    return ringStarts[ringStarts.length - 1];
  };

  const rimStart = addConeLayer(cfg.rad, cfg.h, 0, cfg.curve);
  if (cfg.style === 'double_kasa') {
    addConeLayer(cfg.rad * 0.62, cfg.h * 0.72, cfg.h * 0.52, cfg.curve * 0.5);
  }

  if (cfg.ornType === 'veil') {
    const vRows = 3;
    let prevRing = [];
    for (let s = 0; s < segs; s++) prevRing.push(rimStart + s);
    for (let vr = 1; vr <= vRows; vr++) {
      const f = vr / vRows;
      const curRing = [];
      for (let s = 0; s < segs; s++) {
        const rp = verts[rimStart + s];
        const flare = 1.0 + f * 0.08;
        const idx = verts.length;
        verts.push([
          cx + (rp[0] - cx) * flare,
          rp[1] - cfg.ornLen * f,
          cz + (rp[2] - cz) * flare - f * 2.0
        ]);
        clothSet.add(idx);
        curRing.push(idx);
      }
      for (let s = 0; s < segs; s++) {
        const ns = (s + 1) % segs;
        faces.push([prevRing[s], curRing[s], curRing[ns]], [prevRing[s], curRing[ns], prevRing[ns]]);
      }
      prevRing = curRing;
    }
  } else if (cfg.ornType !== 'none') {
    let rimIndices = [];
    if (cfg.ornCount === 'sides_2') {
      rimIndices = [0, segs / 2];
    } else if (cfg.ornCount === 'back_5') {
      rimIndices = [10, 11, 12, 13, 14];
    } else {
      const cnt = Math.max(4, parseInt(cfg.ornCount) || 8);
      for (let k = 0; k < cnt; k++) rimIndices.push(Math.round((k * segs) / cnt) % segs);
      rimIndices = Array.from(new Set(rimIndices));
    }

    const L = cfg.ornLen;
    rimIndices.forEach(si => {
      const anchorIdx = rimStart + si;
      const ap = verts[anchorIdx];
      const dx = ap[0] - cx, dz = ap[2] - cz;
      const dl = Math.hypot(dx, dz) || 1;
      const ox = dx / dl, oz = dz / dl;
      const tx = -oz, tz = ox;

      if (cfg.ornType === 'jhoomar') {
        const wTop = 1.4, wBot = 4.2;
        const pM1 = verts.length; verts.push([ap[0] + tx*wTop, ap[1] - L*0.42, ap[2] + tz*wTop]); clothSet.add(pM1);
        const pM2 = verts.length; verts.push([ap[0] - tx*wTop, ap[1] - L*0.42, ap[2] - tz*wTop]); clothSet.add(pM2);
        const pB1 = verts.length; verts.push([ap[0] + tx*wBot + ox*1.2, ap[1] - L, ap[2] + tz*wBot + oz*1.2]); clothSet.add(pB1);
        const pB2 = verts.length; verts.push([ap[0] + ox*1.5, ap[1] - L*1.12, ap[2] + oz*1.5]); clothSet.add(pB2);
        const pB3 = verts.length; verts.push([ap[0] - tx*wBot + ox*1.2, ap[1] - L, ap[2] - tz*wBot + oz*1.2]); clothSet.add(pB3);
        faces.push([anchorIdx, pM1, pM2], [pM1, pB1, pB2], [pM1, pB2, pM2], [pM2, pB2, pB3]);
      } else if (cfg.ornType === 'gold_coins') {
        const steps = 3, segL = L / steps;
        let prev = anchorIdx;
        for (let b = 0; b < steps; b++) {
          const yMid = ap[1] - (b + 0.55) * segL, yBot = ap[1] - (b + 1) * segL;
          const rCoin = 2.6 + (b === steps - 1 ? 0.9 : 0);
          const cL = verts.length; verts.push([ap[0] + tx*rCoin, yMid, ap[2] + tz*rCoin]); clothSet.add(cL);
          const cR = verts.length; verts.push([ap[0] - tx*rCoin, yMid, ap[2] - tz*rCoin]); clothSet.add(cR);
          const cB = verts.length; verts.push([ap[0] + ox*0.6, yBot, ap[2] + oz*0.6]); clothSet.add(cB);
          faces.push([prev, cL, cR], [cL, cB, cR]);
          prev = cB;
        }
      } else if (cfg.ornType === 'crystal_drops') {
        const yM = ap[1] - L * 0.52, yB = ap[1] - L * 1.08, cr = 2.8;
        const c1 = verts.length; verts.push([ap[0] + tx*cr, yM, ap[2] + tz*cr]); clothSet.add(c1);
        const c2 = verts.length; verts.push([ap[0] - tx*cr, yM, ap[2] - tz*cr]); clothSet.add(c2);
        const c3 = verts.length; verts.push([ap[0] + ox*cr, yM, ap[2] + oz*cr]); clothSet.add(c3);
        const c4 = verts.length; verts.push([ap[0] - ox*cr, yM, ap[2] - oz*cr]); clothSet.add(c4);
        const cB = verts.length; verts.push([ap[0] + ox*0.5, yB, ap[2] + oz*0.5]); clothSet.add(cB);
        faces.push([anchorIdx, c1, c3], [anchorIdx, c3, c2], [anchorIdx, c2, c4], [anchorIdx, c4, c1],
                   [c1, cB, c3], [c3, cB, c2], [c2, cB, c4], [c4, cB, c1]);
      } else if (cfg.ornType === 'beads') {
        let prev = anchorIdx;
        const steps = 4, segL = L / steps;
        for (let b = 0; b < steps; b++) {
          const yTop = ap[1] - b * segL, yMid = yTop - segL * 0.5, yBot = yTop - segL;
          const bw = 2.35;
          const bL = verts.length; verts.push([ap[0] + tx*bw, yMid, ap[2] + tz*bw]); clothSet.add(bL);
          const bR = verts.length; verts.push([ap[0] - tx*bw, yMid, ap[2] - tz*bw]); clothSet.add(bR);
          const bB = verts.length; verts.push([ap[0], yBot, ap[2]]); clothSet.add(bB);
          faces.push([prev, bL, bR], [bL, bB, bR]);
          prev = bB;
        }
      } else if (cfg.ornType === 'bells') {
        const bw = 2.6, yBell = ap[1] - L*0.35;
        const b1 = verts.length; verts.push([ap[0] + tx*bw, yBell, ap[2] + tz*bw]); clothSet.add(b1);
        const b2 = verts.length; verts.push([ap[0] - tx*bw, yBell, ap[2] - tz*bw]); clothSet.add(b2);
        const b3 = verts.length; verts.push([ap[0] + ox*bw, yBell, ap[2] + oz*bw]); clothSet.add(b3);
        const t1 = verts.length; verts.push([ap[0] + tx*1.3, ap[1] - L*0.72, ap[2] + tz*1.3]); clothSet.add(t1);
        const t2 = verts.length; verts.push([ap[0] - tx*1.3, ap[1] - L*0.72, ap[2] - tz*1.3]); clothSet.add(t2);
        const tEnd = verts.length; verts.push([ap[0], ap[1] - L*1.08, ap[2]]); clothSet.add(tEnd);
        faces.push([anchorIdx, b1, b3], [anchorIdx, b3, b2], [anchorIdx, b2, b1], [b1, t1, t2], [b1, t2, b2], [t1, tEnd, t2]);
      } else {
        const tw = 2.3;
        const p1 = verts.length; verts.push([ap[0] + tx*tw, ap[1] - L*0.5, ap[2] + tz*tw]); clothSet.add(p1);
        const p2 = verts.length; verts.push([ap[0] - tx*tw, ap[1] - L*0.5, ap[2] - tz*tw]); clothSet.add(p2);
        const p3 = verts.length; verts.push([ap[0] + tx*tw, ap[1] - L, ap[2] + tz*tw]); clothSet.add(p3);
        const p4 = verts.length; verts.push([ap[0] - tx*tw, ap[1] - L, ap[2] - tz*tw]); clothSet.add(p4);
        faces.push([anchorIdx, p1, p2], [p1, p3, p4], [p1, p4, p2]);
      }
    });
  }

  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'KH' + (PART_COUNTER++) + '_';
  const names = [];
  const clM = parseFloat(document.getElementById('clMass').value) || 0.06;
  const clA = parseFloat(document.getElementById('clAtten').value) || 0.32;
  verts.forEach((v, i) => {
    const nm = `${pref}N${i+1}`; names.push(nm);
    const isCl = clothSet.has(i);
    MODEL.nodes.push({
      name: nm, type: isCl ? 'Node' : 'MacroNode', x: v[0], y: v[1], z: v[2],
      mass: isCl ? clM : 1.0, fixed: false, cloth: isCl, attenuation: clA,
      children: [], lcc: [], part: partName, rig_override: 'HELMET'
    });
  });
  faces.forEach((f, i) => {
    MODEL.tris.push({ name: `${pref}T${i+1}`, n1: names[f[0]], n2: names[f[1]], n3: names[f[2]] });
  });

  if (cfg.style === 'capsule_kasa') {
    const cN1 = `${pref}CapBot`, cN2 = `${pref}CapTop`, cEd = `${pref}CapEdge`;
    const pBot = xf(0, 1.0, 0), pTop = xf(0, cfg.h * 0.92, 0);
    MODEL.nodes.push(
      { name: cN1, type: 'MacroNode', x: pBot[0], y: pBot[1], z: pBot[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: 'HELMET' },
      { name: cN2, type: 'MacroNode', x: pTop[0], y: pTop[1], z: pTop[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: 'HELMET' }
    );
    MODEL.edges.push({ name: cEd, end1: cN1, end2: cN2, collisible: false });
    if (!MODEL.capsules) MODEL.capsules = [];
    MODEL.capsules.push({ name: `Capsule_${pref}Crown`, edge: cEd, r1: cfg.rad * 0.56, r2: 2.2, m1: 0, m2: 0, part: partName });
    document.getElementById('expCapsChk').checked = true;
  }

  KASA_CONFIGS[partName] = cfg;
  ACTIVE_PART = partName;
  refreshPartDropdown(); rebuildModelBuffers();
  setStatus(`Samurai Kasa Hat "${partName}" created (${verts.length} dots, ${clothSet.size} flowing jhoomar/cloth dots)!`);
}

// ---------- SIGNATURE CLOTH & BOSS IDENTITY PACK ----------
function spawnSignaturePiece(kind) {
  const B = BASE_BONES, ch = B.NChest, nk = B.NNeck, hp1 = B.NHip_1, hp2 = B.NHip_2;
  if (kind === 'neck_scarf') {
    const verts = [], faces = [], clothSet = new Set();
    const segs = 10, rx = 12.5, rz = 11.5, ny = nk[1] - 6.0;
    for (let r = 0; r < 2; r++) {
      for (let s = 0; s < segs; s++) {
        const th = (s / segs) * Math.PI * 2;
        verts.push([nk[0] + rx * Math.cos(th), ny + r * 6.5, nk[2] + rz * Math.sin(th)]);
      }
    }
    for (let s = 0; s < segs; s++) {
      const ns = (s + 1) % segs;
      faces.push([s, ns, segs + ns], [s, segs + ns, segs + s]);
    }
    [-1, 1].forEach((sgn, ti) => {
      const base = verts.length, rows = 8, cols = 3;
      const tailLen = ti === 0 ? 78 : 64;
      for (let r = 0; r < rows; r++) {
        const t = r / (rows - 1);
        const w = 5.5 + t * 2.5;
        const y = (ny + 2) - t * tailLen * 0.52 + Math.sin(t * 4.5 + ti) * 3.0;
        const z = (nk[2] - 11.5) - t * tailLen * 0.85;
        const xOff = sgn * (4.5 + t * 9.0);
        for (let c = 0; c < cols; c++) {
          const u = (c / (cols - 1)) * 2 - 1;
          const idx = verts.length;
          verts.push([nk[0] + xOff + u * w, y, z + Math.cos(t * 4 + c) * 1.5]);
          if (r >= 1) clothSet.add(idx);
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
        const a = base + r * cols + c, b = a + 1, d = a + cols, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    });
    appendGeneratedPart(`FlowScarf_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'torn_cape') {
    // v19 Real Heavy Choga/Cape: Natural downward drape + Graded Heavy Hem Mass (0.14 -> 0.34) + Cross-Brace Edges!
    const rows = 8, cols = 7, verts = [], faces = [], clothSet = new Set();
    const jag = [0, 10, 3, 14, 4, 11, 1];
    const rowMass = [];
    for (let r = 0; r < rows; r++) {
      const t = r / (rows - 1);
      const halfW = 19 + t * 14;
      for (let c = 0; c < cols; c++) {
        const u = (c / (cols - 1)) * 2 - 1;
        const drop = (r === rows - 1) ? jag[c] : (r === rows - 2 ? jag[c] * 0.45 : 0);
        const y = (nk[1] - 4) - t * 102 - drop;
        const z = (ch[2] - 12.5) - t * 9.5 + (1 - u * u) * 3.5;
        const idx = verts.length;
        verts.push([ch[0] + u * halfW, y, z]);
        rowMass.push(r === 0 ? 1.0 : (0.14 + t * 0.20));
        if (r >= 1) clothSet.add(idx);
      }
    }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
      if (r >= rows - 2 && (c === 1 || c === 4)) continue;
      const a = r * cols + c, b = a + 1, d = a + cols, e = d + 1;
      faces.push([a, b, e], [a, e, d]);
    }
    const startIdx = MODEL.nodes.length;
    const pName = `TornCape_${PART_COUNTER}`;
    appendGeneratedPart(pName, verts, faces, clothSet, 'CHEST');
    for (let k = 0; k < verts.length; k++) {
      const nd = MODEL.nodes[startIdx + k];
      if (nd && nd.cloth) {
        nd.mass = Number(rowMass[k].toFixed(2));
        nd.attenuation = Number((0.40 + (rowMass[k] - 0.14) * 0.65).toFixed(2));
      }
    }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
      if (r >= rows - 2 && (c === 1 || c === 4)) continue;
      const nA = MODEL.nodes[startIdx + r * cols + c]?.name;
      const nE = MODEL.nodes[startIdx + (r + 1) * cols + c + 1]?.name;
      const nB = MODEL.nodes[startIdx + r * cols + c + 1]?.name;
      const nD = MODEL.nodes[startIdx + (r + 1) * cols + c]?.name;
      if (nA && nE) MODEL.edges.push({ name: `CapeBrace_${MODEL.edges.length+1}`, end1: nA, end2: nE, collisible: false });
      if (nB && nD) MODEL.edges.push({ name: `CapeBrace_${MODEL.edges.length+1}`, end1: nB, end2: nD, collisible: false });
    }
    document.getElementById('clRepeats').value = '3';
    if (animPlaying) initClothSim();
  } else if (kind === 'tassets_4') {
    const verts = [], faces = [], clothSet = new Set();
    const hy = (hp1[1] + hp2[1]) * 0.5 + 8.0;
    const panels = [
      { ang: 0, span: 0.72, len: 50 },
      { ang: Math.PI * 0.5, span: 0.65, len: 52 },
      { ang: Math.PI, span: 0.72, len: 50 },
      { ang: Math.PI * 1.5, span: 0.75, len: 58 },
    ];
    panels.forEach(pn => {
      const base = verts.length, rows = 5, cols = 4;
      for (let r = 0; r < rows; r++) {
        const t = r / (rows - 1);
        const radX = 16.5 + t * 9.5, radZ = 14.5 + t * 8.5;
        const y = hy - t * pn.len;
        for (let c = 0; c < cols; c++) {
          const u = (c / (cols - 1)) - 0.5;
          const th = pn.ang + u * pn.span;
          const idx = verts.length;
          verts.push([ch[0] + radX * Math.cos(th), y, ch[2] + radZ * Math.sin(th)]);
          if (r >= 1) clothSet.add(idx);
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
        const a = base + r * cols + c, b = a + 1, d = a + cols, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    });
    appendGeneratedPart(`SamuraiTassets4_${PART_COUNTER}`, verts, faces, clothSet, 'HIP');
  } else if (kind === 'shoulder_mantles') {
    const verts = [], faces = [], clothSet = new Set();
    [1, -1].forEach(sgn => {
      const sh = sgn > 0 ? B.NShoulder_1 : B.NShoulder_2;
      const base = verts.length, rows = 6, cols = 4;
      for (let r = 0; r < rows; r++) {
        const t = r / (rows - 1);
        const y = (sh[1] + 5) - t * 56;
        const zOff = (sh[2] - 2) - t * 14;
        const xCenter = sh[0] + sgn * (4 + t * 8);
        for (let c = 0; c < cols; c++) {
          const u = (c / (cols - 1)) * 2 - 1;
          const idx = verts.length;
          verts.push([xCenter + u * 6.5, y, zOff + u * 5.0]);
          if (r >= 1) clothSet.add(idx);
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
        const a = base + r * cols + c, b = a + 1, d = a + cols, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    });
    appendGeneratedPart(`ShoulderMantles_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'floating_orbs') {
    const verts = [], faces = [];
    const ringR = 34, orbR = 4.6, count = 6;
    const ox = ch[0], oy = nk[1] + 4, oz = ch[2] - 22;
    for (let k = 0; k < count; k++) {
      const ang = (k / count) * Math.PI * 2 + Math.PI / 6;
      const m = buildSphereMesh(ox + Math.cos(ang) * ringR, oy + Math.sin(ang) * ringR, oz, orbR, orbR, orbR, 4, 7);
      const off = verts.length;
      verts.push(...m.verts);
      m.faces.forEach(f => faces.push([f[0] + off, f[1] + off, f[2] + off]));
    }
    appendGeneratedPart(`FloatingOrbs_${PART_COUNTER}`, verts, faces, new Set(), 'CHEST');
  } else if (kind === 'royal_layered_cape') {
    const verts = [], faces = [], clothSet = new Set();
    const rows = 9, cols = 7;
    for (let r = 0; r < rows; r++) {
      const t = r / (rows - 1);
      const halfW = 21 + t * 18;
      for (let c = 0; c < cols; c++) {
        const u = (c / (cols - 1)) * 2 - 1;
        const idx = verts.length;
        const x = ch[0] + u * halfW;
        const y = (ch[1] + 22) - t * 145;
        const z = (ch[2] - 11.5) - t * 24 - Math.sin(t * Math.PI * 1.4) * 7.5 + (u * u) * 5.0;
        verts.push([x, y, z]);
        if (r >= 1) clothSet.add(idx);
      }
    }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
      const a = r * cols + c, b = a + 1, d = a + cols, e = d + 1;
      faces.push([a, b, e], [a, e, d]);
    }
    const base2 = verts.length, r2 = 4;
    for (let r = 0; r < r2; r++) {
      const t = r / (r2 - 1);
      const halfW = 24 + t * 12;
      for (let c = 0; c < cols; c++) {
        const u = (c / (cols - 1)) * 2 - 1;
        const idx = verts.length;
        const x = ch[0] + u * halfW;
        const y = (ch[1] + 24) - t * 48;
        const z = (ch[2] - 15.0) - t * 10 + (u * u) * 6.0;
        verts.push([x, y, z]);
        if (r >= 1) clothSet.add(idx);
      }
    }
    for (let r = 0; r < r2 - 1; r++) for (let c = 0; c < cols - 1; c++) {
      const a = base2 + r * cols + c, b = a + 1, d = a + cols, e = d + 1;
      faces.push([a, b, e], [a, e, d]);
    }
    appendGeneratedPart(`RoyalLayeredCape_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'split_tail_cape') {
    const verts = [], faces = [], clothSet = new Set();
    [-1, 1].forEach((sgn) => {
      const base = verts.length, rows = 9, cols = 4;
      for (let r = 0; r < rows; r++) {
        const t = r / (rows - 1);
        const w = 10 + t * 7.5;
        const xCenter = ch[0] + sgn * (9.5 + t * 11.0);
        const y = (ch[1] + 20) - t * 142;
        const z = (ch[2] - 12.0) - t * 26 - Math.sin(t * 4.0) * 4.5;
        for (let c = 0; c < cols; c++) {
          const u = (c / (cols - 1)) * 2 - 1;
          const idx = verts.length;
          verts.push([xCenter + u * w, y, z + Math.abs(u) * 2.5]);
          if (r >= 1) clothSet.add(idx);
        }
      }
      for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
        const a = base + r * cols + c, b = a + 1, d = a + cols, e = d + 1;
        faces.push([a, b, e], [a, e, d]);
      }
    });
    appendGeneratedPart(`SplitTailCape_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  } else if (kind === 'hooded_cloak_drape') {
    const verts = [], faces = [], clothSet = new Set();
    const rows = 8, cols = 9;
    for (let r = 0; r < rows; r++) {
      const t = r / (rows - 1);
      const halfW = 22 + t * 22;
      for (let c = 0; c < cols; c++) {
        const u = (c / (cols - 1)) * 2 - 1;
        const idx = verts.length;
        const pleat = Math.sin(c * 2.2) * (1.2 + t * 3.2);
        const x = ch[0] + u * halfW;
        const y = (ch[1] + 24) - t * 136;
        const z = (ch[2] - 12.5) - t * 22 + (u * u) * 8.5 + pleat;
        verts.push([x, y, z]);
        if (r >= 1) clothSet.add(idx);
      }
    }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
      const a = r * cols + c, b = a + 1, d = a + cols, e = d + 1;
      faces.push([a, b, e], [a, e, d]);
    }
    appendGeneratedPart(`WideCloakDrape_${PART_COUNTER}`, verts, faces, clothSet, 'CHEST');
  }
}

// ---------- SF2 CRASH & SAFETY CHECKER ----------
async function runSafetyCheck() {
  const rep = document.getElementById('safetyReport');
  rep.innerHTML = 'Checking model safety for SF2 engine...';
  const res = await fetch('/mdl/api/safety_check', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      model: MODEL,
      pose: POSE_MODE,
      rig_mode: document.getElementById('rigMode').value,
      cloth_opts: {
        mass: parseFloat(document.getElementById('clMass').value) || 0.08,
        attenuation: parseFloat(document.getElementById('clAtten').value) || 0.35,
        auto_edges: document.getElementById('clAutoEdges').checked,
        auto_root_pin: document.getElementById('clRootPin').checked,
        edge_repeats: parseInt(document.getElementById('clRepeats').value) || 3,
      }
    })
  });
  const d = await res.json();
  if (d.error) { rep.textContent = 'Check Error: ' + d.error; return; }
  const s = d.summary;
  let html = `<div style="margin-bottom:6px; font-weight:700; color:${d.ok ? '#34d399' : '#fca5a5'};">`
    + `${d.ok ? '✓ SF2 SAFE TO EXPORT' : '✗ ERRORS FOUND — FIX BEFORE EXPORT'} | `
    + `Dots:${s.nodes} • Tris:${s.tris} • CustomCaps:${s.custom_capsules} • Cloth:${s.cloth_nodes}</div>`;
  if (!d.issues.length) {
    html += '<div style="color:#34d399;">✓ Koi crash risk, broken edge ya floating cloth issue nahi mila!</div>';
  } else {
    html += d.issues.map(it => {
      const col = it.level === 'error' ? '#fca5a5' : '#fde68a';
      const tag = it.level === 'error' ? '[ERROR]' : '[WARN]';
      return `<div style="color:${col}; margin-top:4px;"><b>${tag}</b> ${escapeAttr(it.msg)}</div>`;
    }).join('');
  }
  rep.innerHTML = html;
  setStatus(d.ok ? 'Safety Check Passed — SF2 Ready!' : `Safety Check found ${s.errors} error(s) & ${s.warnings} warning(s)!`);
}

function autoFixSafetyIssues() {
  pushUndo();
  const nodeNames = new Set(MODEL.nodes.map(n => n.name));
  MODEL.nodes.forEach(n => {
    ['x','y','z'].forEach(ax => { if (!isFinite(n[ax])) n[ax] = 0; });
  });
  MODEL.tris = MODEL.tris.filter(t => nodeNames.has(t.n1) && nodeNames.has(t.n2) && nodeNames.has(t.n3) && t.n1 !== t.n2 && t.n2 !== t.n3 && t.n1 !== t.n3);
  MODEL.edges = MODEL.edges.filter(e => nodeNames.has(e.end1) && nodeNames.has(e.end2) && e.end1 !== e.end2);
  const validEdges = new Set(Object.keys(SKEL_EDGES));
  MODEL.edges.forEach(e => { if (e.name) validEdges.add(e.name); });
  MODEL.capsules = (MODEL.capsules || []).filter(c => c.edge && validEdges.has(c.edge));
  document.getElementById('clRootPin').checked = true;
  document.getElementById('clAutoEdges').checked = true;
  document.getElementById('clRepeats').value = '3';
  rebuildModelBuffers();
  runSafetyCheck();
  setStatus('Auto-Fix applied! Re-ran Safety Check.');
}


// ==============================================================================
// v16 ENGINES: HANGING POLE/ROPE/MATKA BUILDER + ANTI-SCATTER CLOTH OPTIMIZER
// ==============================================================================
let HP_CONFIGS = {};

function readHangingPropUI() {
  const cfg = {
    preset: document.getElementById('hpPresetSel').value,
    side: parseInt(document.getElementById('hpSideSel').value) || 0,
    poleLen: parseFloat(document.getElementById('hpPoleLen').value) || 34,
    poleAng: parseFloat(document.getElementById('hpPoleAng').value) || 22,
    ropeLen: parseFloat(document.getElementById('hpRopeLen').value) || 22,
    ropeSegs: Math.max(2, parseInt(document.getElementById('hpRopeSegs').value) || 3),
    propSize: parseFloat(document.getElementById('hpPropSize').value) || 12,
    offY: parseFloat(document.getElementById('hpOffY').value) || 6,
  };
  document.getElementById('vHpPoleLen').textContent = Math.round(cfg.poleLen);
  document.getElementById('vHpPoleAng').textContent = Math.round(cfg.poleAng) + '°';
  document.getElementById('vHpRopeLen').textContent = Math.round(cfg.ropeLen);
  document.getElementById('vHpRopeSegs').textContent = cfg.ropeSegs;
  document.getElementById('vHpPropSize').textContent = cfg.propSize.toFixed(1);
  document.getElementById('vHpOffY').textContent = Math.round(cfg.offY);
  return cfg;
}

function loadHangingPropToUI(cfg) {
  if (!cfg) return;
  document.getElementById('hpPresetSel').value = cfg.preset || 'back_pole_matka';
  document.getElementById('hpSideSel').value = String(cfg.side ?? 1);
  document.getElementById('hpPoleLen').value = cfg.poleLen;
  document.getElementById('hpPoleAng').value = cfg.poleAng;
  document.getElementById('hpRopeLen').value = cfg.ropeLen;
  document.getElementById('hpRopeSegs').value = cfg.ropeSegs;
  document.getElementById('hpPropSize').value = cfg.propSize;
  document.getElementById('hpOffY').value = cfg.offY;
  readHangingPropUI();
}

function liveUpdateHangingProp() {
  readHangingPropUI();
  if (!document.getElementById('hpLiveChk')?.checked) return;
  if (HP_CONFIGS[ACTIVE_PART]) buildHangingProp(false, true);
}

function deleteSelectedHangingProp() {
  if (!HP_CONFIGS[ACTIVE_PART]) return setStatus('Pehle koi Hanging Prop select karein!');
  deletePartByName(ACTIVE_PART);
}

const CC_CLOTH_CONFIGS = {};

function readCapsuleClothUI() {
  const len = parseFloat(document.getElementById('ccClothLen').value) || 44;
  const segs = parseInt(document.getElementById('ccClothSegs').value) || 6;
  const rad = parseFloat(document.getElementById('ccClothRad').value) || 4.0;
  const offY = parseFloat(document.getElementById('ccClothOffY').value) || 0;
  document.getElementById('vCcClothLen').textContent = len;
  document.getElementById('vCcClothSegs').textContent = segs;
  document.getElementById('vCcClothRad').textContent = rad.toFixed(1);
  document.getElementById('vCcClothOffY').textContent = offY;
  return {
    preset: document.getElementById('ccClothPresetSel').value,
    mount: document.getElementById('ccClothMountSel').value,
    len, segs, rad, offY
  };
}

function liveUpdateCapsuleCloth() {
  readCapsuleClothUI();
  if (document.getElementById('ccClothLiveChk')?.checked && CC_CLOTH_CONFIGS[ACTIVE_PART]) {
    buildCapsuleCloth(false, true);
  }
}

function deleteSelectedCapsuleCloth() {
  if (!CC_CLOTH_CONFIGS[ACTIVE_PART]) return setStatus('Pehle koi Capsule Cloth part select karein!');
  pushUndo();
  const partName = ACTIVE_PART;
  const oldNodes = new Set(MODEL.nodes.filter(n => n.part === partName).map(n => n.name));
  const oldEdges = new Set(MODEL.edges.filter(e => oldNodes.has(e.end1) || oldNodes.has(e.end2)).map(e => e.name));
  MODEL.nodes = MODEL.nodes.filter(n => !oldNodes.has(n.name));
  MODEL.edges = MODEL.edges.filter(e => !oldNodes.has(e.end1) && !oldNodes.has(e.end2));
  MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== partName && !oldEdges.has(c.edge));
  delete CC_CLOTH_CONFIGS[partName];
  ACTIVE_PART = 'ALL';
  syncAllUI();
  setStatus(`Deleted Capsule Cloth: ${partName}`);
}

function buildCapsuleCloth(forceNew = false, skipUndo = false) {
  const cfg = readCapsuleClothUI();
  const partName = (!forceNew && CC_CLOTH_CONFIGS[ACTIVE_PART]) ? ACTIVE_PART : `CapCloth_${cfg.preset}_${PART_COUNTER++}`;
  if (!skipUndo) pushUndo();
  XF_BASE = null; resetXfSlidersUI();

  const oldNodes = new Set(MODEL.nodes.filter(n => n.part === partName).map(n => n.name));
  if (oldNodes.size) {
    const oldEdges = new Set(MODEL.edges.filter(e => oldNodes.has(e.end1) || oldNodes.has(e.end2)).map(e => e.name));
    MODEL.nodes = MODEL.nodes.filter(n => !oldNodes.has(n.name));
    MODEL.edges = MODEL.edges.filter(e => !oldNodes.has(e.end1) && !oldNodes.has(e.end2));
    MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== partName && !oldEdges.has(c.edge));
  }

  const B = BASE_BONES;
  const ch = B.NChest, hp = [(B.NHip_1[0]+B.NHip_2[0])*0.5, (B.NHip_1[1]+B.NHip_2[1])*0.5, (B.NHip_1[2]+B.NHip_2[2])*0.5];
  const anchors = [];
  if (cfg.mount === 'chest_back') {
    anchors.push({ p: [ch[0], ch[1] + 16 + cfg.offY, ch[2] - 13], rig: 'CHEST', sgn: 0 });
  } else if (cfg.mount === 'shoulders') {
    anchors.push({ p: [B.NShoulder_1[0] + 6, B.NShoulder_1[1] + 2 + cfg.offY, B.NShoulder_1[2] - 6], rig: 'CHEST', sgn: 1 });
    anchors.push({ p: [B.NShoulder_2[0] - 6, B.NShoulder_2[1] + 2 + cfg.offY, B.NShoulder_2[2] - 6], rig: 'CHEST', sgn: -1 });
  } else if (cfg.mount === 'waist') {
    anchors.push({ p: [B.NHip_1[0] + 12, hp[1] + 2 + cfg.offY, hp[2] - 5], rig: 'HIP', sgn: 1 });
    anchors.push({ p: [B.NHip_2[0] - 12, hp[1] + 2 + cfg.offY, hp[2] - 5], rig: 'HIP', sgn: -1 });
  } else if (cfg.mount === 'wrists') {
    anchors.push({ p: [B.NWrist_1[0] + 2, B.NWrist_1[1] + cfg.offY, B.NWrist_1[2] - 2], rig: 'FOREARM_1', sgn: 1 });
    anchors.push({ p: [B.NWrist_2[0] - 2, B.NWrist_2[1] + cfg.offY, B.NWrist_2[2] - 2], rig: 'FOREARM_2', sgn: -1 });
  } else if (cfg.mount === 'weapon') {
    const w = B.NWeapon_1 || B.NWrist_1;
    anchors.push({ p: [w[0], w[1] + cfg.offY, w[2] - 3], rig: 'WEAPON_1', sgn: 1 });
  } else {
    const hd = B.NHead || B.NTop;
    anchors.push({ p: [hd[0], hd[1] + 4 + cfg.offY, hd[2] - 10], rig: 'HEAD', sgn: 0 });
  }

  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'CC' + (PART_COUNTER++) + '_';
  if (!MODEL.capsules) MODEL.capsules = [];

  const addCapsuleChain = (origin, rig, sgn, tag, lenMult = 1.0, radMult = 1.0, zBack = -0.35) => {
    let prevN = null;
    const totalLen = cfg.len * lenMult;
    for (let k = 0; k <= cfg.segs; k++) {
      const t = k / cfg.segs;
      const nn = `${pref}${tag}_${k}`;
      const x = origin[0] + sgn * (t * 8.0);
      const y = origin[1] - t * totalLen * 0.92;
      const z = origin[2] + t * totalLen * zBack;
      MODEL.nodes.push({
        name: nn, type: 'MacroNode', x, y, z,
        mass: k === 0 ? 1.0 : +(0.12 + t * 0.22).toFixed(2),
        fixed: false, cloth: k > 0,
        attenuation: +(0.32 + t * 0.36).toFixed(2),
        children: [], lcc: [], part: partName, rig_override: rig
      });
      if (prevN) {
        const en = `${pref}E_${tag}_${k}`;
        const pA = MODEL.nodes[MODEL.nodes.length - 2], pB = MODEL.nodes[MODEL.nodes.length - 1];
        const elen = Math.max(2, Math.hypot(pB.x - pA.x, pB.y - pA.y, pB.z - pA.z));
        MODEL.edges.push({ name: en, end1: prevN, end2: nn, length: +elen.toFixed(2), cloth: true });
        let r1 = cfg.rad * radMult, r2 = cfg.rad * radMult;
        if (cfg.preset === 'bead_mala') {
          r1 = (k % 2 === 1) ? cfg.rad * 1.15 * radMult : cfg.rad * 0.45 * radMult;
          r2 = (k % 2 === 1) ? cfg.rad * 0.45 * radMult : cfg.rad * 1.15 * radMult;
        } else if (cfg.preset === 'weapon_charm') {
          r1 = k === cfg.segs ? cfg.rad * 1.35 * radMult : cfg.rad * 0.42 * radMult;
          r2 = k === cfg.segs ? cfg.rad * 0.35 * radMult : cfg.rad * 0.48 * radMult;
        } else {
          r1 = cfg.rad * radMult * (1.0 - (k - 1) / cfg.segs * 0.45);
          r2 = cfg.rad * radMult * (1.0 - k / cfg.segs * 0.55);
        }
        MODEL.capsules.push({ name: `${pref}Cap_${tag}_${k}`, edge: en, r1: +r1.toFixed(2), r2: +r2.toFixed(2), m1: 0, m2: 1, part: partName });
      }
      prevN = nn;
    }
  };

  if (cfg.preset === 'halo_ring') {
    const base = anchors[0];
    const ringSegs = Math.max(6, cfg.segs * 2), R = cfg.len * 0.65;
    let prev = null;
    for (let k = 0; k <= ringSegs; k++) {
      const th = -Math.PI * 0.25 + (k / ringSegs) * Math.PI * 1.5;
      const nn = `${pref}Halo_${k}`;
      MODEL.nodes.push({
        name: nn, type: 'MacroNode',
        x: base.p[0] + Math.cos(th) * R, y: base.p[1] + 10 + Math.sin(th) * R, z: base.p[2] - 6,
        mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: base.rig
      });
      if (prev) {
        const en = `${pref}EH_${k}`;
        const pA = MODEL.nodes[MODEL.nodes.length - 2], pB = MODEL.nodes[MODEL.nodes.length - 1];
        const elen = Math.max(2, Math.hypot(pB.x - pA.x, pB.y - pA.y, pB.z - pA.z));
        MODEL.edges.push({ name: en, end1: prev, end2: nn, length: +elen.toFixed(2), cloth: false });
        MODEL.capsules.push({ name: `${pref}CapH_${k}`, edge: en, r1: +(cfg.rad * 0.75).toFixed(2), r2: +(cfg.rad * 0.75).toFixed(2), m1: 0, m2: 1, part: partName });
      }
      prev = nn;
    }
    addCapsuleChain([base.p[0] - R * 0.7, base.p[1] + 4, base.p[2] - 6], base.rig, -1, 'HaloL', 0.65, 0.85, -0.2);
    addCapsuleChain([base.p[0] + R * 0.7, base.p[1] + 4, base.p[2] - 6], base.rig, 1, 'HaloR', 0.65, 0.85, -0.2);
  } else if (cfg.preset === 'cloth_tubes' && anchors.length === 1) {
    const a = anchors[0];
    addCapsuleChain([a.p[0] - 8, a.p[1], a.p[2]], a.rig, -1, 'TubeL', 1.0, 1.0, -0.4);
    addCapsuleChain([a.p[0] + 8, a.p[1], a.p[2]], a.rig, 1, 'TubeR', 1.0, 1.0, -0.4);
  } else {
    anchors.forEach((a, idx) => addCapsuleChain(a.p, a.rig, a.sgn, `C${idx}`, 1.0, 1.0, -0.32));
  }

  CC_CLOTH_CONFIGS[partName] = cfg;
  ACTIVE_PART = partName;
  syncAllUI();
  setStatus(`Capsule Cloth "${partName}" ready! ▶ Anim dabakar smooth round swing dekhein.`);
}

function buildHangingProp(forceNew = false, skipUndo = false) {
  const cfg = readHangingPropUI();
  let partName = (!forceNew && HP_CONFIGS[ACTIVE_PART]) ? ACTIVE_PART : `HangProp_${cfg.preset}_${PART_COUNTER++}`;
  if (!skipUndo) pushUndo();
  XF_BASE = null; resetXfSlidersUI();

  const oldNodes = new Set(MODEL.nodes.filter(n => n.part === partName).map(n => n.name));
  if (oldNodes.size) {
    const oldEdges = new Set(MODEL.edges.filter(e => oldNodes.has(e.end1) || oldNodes.has(e.end2)).map(e => e.name));
    MODEL.nodes = MODEL.nodes.filter(n => !oldNodes.has(n.name));
    MODEL.edges = MODEL.edges.filter(e => !oldNodes.has(e.end1) && !oldNodes.has(e.end2));
    MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== partName && !oldEdges.has(c.edge));
  }

  const B = BASE_BONES;
  const ch = B.NChest, hp = [(B.NHip_1[0]+B.NHip_2[0])*0.5, (B.NHip_1[1]+B.NHip_2[1])*0.5, (B.NHip_1[2]+B.NHip_2[2])*0.5];
  let rig = 'CHEST';
  let basePt = [ch[0] + cfg.side * 10, ch[1] + 10 + cfg.offY, ch[2] - 11];
  let poleDir = [cfg.side * 0.45, Math.sin(cfg.poleAng * Math.PI / 180), -Math.cos(cfg.poleAng * Math.PI / 180)];

  if (cfg.preset === 'shoulder_lantern') {
    const sh = cfg.side >= 0 ? B.NShoulder_1 : B.NShoulder_2;
    basePt = [sh[0] + cfg.side * 4, sh[1] + 4 + cfg.offY, sh[2] - 4];
    poleDir = [cfg.side * 0.75, Math.sin(cfg.poleAng * Math.PI / 180) + 0.25, -0.55];
  } else if (cfg.preset === 'waist_pouch') {
    rig = 'HIP';
    basePt = [hp[0] + cfg.side * 15, hp[1] + 4 + cfg.offY, hp[2] - 4];
    poleDir = [cfg.side * 0.9, -0.1, -0.35];
  } else if (cfg.preset === 'back_talisman') {
    basePt = [ch[0] + cfg.side * 12, ch[1] + 14 + cfg.offY, ch[2] - 12];
    poleDir = [cfg.side * 0.3, Math.sin(cfg.poleAng * Math.PI / 180) + 0.3, -0.9];
  }

  const dl = Math.hypot(poleDir[0], poleDir[1], poleDir[2]) || 1;
  poleDir = [poleDir[0]/dl, poleDir[1]/dl, poleDir[2]/dl];

  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'HP' + (PART_COUNTER++) + '_';
  if (!MODEL.capsules) MODEL.capsules = [];

  const pTip = [basePt[0] + poleDir[0]*cfg.poleLen, basePt[1] + poleDir[1]*cfg.poleLen, basePt[2] + poleDir[2]*cfg.poleLen];
  const nBase = `${pref}PoleBase`, nTip = `${pref}PoleTip`;
  MODEL.nodes.push(
    { name: nBase, type: 'MacroNode', x: basePt[0], y: basePt[1], z: basePt[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: rig },
    { name: nTip, type: 'MacroNode', x: pTip[0], y: pTip[1], z: pTip[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: rig }
  );
  if (cfg.poleLen > 1) {
    const ePole = `${pref}PoleEdge`;
    MODEL.edges.push({ name: ePole, end1: nBase, end2: nTip, collisible: false });
    MODEL.capsules.push({ name: `Capsule_${pref}Pole`, edge: ePole, r1: 2.3, r2: 1.6, m1: 0, m2: 0, part: partName });
  }

  let prevName = nTip;
  let curPt = [...pTip];
  const segLen = cfg.ropeLen / cfg.ropeSegs;
  for (let s = 1; s <= cfg.ropeSegs; s++) {
    curPt = [curPt[0], curPt[1] - segLen, curPt[2]];
    const rName = `${pref}Rope${s}`;
    const rEdge = `${pref}RE${s}`;
    MODEL.nodes.push({
      name: rName, type: 'Node', x: curPt[0], y: curPt[1], z: curPt[2],
      mass: 0.07, fixed: false, cloth: true, attenuation: 0.24,
      children: [], lcc: [], part: partName, rig_override: rig
    });
    MODEL.edges.push({ name: rEdge, end1: prevName, end2: rName, collisible: false });
    MODEL.capsules.push({ name: `Capsule_${pref}Rope${s}`, edge: rEdge, r1: 1.25, r2: 1.25, m1: 0, m2: 0, part: partName });
    prevName = rName;
  }

  const sz = cfg.propSize;
  const nPropMid = `${pref}PropMid`, nPropBot = `${pref}PropBot`;
  const midPt = [curPt[0], curPt[1] - sz * 0.72, curPt[2]];
  const botPt = [curPt[0], curPt[1] - sz * 1.65, curPt[2]];
  MODEL.nodes.push(
    { name: nPropMid, type: 'Node', x: midPt[0], y: midPt[1], z: midPt[2], mass: 0.14, fixed: false, cloth: true, attenuation: 0.22, children: [], lcc: [], part: partName, rig_override: rig },
    { name: nPropBot, type: 'Node', x: botPt[0], y: botPt[1], z: botPt[2], mass: 0.18, fixed: false, cloth: true, attenuation: 0.20, children: [], lcc: [], part: partName, rig_override: rig }
  );
  const eTop = `${pref}PTop`, eBot = `${pref}PBot`, eBrace = `${pref}PBrace`;
  MODEL.edges.push(
    { name: eTop, end1: prevName, end2: nPropMid, collisible: false },
    { name: eBot, end1: nPropMid, end2: nPropBot, collisible: false },
    { name: eBrace, end1: prevName, end2: nPropBot, collisible: false }
  );

  if (cfg.preset === 'back_pole_matka') {
    MODEL.capsules.push(
      { name: `Capsule_${pref}MatkaNeck`, edge: eTop, r1: sz * 0.34, r2: sz * 0.85, m1: 0, m2: 0, part: partName },
      { name: `Capsule_${pref}MatkaBelly`, edge: eBot, r1: sz * 0.92, r2: sz * 0.52, m1: 0, m2: 0, part: partName }
    );
  } else if (cfg.preset === 'shoulder_lantern') {
    MODEL.capsules.push(
      { name: `Capsule_${pref}LantTop`, edge: eTop, r1: sz * 0.62, r2: sz * 0.74, m1: 0, m2: 0, part: partName },
      { name: `Capsule_${pref}LantBot`, edge: eBot, r1: sz * 0.72, r2: sz * 0.25, m1: 0, m2: 0, part: partName }
    );
  } else if (cfg.preset === 'waist_pouch') {
    MODEL.capsules.push(
      { name: `Capsule_${pref}BagTop`, edge: eTop, r1: sz * 0.45, r2: sz * 0.80, m1: 0, m2: 0, part: partName },
      { name: `Capsule_${pref}BagBot`, edge: eBot, r1: sz * 0.82, r2: sz * 0.65, m1: 0, m2: 0, part: partName }
    );
  } else {
    MODEL.capsules.push(
      { name: `Capsule_${pref}BellTop`, edge: eTop, r1: sz * 0.35, r2: sz * 0.68, m1: 0, m2: 0, part: partName },
      { name: `Capsule_${pref}BellBot`, edge: eBot, r1: sz * 0.68, r2: sz * 0.18, m1: 0, m2: 0, part: partName }
    );
  }

  HP_CONFIGS[partName] = cfg;
  ACTIVE_PART = partName;
  document.getElementById('expCapsChk').checked = true;
  document.getElementById('clRootPin').checked = true;
  document.getElementById('clAutoEdges').checked = true;
  document.getElementById('clRepeats').value = '3';
  refreshPartDropdown(); rebuildModelBuffers();
  if (animPlaying) initClothSim();
  setStatus(`Hanging Prop "${partName}" created! ▶ Anim (Jump/Kick/Slash) dabakar real swing dekhein!`);
}

function applyClothPreset(kind) {
  const presets = {
    silk:       { mass: 0.05, atten: 0.22, rep: '3', label: 'Silk / Ribbon (Light & Flowing)' },
    cape:       { mass: 0.08, atten: 0.35, rep: '3', label: 'Battle Cape (SF2 Balanced Official)' },
    heavy:      { mass: 0.14, atten: 0.48, rep: '3', label: 'Heavy Armor Tassel (Controlled Swing)' },
    rope_matka: { mass: 0.16, atten: 0.22, rep: '3', label: 'Rope & Matka (Pendulum Zero-Stretch)' },
  };
  const p = presets[kind] || presets.cape;
  document.getElementById('clMass').value = String(p.mass);
  document.getElementById('clAtten').value = String(p.atten);
  document.getElementById('clRepeats').value = p.rep;
  document.getElementById('clRootPin').checked = true;
  document.getElementById('clAutoEdges').checked = true;
  pushUndo();
  let updated = 0;
  MODEL.nodes.forEach(n => {
    if (n.cloth && (ACTIVE_PART === 'ALL' || (n.part || 'Main') === ACTIVE_PART)) {
      n.mass = p.mass; n.attenuation = p.atten; updated++;
    }
  });
  if (animPlaying) initClothSim();
  setStatus(`Applied SF2 Preset: ${p.label} (${updated} cloth dots updated)!`);
}

function optimizeClothAntiScatter() {
  pushUndo();
  const nameToIdx = {};
  MODEL.nodes.forEach((n, i) => { nameToIdx[n.name] = i; });
  const existing = new Set(MODEL.edges.map(e => e.end1 < e.end2 ? e.end1 + '|' + e.end2 : e.end2 + '|' + e.end1));
  const triAdj = new Map();
  let braceAdded = 0, pinnedAdded = 0;

  MODEL.tris.forEach((t) => {
    const verts = [t.n1, t.n2, t.n3];
    if (!verts.some(nm => MODEL.nodes[nameToIdx[nm]]?.cloth)) return;
    [[t.n1, t.n2, t.n3], [t.n2, t.n3, t.n1], [t.n3, t.n1, t.n2]].forEach(([a, b, opp]) => {
      const ek = a < b ? a + '|' + b : b + '|' + a;
      if (!triAdj.has(ek)) triAdj.set(ek, opp);
      else {
        const opp2 = triAdj.get(ek);
        if (opp && opp2 && opp !== opp2) {
          const dk = opp < opp2 ? opp + '|' + opp2 : opp2 + '|' + opp;
          if (!existing.has(dk)) {
            MODEL.edges.push({ name: `ClothBrace_${MODEL.edges.length+1}`, end1: opp, end2: opp2, collisible: false });
            existing.add(dk);
            braceAdded++;
          }
        }
      }
    });
  });

  const adj = MODEL.nodes.map(() => []);
  const addA = (a, b) => {
    const i = nameToIdx[a], j = nameToIdx[b];
    if (i !== undefined && j !== undefined && i !== j) { adj[i].push(j); adj[j].push(i); }
  };
  MODEL.edges.forEach(e => addA(e.end1, e.end2));
  MODEL.tris.forEach(t => { addA(t.n1, t.n2); addA(t.n2, t.n3); addA(t.n3, t.n1); });

  const visited = new Set();
  MODEL.nodes.forEach((n, start) => {
    if (!n.cloth || visited.has(start)) return;
    const comp = [], q = [start]; visited.add(start);
    let hasRigid = false;
    while (q.length) {
      const cur = q.shift(); comp.push(cur);
      for (const nb of adj[cur]) {
        if (!MODEL.nodes[nb].cloth) hasRigid = true;
        else if (!visited.has(nb)) { visited.add(nb); q.push(nb); }
      }
    }
    if (!hasRigid && comp.length) {
      comp.sort((a, b) => MODEL.nodes[b].y - MODEL.nodes[a].y);
      MODEL.nodes[comp[0]].cloth = false;
      MODEL.nodes[comp[0]].type = 'MacroNode';
      pinnedAdded++;
    }
  });

  document.getElementById('clRootPin').checked = true;
  document.getElementById('clAutoEdges').checked = true;
  document.getElementById('clRepeats').value = '3';
  if (animPlaying) initClothSim();
  rebuildModelBuffers();
  setStatus(`SF2 Anti-Scatter Optimizer Done! +${braceAdded} cross-brace edges, ${pinnedAdded} floating root(s) pinned, Stiffness=3x.`);
}


// ==============================================================================
// v17 ENGINE: DEFAULT HEAD & WAVING TAIL CUSTOMIZER (INDEPENDENT OF BODY!)
// ==============================================================================
function getHeadOpts() {
  const headR = parseFloat(document.getElementById('hdHeadR')?.value || '13') || 13;
  const neckR = parseFloat(document.getElementById('hdNeckR')?.value || '9') || 9;
  const topM2 = parseFloat(document.getElementById('hdTopM2')?.value || '0.50');
  const tailLen = parseFloat(document.getElementById('hdTailLen')?.value || '1.0') || 1.0;
  const tailWid = parseFloat(document.getElementById('hdTailWid')?.value || '1.0') || 1.0;
  return {
    export_head: !!document.getElementById('mergeDefHeadChk')?.checked,
    caps_on: document.getElementById('hdCapsOn')?.checked ?? true,
    mesh_on: document.getElementById('hdMeshOn')?.checked ?? true,
    tail_on: document.getElementById('hdTailOn')?.checked ?? true,
    head_r: headR,
    neck_r: neckR,
    top_m2: isNaN(topM2) ? 0.50 : topM2,
    tail_len: tailLen,
    tail_wid: tailWid,
    tail_mass: parseFloat(document.getElementById('clMass')?.value || '0.08') || 0.08,
    tail_atten: parseFloat(document.getElementById('clAtten')?.value || '0.30') || 0.30,
  };
}

function onHeadCustomizerChange() {
  const ho = getHeadOpts();
  if (document.getElementById('vHdHeadR')) document.getElementById('vHdHeadR').textContent = ho.head_r.toFixed(1);
  if (document.getElementById('vHdNeckR')) document.getElementById('vHdNeckR').textContent = ho.neck_r.toFixed(1);
  if (document.getElementById('vHdTailLen')) document.getElementById('vHdTailLen').textContent = ho.tail_len.toFixed(2) + 'x';
  if (document.getElementById('vHdTailWid')) document.getElementById('vHdTailWid').textContent = ho.tail_wid.toFixed(2) + 'x';
  if (document.getElementById('vHdTopM2')) document.getElementById('vHdTopM2').textContent = ho.top_m2.toFixed(2);
  if (ho.export_head && document.getElementById('lyDefHead')) document.getElementById('lyDefHead').checked = true;
  buildDefaultCharacterBuffers();
  renderGL();
}

function resetHeadCustomizer() {
  document.getElementById('hdCapsOn').checked = true;
  document.getElementById('hdMeshOn').checked = true;
  document.getElementById('hdTailOn').checked = true;
  document.getElementById('hdHeadR').value = '13';
  document.getElementById('hdNeckR').value = '9';
  document.getElementById('hdTailLen').value = '1.0';
  document.getElementById('hdTailWid').value = '1.0';
  document.getElementById('hdTopM2').value = '0.50';
  onHeadCustomizerChange();
  setStatus('Default Head & Tail reset to official SF2 values!');
}

function _injectDefaultHeadEditable(tailOnly) {
  if (!DEF_HEAD) return setStatus('Default Head data load nahi hua!');
  pushUndo();
  const ho = getHeadOpts();
  const hMap = Object.assign({}, BONES);
  const clothSet = new Set();
  DEF_HEAD.nodes.forEach(nd => {
    if (nd.cl) clothSet.add(nd.n);
    if (nd.ch && nd.w && nd.ch.every(c => BONES[c])) {
      let ax=0, ay=0, az=0;
      for (let k=0; k<4; k++) { const bp0=BONES[nd.ch[k]]; ax+=bp0[0]*nd.w[k]; ay+=bp0[1]*nd.w[k]; az+=bp0[2]*nd.w[k]; }
      hMap[nd.n] = [ax, ay, az];
    } else hMap[nd.n] = [...nd.p];
  });
  const tailRoots = ['HEAD-MacroNode108', 'HEAD-MacroNode109', 'HEAD-MacroNode110', 'HEAD-MacroNode111'];
  let rx=0, ry=0, rz=0, rc=0;
  tailRoots.forEach(rn => { if (hMap[rn]) { rx+=hMap[rn][0]; ry+=hMap[rn][1]; rz+=hMap[rn][2]; rc++; } });
  if (rc > 0) {
    rx/=rc; ry/=rc; rz/=rc;
    clothSet.forEach(cn => {
      const p = hMap[cn]; if (!p) return;
      hMap[cn] = [rx + (p[0]-rx)*ho.tail_wid, ry + (p[1]-ry)*ho.tail_wid, rz + (p[2]-rz)*ho.tail_len];
    });
  }

  const selTris = [];
  const needed = new Set();
  DEF_HEAD.tris.forEach(([a, b, c]) => {
    const isT = clothSet.has(a) || clothSet.has(b) || clothSet.has(c);
    if (tailOnly && !isT) return;
    if (!tailOnly && isT && !ho.tail_on) return;
    if (!tailOnly && !isT && !ho.mesh_on) return;
    selTris.push([a, b, c, isT]);
    needed.add(a); needed.add(b); needed.add(c);
  });

  const existingN = new Set(MODEL.nodes.map(n => n.name));
  DEF_HEAD.nodes.forEach(nd => {
    if (!needed.has(nd.n) || existingN.has(nd.n)) return;
    const p = hMap[nd.n] || nd.p;
    const isCl = !!nd.cl;
    MODEL.nodes.push({
      name: nd.n, type: isCl ? 'Node' : 'MacroNode',
      x: p[0], y: p[1], z: p[2],
      mass: isCl ? ho.tail_mass : 1.0, fixed: false, cloth: isCl,
      attenuation: isCl ? ho.tail_atten : 0.35,
      children: nd.ch || [], lcc: nd.w || [],
      part: isCl ? 'DefaultHead_Tail' : 'DefaultHead_Mesh',
      rig_override: 'HELMET'
    });
    existingN.add(nd.n);
  });

  const existingE = new Set(MODEL.edges.map(e => e.end1 < e.end2 ? e.end1+'|'+e.end2 : e.end2+'|'+e.end1));
  selTris.forEach(([a, b, c, isT], idx) => {
    MODEL.tris.push({ name: `HeadTri_${MODEL.tris.length+1}`, n1: a, n2: b, n3: c });
    if (isT) {
      [[a,b],[b,c],[c,a]].forEach(([u,v]) => {
        const pk = u < v ? u+'|'+v : v+'|'+u;
        if (!existingE.has(pk)) {
          MODEL.edges.push({ name: `HeadTailE_${MODEL.edges.length+1}`, end1: u, end2: v, collisible: false });
          existingE.add(pk);
        }
      });
    }
  });

  if (!tailOnly && ho.caps_on) {
    if (!MODEL.capsules) MODEL.capsules = [];
    const exCap = new Set(MODEL.capsules.map(c => c.name));
    DEF_HEAD.caps.forEach(([nm, ed, r1, r2, m1, m2]) => {
      if (exCap.has(nm)) return;
      const ur1 = ed === 'EHead' ? ho.head_r : (ed === 'ENeck' ? ho.neck_r * 1.11 : r1);
      const ur2 = ed === 'EHead' ? ho.head_r : (ed === 'ENeck' ? ho.neck_r * 0.89 : r2);
      const um2 = ed === 'EHead' ? ho.top_m2 : m2;
      MODEL.capsules.push({ name: nm, edge: ed, r1: ur1, r2: ur2, m1, m2: um2, part: 'DefaultHead_Mesh' });
    });
    document.getElementById('expCapsChk').checked = true;
  }

  // Turn off preview duplicate so user sees their editable head cleanly
  if (!tailOnly) {
    document.getElementById('lyDefHead').checked = false;
    document.getElementById('mergeDefHeadChk').checked = false;
  }
  ACTIVE_PART = tailOnly ? 'DefaultHead_Tail' : 'DefaultHead_Mesh';
  document.getElementById('rigMode').value = 'HELMET';
  refreshPartDropdown(); rebuildModelBuffers();
  if (animPlaying) initClothSim();
  setStatus(tailOnly
    ? 'Waving Head Tail loaded as editable dots! Move/Sculpt ya ▶ Anim mein swing test karein.'
    : 'Default Head + Capsules + Waving Tail loaded as editable parts! Ab ispar Topi/Kasa Hat ya Mask jodkar Save XML karein.');
}

function loadDefaultHeadAsEditable() { _injectDefaultHeadEditable(false); }
function loadDefaultHeadTailOnly() { _injectDefaultHeadEditable(true); }


// ==============================================================================
// v18 ENGINES: SMART SPLIT UI + QUICK HEAD TOGGLE + BACK WEAPONS & QUIVER BUILDER
// ==============================================================================
function setViewportLayout(mode) {
  const vp = document.getElementById('viewportWrap');
  ['sb30', 'sb44', 'sb66', 'sbSide'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.remove('on');
  });
  if (mode === 'side' || mode === 'blender') {
    document.body.classList.add('side-split');
    document.body.classList.add('blender-ui');
    if (document.getElementById('sbSide')) document.getElementById('sbSide').classList.add('on');
  } else {
    document.body.classList.remove('side-split');
    document.body.classList.remove('blender-ui');
    const h = mode === '30' ? '30vh' : (mode === '66' ? '66vh' : '44vh');
    if (vp) vp.style.height = h;
    const btnId = mode === '30' ? 'sb30' : (mode === '66' ? 'sb66' : 'sb44');
    if (document.getElementById(btnId)) document.getElementById(btnId).classList.add('on');
  }
  setTimeout(() => { resizeGL(); renderGL(); }, 190);
}

function syncHeadToggleBtn() {
  const chk = document.getElementById('lyDefHead');
  const btn = document.getElementById('sbHeadBtn');
  if (!chk || !btn) return;
  btn.textContent = chk.checked ? 'Head: ON' : 'Head: OFF';
  btn.classList.toggle('on', chk.checked);
}

function quickToggleDefHead() {
  const chk = document.getElementById('lyDefHead');
  if (!chk) return;
  chk.checked = !chk.checked;
  syncHeadToggleBtn();
  buildDefaultCharacterBuffers();
  renderGL();
}

let BW_CONFIGS = {};

function readBackWeaponUI() {
  const cfg = {
    preset: document.getElementById('bwPresetSel').value,
    side: parseInt(document.getElementById('bwSideSel').value) || 1,
    scale: parseFloat(document.getElementById('bwScale').value) || 1.0,
    angle: parseFloat(document.getElementById('bwAngle').value) || 18,
    offY: parseFloat(document.getElementById('bwOffY').value) || 0,
    offZ: parseFloat(document.getElementById('bwOffZ').value) || -4,
  };
  document.getElementById('vBwScale').textContent = cfg.scale.toFixed(2) + 'x';
  document.getElementById('vBwAngle').textContent = Math.round(cfg.angle) + '°';
  document.getElementById('vBwOffY').textContent = Math.round(cfg.offY);
  document.getElementById('vBwOffZ').textContent = Math.round(cfg.offZ);
  return cfg;
}

function loadBackWeaponToUI(cfg) {
  if (!cfg) return;
  document.getElementById('bwPresetSel').value = cfg.preset || 'quiver_arrows';
  document.getElementById('bwSideSel').value = String(cfg.side ?? 1);
  document.getElementById('bwScale').value = cfg.scale;
  document.getElementById('bwAngle').value = cfg.angle;
  document.getElementById('bwOffY').value = cfg.offY;
  document.getElementById('bwOffZ').value = cfg.offZ;
  readBackWeaponUI();
}

function liveUpdateBackWeapon() {
  readBackWeaponUI();
  if (!document.getElementById('bwLiveChk')?.checked) return;
  if (BW_CONFIGS[ACTIVE_PART]) buildBackWeapon(false, true);
}

function deleteSelectedBackWeapon() {
  if (!BW_CONFIGS[ACTIVE_PART]) return setStatus('Pehle koi Back Weapon select karein!');
  deletePartByName(ACTIVE_PART);
}

function buildBackWeapon(forceNew = false, skipUndo = false) {
  const cfg = readBackWeaponUI();
  let partName = (!forceNew && BW_CONFIGS[ACTIVE_PART]) ? ACTIVE_PART : `BackWeapon_${cfg.preset}_${PART_COUNTER++}`;
  if (!skipUndo) pushUndo();
  XF_BASE = null; resetXfSlidersUI();

  const oldNodes = new Set(MODEL.nodes.filter(n => n.part === partName).map(n => n.name));
  if (oldNodes.size) {
    const oldEdges = new Set(MODEL.edges.filter(e => oldNodes.has(e.end1) || oldNodes.has(e.end2)).map(e => e.name));
    MODEL.nodes = MODEL.nodes.filter(n => !oldNodes.has(n.name));
    MODEL.edges = MODEL.edges.filter(e => !oldNodes.has(e.end1) && !oldNodes.has(e.end2));
    MODEL.capsules = (MODEL.capsules || []).filter(c => c.part !== partName && !oldEdges.has(c.edge));
  }

  const ch = BASE_BONES.NChest;
  const cx = ch[0], cy = ch[1] + cfg.offY, cz = ch[2] - 11.5 + cfg.offZ;
  const sc = cfg.scale;
  const rad = (cfg.angle * cfg.side) * Math.PI / 180;
  const pref = (document.getElementById('nodePrefix').value.trim() || 'kl') + 'BW' + (PART_COUNTER++) + '_';
  if (!MODEL.capsules) MODEL.capsules = [];
  let seq = 1;

  const rotXY = (x, y, z, ang = rad) => {
    const ca = Math.cos(ang), sa = Math.sin(ang);
    return [cx + (x * ca - y * sa) * sc, cy + (x * sa + y * ca) * sc, cz + z * sc];
  };
  const addCapSeg = (p1, p2, r1, r2, clothEnd = false) => {
    const n1 = `${pref}N${seq++}`, n2 = `${pref}N${seq++}`, ed = `${pref}E${seq}`;
    MODEL.nodes.push(
      { name: n1, type: 'MacroNode', x: p1[0], y: p1[1], z: p1[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: 'CHEST' },
      { name: n2, type: clothEnd ? 'Node' : 'MacroNode', x: p2[0], y: p2[1], z: p2[2], mass: clothEnd ? 0.08 : 1.0, fixed: false, cloth: clothEnd, attenuation: clothEnd ? 0.28 : 0.35, children: [], lcc: [], part: partName, rig_override: 'CHEST' }
    );
    MODEL.edges.push({ name: ed, end1: n1, end2: n2, collisible: false });
    MODEL.capsules.push({ name: `Capsule_${pref}C${seq}`, edge: ed, r1: r1 * sc, r2: r2 * sc, m1: 0, m2: 0, part: partName });
  };

  const addCapSegRig = (p1, p2, r1, r2, rigName, clothEnd = false) => {
    const n1 = `${pref}N${seq++}`, n2 = `${pref}N${seq++}`, ed = `${pref}E${seq}`;
    MODEL.nodes.push(
      { name: n1, type: 'MacroNode', x: p1[0], y: p1[1], z: p1[2], mass: 1.0, fixed: false, cloth: false, attenuation: 0.35, children: [], lcc: [], part: partName, rig_override: rigName },
      { name: n2, type: clothEnd ? 'Node' : 'MacroNode', x: p2[0], y: p2[1], z: p2[2], mass: clothEnd ? 0.12 : 1.0, fixed: false, cloth: clothEnd, attenuation: clothEnd ? 0.32 : 0.35, children: [], lcc: [], part: partName, rig_override: rigName }
    );
    MODEL.edges.push({ name: ed, end1: n1, end2: n2, collisible: false });
    MODEL.capsules.push({ name: `Capsule_${pref}C${seq}`, edge: ed, r1: r1 * sc, r2: r2 * sc, m1: 0, m2: 0, part: partName });
  };

  if (cfg.preset === 'quiver_arrows' || cfg.preset === 'bow_quiver') {
    addCapSeg(rotXY(0, -25, -2), rotXY(0, -20, -2), 3.8, 4.5);
    addCapSeg(rotXY(0, -20, -2), rotXY(0, 14, -2), 4.4, 6.4);
    addCapSeg(rotXY(0, 12.5, -2), rotXY(0, 16.5, -2), 7.2, 7.0);
    const offsets = [[-3.2, -1.6], [-1.2, -2.6], [1.2, -2.6], [3.2, -1.6], [-1.8, 1.2], [1.8, 1.2]];
    offsets.forEach(([ox, oz], k) => {
      const fan = (k - 2.5) * 1.45;
      const topY = 29 + (k % 3) * 2.6;
      addCapSeg(rotXY(ox, 13, -2 + oz), rotXY(ox + fan, topY, -3.5 + oz), 0.72, 0.72);
      addCapSeg(rotXY(ox + fan * 0.78, topY - 5.5, -3.2 + oz), rotXY(ox + fan * 1.04, topY + 0.8, -3.6 + oz), 2.1, 0.75);
    });
    if (cfg.preset === 'bow_quiver') {
      const ba = -rad * 1.15;
      addCapSeg(rotXY(-4, -36, -5, ba), rotXY(2, -14, -5, ba), 1.3, 1.8);
      addCapSeg(rotXY(2, -14, -5, ba), rotXY(3, 14, -5, ba), 1.8, 1.8);
      addCapSeg(rotXY(3, 14, -5, ba), rotXY(-4, 38, -5, ba), 1.8, 1.2);
      addCapSeg(rotXY(-4, -36, -5, ba), rotXY(-4, 38, -5, ba), 0.45, 0.45);
    }
  } else if (cfg.preset === 'war_fan') {
    addCapSeg(rotXY(0, -34, -3), rotXY(0, -4, -3), 1.8, 2.0);
    addCapSeg(rotXY(0, -4, -3), rotXY(0, 26, -3), 14.5, 16.5);
    addCapSeg(rotXY(-10, 4, -3.2), rotXY(-10, 22, -3.2), 6.5, 7.5);
    addCapSeg(rotXY(10, 4, -3.2), rotXY(10, 22, -3.2), 6.5, 7.5);
    addCapSeg(rotXY(0, -34, -3), rotXY(0, -48, -5), 1.6, 2.8, true);
  } else if (cfg.preset === 'sode_shoulders') {
    [-1, 1].forEach(s => {
      const sh = s > 0 ? BASE_BONES.NShoulder_1 : BASE_BONES.NShoulder_2;
      const sx = sh[0] + s * 6 * sc, sy = sh[1] + 4 * sc + cfg.offY * 0.4, sz = sh[2] + cfg.offZ * 0.3;
      for (let tier = 0; tier < 3; tier++) {
        const ty = sy - tier * 7.5 * sc, out = s * (5 + tier * 2.2) * sc;
        addCapSeg([sx + out, ty, sz - 7 * sc], [sx + out, ty, sz + 7 * sc], 3.4, 3.4);
      }
    });
  } else if (cfg.preset === 'oni_horns') {
    const hd = BASE_BONES.NHead, tp = BASE_BONES.NTop;
    const hy = (hd[1] + tp[1]) * 0.5 + 8 + cfg.offY * 0.3, hz = hd[2] + 9 + cfg.offZ * 0.3;
    [-1, 1].forEach(s => {
      const p0 = [hd[0] + s * 7.5 * sc, hy, hz];
      const p1 = [hd[0] + s * 14 * sc, hy + 11 * sc, hz + 6 * sc];
      const p2 = [hd[0] + s * 11 * sc, hy + 24 * sc, hz + 1 * sc];
      addCapSegRig(p0, p1, 3.6, 2.2, 'HELMET');
      addCapSegRig(p1, p2, 2.2, 0.6, 'HELMET');
    });
  } else if (cfg.preset === 'dual_katanas') {
    [-1, 1].forEach(dir => {
      const a = (28 * dir + cfg.angle * 0.3) * Math.PI / 180;
      const zOff = dir > 0 ? -1.5 : -3.8;
      addCapSeg(rotXY(0, -34, zOff, a), rotXY(0, 18, zOff, a), 1.9, 2.3);
      addCapSeg(rotXY(0, 17, zOff, a), rotXY(0, 19.5, zOff, a), 4.2, 4.2);
      addCapSeg(rotXY(0, 19, zOff, a), rotXY(0, 34, zOff, a), 1.7, 1.85);
    });
  } else if (cfg.preset === 'giant_odachi') {
    addCapSeg(rotXY(0, -46, -2.5), rotXY(0, 16, -2.5), 2.8, 4.6);
    addCapSeg(rotXY(0, 15, -2.5), rotXY(0, 18.5, -2.5), 7.0, 7.0);
    addCapSeg(rotXY(0, 18, -2.5), rotXY(0, 38, -2.5), 2.3, 2.5);
  } else if (cfg.preset === 'twin_naginata') {
    [-1, 1].forEach(dir => {
      const a = (22 * dir + cfg.angle * 0.25) * Math.PI / 180;
      const zOff = dir > 0 ? -1.5 : -3.5;
      addCapSeg(rotXY(0, -44, zOff, a), rotXY(0, 26, zOff, a), 1.5, 1.6);
      addCapSeg(rotXY(0, 25, zOff, a), rotXY(0, 44, zOff, a), 3.4, 0.9);
    });
  } else if (cfg.preset === 'ninja_scroll') {
    addCapSeg(rotXY(0, -24, -4), rotXY(0, 24, -4), 7.5, 7.5);
    addCapSeg(rotXY(0, 23, -4), rotXY(0, 28, -4), 4.2, 3.6);
    addCapSeg(rotXY(0, -28, -4), rotXY(0, -23, -4), 3.6, 4.2);
    addCapSeg(rotXY(-2, -26, -4), rotXY(-6, -42, -7), 1.4, 0.9, true);
    addCapSeg(rotXY(2, -26, -4), rotXY(6, -42, -7), 1.4, 0.9, true);
  } else if (cfg.preset === 'demon_wings') {
    [-1, 1].forEach(s => {
      addCapSeg(rotXY(s * 5, 10, -2, 0), rotXY(s * 26, 26, -10, 0), 3.2, 2.2);
      addCapSeg(rotXY(s * 26, 26, -10, 0), rotXY(s * 44, 18, -16, 0), 2.2, 1.1);
      addCapSeg(rotXY(s * 14, 15, -6, 0), rotXY(s * 34, 4, -14, 0), 2.8, 1.0);
      addCapSeg(rotXY(s * 10, 8, -5, 0), rotXY(s * 26, -10, -12, 0), 2.4, 0.9);
      addCapSeg(rotXY(s * 8, 2, -4, 0), rotXY(s * 18, -18, -10, 0), 2.0, 0.8);
    });
  } else if (cfg.preset === 'kabuto_crest') {
    // Iconic Samurai Kabuto Crescent Moon Crest (Maedate) on forehead (HELMET rig)
    const hd = BASE_BONES.NHead, tp = BASE_BONES.NTop;
    const hy = (hd[1] + tp[1]) * 0.5 + 8 + cfg.offY * 0.3, hz = hd[2] + 12.5 + cfg.offZ * 0.3;
    // Center medallion
    addCapSegRig([hd[0], hy - 2 * sc, hz], [hd[0], hy + 3 * sc, hz], 3.4, 3.4, 'HELMET');
    [-1, 1].forEach(s => {
      const p0 = [hd[0] + s * 2 * sc, hy, hz];
      const p1 = [hd[0] + s * 14 * sc, hy + 8 * sc, hz + 1.5 * sc];
      const p2 = [hd[0] + s * 21 * sc, hy + 21 * sc, hz - 1 * sc];
      addCapSegRig(p0, p1, 2.2, 1.8, 'HELMET');
      addCapSegRig(p1, p2, 1.8, 0.45, 'HELMET');
    });
  } else if (cfg.preset === 'halo_crown') {
    // Divine 10-segment Floating Halo Ring behind the head (HELMET rig)
    const hd = BASE_BONES.NHead, tp = BASE_BONES.NTop;
    const hx = hd[0], hy = tp[1] + 5 + cfg.offY * 0.3, hz = hd[2] - 12 + cfg.offZ * 0.3;
    const radH = 22 * sc, segs = 10;
    for (let i = 0; i < segs; i++) {
      const a1 = (i / segs) * Math.PI * 2, a2 = ((i + 1) / segs) * Math.PI * 2;
      addCapSegRig(
        [hx + Math.cos(a1) * radH, hy + Math.sin(a1) * radH, hz],
        [hx + Math.cos(a2) * radH, hy + Math.sin(a2) * radH, hz],
        1.55, 1.55, 'HELMET'
      );
    }
  } else if (cfg.preset === 'kitsune_ears') {
    // Sharp Twin Kitsune Fox Ears on top of head (HELMET rig)
    const hd = BASE_BONES.NHead, tp = BASE_BONES.NTop;
    const hy = tp[1] - 2 + cfg.offY * 0.3, hz = hd[2] + 2 + cfg.offZ * 0.3;
    [-1, 1].forEach(s => {
      addCapSegRig([hd[0] + s * 6.5 * sc, hy, hz], [hd[0] + s * 11 * sc, hy + 16 * sc, hz - 1 * sc], 4.2, 0.7, 'HELMET');
      addCapSegRig([hd[0] + s * 5 * sc, hy + 2 * sc, hz + 1.5 * sc], [hd[0] + s * 10.5 * sc, hy + 15 * sc, hz - 0.5 * sc], 2.5, 0.5, 'HELMET');
    });
  } else if (cfg.preset === 'dual_axes') {
    // Twin Crossed Battle Axes on back
    [-1, 1].forEach(dir => {
      const a = (30 * dir + cfg.angle * 0.3) * Math.PI / 180;
      const zOff = dir > 0 ? -1.5 : -4.0;
      addCapSeg(rotXY(0, -34, zOff, a), rotXY(0, 26, zOff, a), 1.6, 1.9);
      // Heavy double-sided axe head
      addCapSeg(rotXY(-9, 17, zOff, a), rotXY(9, 17, zOff, a), 5.6, 5.6);
      addCapSeg(rotXY(-7, 23, zOff, a), rotXY(7, 23, zOff, a), 3.6, 3.6);
    });
  } else if (cfg.preset === 'kanabo_club') {
    // Giant Oni Spiked Kanabo War Club across the back
    addCapSeg(rotXY(0, -40, -3), rotXY(0, -14, -3), 2.1, 2.5);
    addCapSeg(rotXY(0, -14, -3), rotXY(0, 34, -3), 3.2, 6.4);
    // Stud rings along the heavy barrel
    [-4, 8, 20, 30].forEach(yy => {
      addCapSeg(rotXY(-5.5, yy, -3), rotXY(5.5, yy, -3), 1.3, 1.3);
    });
  } else if (cfg.preset === 'sashimono_flag') {
    // Samurai Back War Banner: Rigid L-Pole + Waving Cloth Flag!
    const pBase = rotXY(6 * cfg.side, -18, -4, 0);
    const pTop = rotXY(6 * cfg.side, 48, -6, 0);
    const pArm = rotXY(6 * cfg.side, 48, -28, 0);
    addCapSeg(pBase, pTop, 1.5, 1.3);
    addCapSeg(pTop, pArm, 1.2, 1.0);
    // Waving cloth banner hanging from top arm
    const rows = 5, cols = 4, verts = [], faces = [], clothSet = new Set();
    for (let r = 0; r < rows; r++) {
      const t = r / (rows - 1);
      for (let c = 0; c < cols; c++) {
        const u = c / (cols - 1);
        const idx = verts.length;
        verts.push([
          pTop[0] + (pArm[0] - pTop[0]) * u,
          pTop[1] - t * 44 * sc,
          pTop[2] + (pArm[2] - pTop[2]) * u - Math.sin(t * Math.PI) * 2.0
        ]);
        if (r >= 1 && c >= 1) clothSet.add(idx);
      }
    }
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
      const a = r * cols + c, b = a + 1, d = a + cols, e = d + 1;
      faces.push([a, b, e], [a, e, d]);
    }
    const startIdx = MODEL.nodes.length;
    verts.forEach((v, idx) => {
      const isCl = clothSet.has(idx);
      MODEL.nodes.push({
        name: `${pref}F${idx}`, type: isCl ? 'Node' : 'MacroNode',
        x: v[0], y: v[1], z: v[2],
        mass: isCl ? 0.14 : 1.0, fixed: false, cloth: isCl, attenuation: isCl ? 0.36 : 0.35,
        children: [], lcc: [], part: partName, rig_override: 'CHEST'
      });
    });
    faces.forEach(([a, b, c], fi) => {
      MODEL.tris.push({ name: `${pref}FT${fi}`, n1: MODEL.nodes[startIdx + a].name, n2: MODEL.nodes[startIdx + b].name, n3: MODEL.nodes[startIdx + c].name });
    });
  } else if (cfg.preset === 'dragon_tail') {
    // Multi-segment Swinging Dragon / Demon Tail attached to Hip (HIP rig + Cloth=1!)
    const hp = [(BASE_BONES.NHip_1[0] + BASE_BONES.NHip_2[0]) * 0.5, (BASE_BONES.NHip_1[1] + BASE_BONES.NHip_2[1]) * 0.5 + cfg.offY * 0.3, (BASE_BONES.NHip_1[2] + BASE_BONES.NHip_2[2]) * 0.5 - 8 + cfg.offZ * 0.3];
    const segs = 6;
    let prevName = null;
    for (let s = 0; s <= segs; s++) {
      const t = s / segs;
      const nm = `${pref}Tail${s}`;
      const isCl = s >= 1;
      MODEL.nodes.push({
        name: nm, type: isCl ? 'Node' : 'MacroNode',
        x: hp[0],
        y: hp[1] - t * 34 * sc + Math.sin(t * Math.PI) * 6 * sc,
        z: hp[2] - t * 52 * sc,
        mass: isCl ? Number((0.12 + t * 0.12).toFixed(2)) : 1.0,
        fixed: false, cloth: isCl, attenuation: isCl ? 0.28 : 0.35,
        children: [], lcc: [], part: partName, rig_override: 'HIP'
      });
      if (prevName) {
        const ed = `${pref}TE${s}`;
        MODEL.edges.push({ name: ed, end1: prevName, end2: nm, collisible: false });
        MODEL.capsules.push({ name: `Capsule_${pref}T${s}`, edge: ed, r1: (4.8 - t * 3.4) * sc, r2: (4.2 - t * 3.2) * sc, m1: 0, m2: 0, part: partName });
      }
      prevName = nm;
    }
  }

  BW_CONFIGS[partName] = cfg;
  ACTIVE_PART = partName;
  document.getElementById('expCapsChk').checked = true;
  refreshPartDropdown(); rebuildModelBuffers();
  if (animPlaying) initClothSim();
  setStatus(`Added Back Weapon "${partName}"! Sliders se size/angle adjust karein.`);
}


document.addEventListener('focusout', (e) => {
  if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT')) {
    setTimeout(() => {
      const vp = document.getElementById('mdlVpMeta');
      if (vp) {
        const isDesk = document.documentElement.classList.contains('desktop-mode');
        vp.setAttribute('content', isDesk
          ? 'width=1120, maximum-scale=1.0, user-scalable=no'
          : 'width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no');
      }
      if (typeof resizeGL === 'function') resizeGL();
    }, 60);
  }
});


// ==============================================================================
// v20 ENGINES: BLENDER LANDSCAPE UI + INTERACTIVE BONE-DRAG + SNAP-TO-BONE + LOCK
// ==============================================================================
let DRAG_BONE_NAME = null;
const LOCKED_PARTS = new Set();

const BONE_CHILDREN_MAP = {
  NChest: ['NNeck','NHead','NTop','NHeadF','NHeadS_1','NHeadS_2','NChestF','NChestS_1','NChestS_2',
           'NShoulder_1','NElbow_1','NWrist_1','NKnuckles_1','NKnucklesS_1','NFingertip_1',
           'NShoulder_2','NElbow_2','NWrist_2','NKnuckles_2','NKnucklesS_2','NFingertip_2'],
  NNeck: ['NHead','NTop','NHeadF','NHeadS_1','NHeadS_2'],
  NHead: ['NTop','NHeadF','NHeadS_1','NHeadS_2'],
  NShoulder_1: ['NElbow_1','NWrist_1','NKnuckles_1','NKnucklesS_1','NFingertip_1'],
  NElbow_1: ['NWrist_1','NKnuckles_1','NKnucklesS_1','NFingertip_1'],
  NWrist_1: ['NKnuckles_1','NKnucklesS_1','NFingertip_1'],
  NShoulder_2: ['NElbow_2','NWrist_2','NKnuckles_2','NKnucklesS_2','NFingertip_2'],
  NElbow_2: ['NWrist_2','NKnuckles_2','NKnucklesS_2','NFingertip_2'],
  NWrist_2: ['NKnuckles_2','NKnucklesS_2','NFingertip_2'],
  NHip_1: ['NKnee_1','NAnkle_1','NHeel_1','NToe_1'],
  NKnee_1: ['NAnkle_1','NHeel_1','NToe_1'],
  NAnkle_1: ['NHeel_1','NToe_1'],
  NHip_2: ['NKnee_2','NAnkle_2','NHeel_2','NToe_2'],
  NKnee_2: ['NAnkle_2','NHeel_2','NToe_2'],
  NAnkle_2: ['NHeel_2','NToe_2'],
};

function boneNameToRigProfile(bName) {
  if (/Head|Top|Neck/.test(bName)) return 'HELMET';
  if (/Chest/.test(bName)) return 'CHEST';
  if (/Stomach/.test(bName)) return 'STOMACH';
  if (/Hip|Pelvis/.test(bName)) return 'HIP';
  if (/Shoulder_1/.test(bName)) return 'UPPERARM_1';
  if (/Elbow_1|Wrist_1|Knuckles_1|Finger.*_1/.test(bName)) return 'FOREARM_1';
  if (/Shoulder_2/.test(bName)) return 'UPPERARM_2';
  if (/Elbow_2|Wrist_2|Knuckles_2|Finger.*_2/.test(bName)) return 'FOREARM_2';
  if (/Knee_1/.test(bName)) return 'THIGH_1';
  if (/Ankle_1|Heel_1|Toe.*_1/.test(bName)) return 'SHIN_1';
  if (/Knee_2/.test(bName)) return 'THIGH_2';
  if (/Ankle_2|Heel_2|Toe.*_2/.test(bName)) return 'SHIN_2';
  return 'CHEST';
}

function pickNearestBone2D(mx, my, maxDist = 40) {
  let best = null, bestD = maxDist;
  Object.keys(BONES).forEach(k => {
    const sp = project3D(BONES[k]);
    if (!sp) return;
    const d = Math.hypot(sp.sx - mx, sp.sy - my);
    if (d < bestD) { bestD = d; best = k; }
  });
  return best;
}

function dragBoneHierarchy(rootBone, dx, dy) {
  if (!BONES[rootBone]) return;
  const scale = cam.dist * 0.0020, rx = Math.cos(cam.yaw), rz = -Math.sin(cam.yaw);
  const wx = dx * rx * scale, wy = -dy * scale, wz = dx * rz * scale;
  const moveList = [rootBone, ...(BONE_CHILDREN_MAP[rootBone] || [])];
  const seen = new Set();
  moveList.forEach(bn => {
    if (seen.has(bn) || !BONES[bn]) return;
    seen.add(bn);
    BONES[bn][0] += wx;
    BONES[bn][1] += wy;
    BONES[bn][2] += wz;
  });
  buildDefaultCharacterBuffers();
  rebuildModelBuffers();
}

function resetManualBonePose() {
  DRAG_BONE_NAME = null;
  BONES = {};
  Object.keys(BASE_BONES).forEach(k => { BONES[k] = [...BASE_BONES[k]]; });
  const pill = document.getElementById('poseBonePill');
  if (pill) pill.textContent = 'Blender Pose';
  buildDefaultCharacterBuffers();
  rebuildModelBuffers();
  setStatus('Skeleton Pose reset to default!');
}

function toggleLockActivePart() {
  if (!ACTIVE_PART || ACTIVE_PART === 'ALL') return setStatus('Lock karne ke liye pehle koi ek Armor Part select karein!');
  if (LOCKED_PARTS.has(ACTIVE_PART)) LOCKED_PARTS.delete(ACTIVE_PART);
  else LOCKED_PARTS.add(ACTIVE_PART);
  syncLockPartBtn();
  setStatus(LOCKED_PARTS.has(ACTIVE_PART)
    ? `🔒 Locked "${ACTIVE_PART}" — ab iske dots galti se nahi hilenge!`
    : `🔓 Unlocked "${ACTIVE_PART}" — ab edit kar sakte hain.`);
}

function syncLockPartBtn() {
  const btn = document.getElementById('lockPartBtn');
  if (!btn) return;
  const isLocked = ACTIVE_PART && ACTIVE_PART !== 'ALL' && LOCKED_PARTS.has(ACTIVE_PART);
  btn.textContent = isLocked ? '🔒 Locked' : '🔓 Unlocked';
  btn.classList.toggle('on', isLocked);
}

function snapSelectedToBone(bName) {
  const targetPos = BONES[bName] || BASE_BONES[bName];
  if (!targetPos) return;
  let targetIndices = [];
  if (SELECTED_INDICES.length > 0) {
    targetIndices = [...SELECTED_INDICES];
  } else if (ACTIVE_PART && ACTIVE_PART !== 'ALL') {
    MODEL.nodes.forEach((n, i) => { if ((n.part || 'Main') === ACTIVE_PART) targetIndices.push(i); });
  }
  if (!targetIndices.length) return setStatus('Pehle koi Armor Part ya Dots select karein, phir Snap Bone se bone par tap karein!');

  // Respect lock
  const partName = MODEL.nodes[targetIndices[0]]?.part || 'Main';
  if (LOCKED_PARTS.has(partName)) return setStatus(`"${partName}" LOCKED hai — Snap karne ke liye pehle unlock karein.`);

  pushUndo();
  let cx = 0, cy = 0, cz = 0;
  targetIndices.forEach(i => { cx += MODEL.nodes[i].x; cy += MODEL.nodes[i].y; cz += MODEL.nodes[i].z; });
  cx /= targetIndices.length; cy /= targetIndices.length; cz /= targetIndices.length;

  const dx = targetPos[0] - cx, dy = targetPos[1] - cy, dz = targetPos[2] - cz;
  const rigProf = boneNameToRigProfile(bName);
  targetIndices.forEach(i => {
    const nd = MODEL.nodes[i];
    nd.x += dx; nd.y += dy; nd.z += dz;
    nd.rig_override = rigProf;
    nd.children = []; nd.lcc = [];
  });
  rebuildModelBuffers();
  refreshSelectedNodeUI();
  setStatus(`🧲 Snapped ${targetIndices.length} dot(s) directly to ${bName} (Rig: ${rigProf})!`);
}

window.addEventListener('pointerup', () => { DRAG_BONE_NAME = null; });

function autoApplyBlenderLayout() {
  if (window.innerWidth > window.innerHeight || window.innerWidth >= 700) {
    setViewportLayout('blender');
  }
}
window.addEventListener('resize', () => {
  if (window.innerWidth > window.innerHeight && !document.body.classList.contains('blender-ui')) {
    setViewportLayout('blender');
  }
});
setTimeout(autoApplyBlenderLayout, 250);


// ==============================================================================
// v21 BLENDER POPOVER MENU + COLLAPSIBLE PANEL + CLEAN LABELS TOGGLE
// ==============================================================================
function toggleBlenderMenu() {
  const pop = document.getElementById('blenderPopover');
  const bd = document.getElementById('blenderPopoverBackdrop');
  const btn = document.getElementById('blAddMenuBtn');
  const isOpen = pop.style.display === 'block';
  pop.style.display = isOpen ? 'none' : 'block';
  bd.style.display = isOpen ? 'none' : 'block';
  if (btn) btn.classList.toggle('on', !isOpen);
}

function closeBlenderMenu() {
  const pop = document.getElementById('blenderPopover');
  const bd = document.getElementById('blenderPopoverBackdrop');
  const btn = document.getElementById('blAddMenuBtn');
  if (pop) pop.style.display = 'none';
  if (bd) bd.style.display = 'none';
  if (btn) btn.classList.remove('on');
}

function toggleRightPanel() {
  document.body.classList.toggle('panel-collapsed');
  const btn = document.getElementById('blPanelToggleBtn');
  const collapsed = document.body.classList.contains('panel-collapsed');
  if (btn) btn.classList.toggle('on', !collapsed);
  setTimeout(() => { resizeGL(); renderGL(); }, 180);
}

function quickToggleLabels() {
  const chk = document.getElementById('lyLabels');
  const btn = document.getElementById('dockLblBtn');
  if (!chk) return;
  chk.checked = !chk.checked;
  if (btn) btn.classList.toggle('on', chk.checked);
  renderGL();
}

function blAction(kind, val) {
  closeBlenderMenu();
  if (kind === 'tab') {
    document.body.classList.remove('panel-collapsed');
    const tabMap = { project: 0, transform: 1, dots: 2, capsules: 3, build: 4, xml: 5 };
    const tabs = document.querySelectorAll('.tabs .tab');
    const tEl = tabs[tabMap[val] ?? 0];
    if (tEl) switchTab(val, tEl);
    setTimeout(() => { resizeGL(); renderGL(); }, 180);
  } else if (kind === 'bw') {
    const sel = document.getElementById('bwPresetSel');
    if (sel) sel.value = val;
    if (typeof buildBackWeapon === 'function') buildBackWeapon(true);
    openAdjustHub();
  } else if (kind === 'hp') {
    const sel = document.getElementById('hpPresetSel');
    if (sel) sel.value = val;
    if (typeof buildHangingProp === 'function') buildHangingProp(true);
    openAdjustHub();
  } else if (kind === 'sig') {
    if (typeof spawnSignaturePiece === 'function') spawnSignaturePiece(val);
    openAdjustHub();
  } else if (kind === 'limb') {
    if (typeof spawnLimbDesign === 'function') spawnLimbDesign(val);
    openAdjustHub();
  } else if (kind === 'fn' && typeof window[val] === 'function') {
    window[val]();
  }
}


// ==============================================================================
// v23 ENGINE: BLENDER OUTLINER PART MANAGER + UNIFIED ADJUST HUB + SAFE DELETE
// ==============================================================================
function openAdjustHub() {
  document.body.classList.remove('panel-collapsed');
  const tabs = document.querySelectorAll('.tabs .tab');
  if (tabs[1]) switchTab('transform', tabs[1]);
  updateAdjustHubHeader();
  setTimeout(() => { resizeGL(); renderGL(); }, 160);
}

function updateAdjustHubHeader() {
  const el = document.getElementById('adjPartTitle');
  if (!el) return;
  if (!ACTIVE_PART || ACTIVE_PART === 'ALL') {
    el.textContent = `Active: All Parts (${MODEL.nodes.length} dots)`;
  } else {
    const cnt = MODEL.nodes.filter(n => (n.part || 'Main') === ACTIVE_PART).length;
    const lk = LOCKED_PARTS.has(ACTIVE_PART) ? ' 🔒' : '';
    el.textContent = `Active: ${ACTIVE_PART} (${cnt} dots)${lk}`;
  }
}

function deleteActivePartConfirm() {
  if (!MODEL.nodes.length) return setStatus('Delete karne ke liye koi custom part nahi hai.');
  if (!ACTIVE_PART || ACTIVE_PART === 'ALL') {
    if (confirm('Kya aap saare custom parts delete karna chahte hain?')) clearCustomModel();
    return;
  }
  const nm = ACTIVE_PART;
  deletePartByName(nm);
  updateAdjustHubHeader();
  setStatus(`🗑 Deleted "${nm}"! (Galti se hua ho to upar Undo dabayein)`);
}

function toggleHideActivePart() {
  if (!ACTIVE_PART || ACTIVE_PART === 'ALL') return setStatus('Hide karne ke liye pehle koi ek part chunein.');
  if (HIDDEN_PARTS.has(ACTIVE_PART)) HIDDEN_PARTS.delete(ACTIVE_PART);
  else HIDDEN_PARTS.add(ACTIVE_PART);
  refreshPartDropdown(); rebuildModelBuffers();
}

function snapActivePartToQuickBone() {
  const bName = document.getElementById('adjQuickBoneSel')?.value || 'NChest';
  snapSelectedToBone(bName);
  updateAdjustHubHeader();
}

function duplicateActivePart() {
  if (!ACTIVE_PART || ACTIVE_PART === 'ALL') return setStatus('Duplicate karne ke liye koi ek part chunein!');
  const srcNodes = MODEL.nodes.filter(n => (n.part || 'Main') === ACTIVE_PART);
  if (!srcNodes.length) return;
  pushUndo();
  const newPart = `${ACTIVE_PART}_Copy${PART_COUNTER++}`;
  const nameMap = {};
  srcNodes.forEach((n, idx) => {
    const nn = `${n.name}_c${PART_COUNTER}_${idx}`;
    nameMap[n.name] = nn;
    MODEL.nodes.push({
      ...n, name: nn, x: n.x + 8, y: n.y, z: n.z,
      children: [], lcc: [], part: newPart
    });
  });
  const srcSet = new Set(srcNodes.map(n => n.name));
  const edgeMap = {};
  MODEL.edges.forEach((e, idx) => {
    if (srcSet.has(e.end1) && srcSet.has(e.end2)) {
      const ne = `${e.name}_c${PART_COUNTER}_${idx}`;
      edgeMap[e.name] = ne;
      MODEL.edges.push({ ...e, name: ne, end1: nameMap[e.end1], end2: nameMap[e.end2] });
    }
  });
  MODEL.tris.forEach((t, idx) => {
    if (srcSet.has(t.n1) && srcSet.has(t.n2) && srcSet.has(t.n3)) {
      MODEL.tris.push({ name: `${t.name}_c${PART_COUNTER}_${idx}`, n1: nameMap[t.n1], n2: nameMap[t.n2], n3: nameMap[t.n3] });
    }
  });
  (MODEL.capsules || []).forEach((c, idx) => {
    if (edgeMap[c.edge]) {
      MODEL.capsules.push({ ...c, name: `${c.name}_c${PART_COUNTER}_${idx}`, edge: edgeMap[c.edge], part: newPart });
    }
  });
  ACTIVE_PART = newPart;
  refreshPartDropdown(); rebuildModelBuffers(); updateAdjustHubHeader();
  setStatus(`📋 Duplicated into "${newPart}"!`);
}

// Override renderPartsStrip with clean, easy-to-tap Blender Outliner rows!
renderPartsStrip = function(parts) {
  const strip = document.getElementById('partsStrip');
  if (!strip) return;
  updateAdjustHubHeader();
  if (!parts || !parts.length) {
    strip.innerHTML = '<div style="font-size:11px; color:#94a3b8; padding:2px 4px;">Scene Outliner: Upar <b>+ Add ▾</b> se Armor, Weapon ya Cloth jodein.</div>';
    return;
  }
  const allAct = ACTIVE_PART === 'ALL' ? 'active' : '';
  let html = `<div class="outliner-row ${allAct}" onclick="selectPartByName('ALL')"><span class="outliner-name">&#128230; All Parts (${parts.length})</span><span style="font-size:10px; color:#94a3b8;">${MODEL.nodes.length} dots</span></div>`;
  parts.forEach(p => {
    const cnt = MODEL.nodes.filter(n => (n.part || 'Main') === p).length;
    const isAct = ACTIVE_PART === p ? 'active' : '';
    const isHid = HIDDEN_PARTS.has(p);
    const isLk = LOCKED_PARTS.has(p);
    const esc = escapeAttr(p);
    html += `<div class="outliner-row ${isAct}" onclick="selectPartByName('${esc}'); updateAdjustHubHeader();">
      <span class="outliner-name" style="${isHid ? 'opacity:0.45; text-decoration:line-through;' : ''}">${esc} <span style="opacity:0.65;">(${cnt})</span></span>
      <span class="outliner-acts" onclick="event.stopPropagation()">
        <button class="ol-btn ${isHid ? 'on' : ''}" title="Hide/Show" onclick="ACTIVE_PART='${esc}'; toggleHideActivePart();">${isHid ? '🙈' : '👁'}</button>
        <button class="ol-btn ${isLk ? 'on' : ''}" title="Lock/Unlock" onclick="ACTIVE_PART='${esc}'; toggleLockActivePart(); refreshPartDropdown();">${isLk ? '🔒' : '🔓'}</button>
        <button class="ol-btn del" title="Delete Part" onclick="deletePartByName('${esc}'); updateAdjustHubHeader();">🗑</button>
      </span>
    </div>`;
  });
  strip.innerHTML = html;
};

loadPresetsInfo();
initApp();

</script>
</body>
</html>
"""



def handle_get(handler, parsed, qs):
    if parsed.path in ("/mdl", "/mdl/"):
        handler.send_html(MDL_HTML_PAGE)
        return True
    if parsed.path == "/mdl/api/init":
        handler.send_json({
            "official_bones": OFFICIAL_BONES,
            "standing_bones": STANDING_BONES,
            "links": BONE_LINKS,
            "skel_edges": SKEL_EDGES,
            "default_body": DEFAULT_BODY,
            "default_head": DEFAULT_HEAD,
        })

    elif parsed.path == "/mdl/api/presets_info":
        handler.send_json(get_presets_summary())

    elif parsed.path == "/mdl/api/list_files":
        files_out = []
        if os.path.isdir(BASE_DIR):
            for fn in sorted(os.listdir(BASE_DIR)):
                fp = os.path.join(BASE_DIR, fn)
                if os.path.isfile(fp) and fn.lower().endswith((".xml", ".obj")):
                    files_out.append({"name": fn, "path": fp, "size": f"{os.path.getsize(fp)/1024:.1f} KB"})
        handler.send_json({"files": files_out})

    elif parsed.path == "/mdl/api/load_path":
        p = qs.get("path", [""])[0]
        pose = qs.get("pose", ["standing"])[0]
        if not os.path.isfile(p):
            return handler.send_json({"error": f"File not found: {p}"}, 404)
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            txt = f.read()
        base = os.path.splitext(os.path.basename(p))[0]
        model = parse_obj_mesh(txt, prefix="kl", part_name=base) if p.lower().endswith(".obj") else parse_sf2_xml(txt, resolve_lcc=True, pose_name=pose, part_name=base)
        handler.send_json({"name": base, "model": model})
    else:
        return False
    return True


def handle_post(handler, parsed, qs, body):
    if parsed.path == "/mdl/api/parse_xml":
        pose = qs.get("pose", ["standing"])[0]
        part = qs.get("part", ["ImportedXML"])[0]
        handler.send_json({"model": parse_sf2_xml(body.decode("utf-8", errors="replace"), resolve_lcc=True, pose_name=pose, part_name=part)})

    elif parsed.path == "/mdl/api/parse_obj":
        pref = qs.get("prefix", ["kl"])[0]
        part = qs.get("part", ["OBJ_Mesh"])[0]
        handler.send_json({"model": parse_obj_mesh(body.decode("utf-8", errors="replace"), prefix=pref, part_name=part)})

    elif parsed.path == "/mdl/api/apply_preset_edges":
        req = json.loads(body.decode("utf-8"))
        out_model, added = apply_preset_attack_edges(
            req["model"], req.get("category", "Weapon"), req.get("subtype", ""), int(req.get("family_index", 0) or 0)
        )
        handler.send_json({"model": out_model, "status": f"Injected {added} official {req.get('subtype')} attack edge(s) from presets.json!"})

    elif parsed.path == "/mdl/api/safety_check":
        req = json.loads(body.decode("utf-8"))
        res = run_sf2_safety_check(
            req["model"],
            pose_name=req.get("pose", "standing"),
            rig_mode=req.get("rig_mode", "AUTO_ARMOR"),
            cloth_opts=req.get("cloth_opts"),
        )
        handler.send_json(res)

    elif parsed.path == "/mdl/api/export_xml":
        req = json.loads(body.decode("utf-8"))
        xml_str, cloth_cnt, pinned_cnt, edge_cnt, cap_cnt = build_sf2_xml(
            req["model"],
            pose_name=req.get("pose", "standing"),
            rig_mode=req.get("rig_mode", "AUTO_ARMOR"),
            cloth_opts=req.get("cloth_opts"),
            body_parts=req.get("body_parts"),
            body_capsules=req.get("body_capsules"),
            compact=bool(req.get("compact", False)),
            head_opts=req.get("head_opts"),
        )
        msg = f"Built XML ({len(xml_str)} B) | Cloth: {cloth_cnt}, Pinned: {pinned_cnt}, Edges: {edge_cnt}, Caps: {cap_cnt}"
        if req.get("save_direct"):
            name = req.get("name", "custom_model").strip() or "custom_model"
            if not name.lower().endswith(".xml"):
                name += ".xml"
            out_path = os.path.join(BASE_DIR, name)
            os.makedirs(BASE_DIR, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(xml_str)
            return handler.send_json({"status": f"Saved {out_path} | {msg}"})
        handler.send_json({"xml": xml_str, "status": msg})
    else:
        return False
    return True
