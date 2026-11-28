# 2026-11-19 (CR-061 remake): every file is written and read as UTF-8. Before this, Windows wrote cp1252, so a curly quote
# in a caption or pill (“Natural”) became byte 0x93 and broke the project file for CapCut and sync_check.
"""Write a built capcut_lib timeline as a NEW CapCut project folder and register it (root_meta_info backed up first)."""
import copy, json, os, re, shutil, time
try:                                    # one writer at a time on CapCut's list (BETA 0.05 PR-ENGINE-02 step 3, 2026-11-22)
    from capcut_lock import list_lock   # BETA-01 tools (on the path when a builder there imports this file)
except ImportError:
    import contextlib
    def list_lock(owner): return contextlib.nullcontext()


def _root_meta(rp):
    """CapCut's project list. A fresh CapCut install may not have one yet (or have it empty): start a minimal one."""
    try:
        r = json.load(open(rp, encoding="utf-8"))
    except (OSError, ValueError):
        r = {}
    r.setdefault("all_draft_store", [])
    r.setdefault("draft_ids", len(r["all_draft_store"]))
    r.setdefault("root_path", os.path.dirname(rp))
    return r

def write_project(C, name, total_us):
    OUT = os.path.join(C.ROOT, name)
    if os.path.exists(OUT): raise SystemExit(f"refusing to overwrite {OUT}")
    S = C.S; NOW = int(time.time() * S); tl_id = C.d["id"]
    shutil.copytree(os.path.join(C.SKEL, "project"), OUT, ignore=shutil.ignore_patterns("draft_info_base.json", "EMPTY_DIRS", "._*"))
    for e in open(os.path.join(C.SKEL, "project", "EMPTY_DIRS")).read().split(): os.makedirs(os.path.join(OUT, e), exist_ok=True)
    os.makedirs(os.path.join(OUT, "Timelines")); tdir = os.path.join(OUT, "Timelines", tl_id)
    shutil.copytree(os.path.join(C.SKEL, "timeline"), tdir, ignore=shutil.ignore_patterns("._*"))
    C.d.setdefault("config", {})["maintrack_adsorb"] = False   # 2026-11-21: see write_project_multi (packed B-roll)
    for f in (os.path.join(tdir, "draft_info.json"), os.path.join(OUT, "draft_info.json")): json.dump(C.d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"config": {"color_space": -1, "hdr_vivid": False, "mixed_track_mode_on": False, "render_index_track_mode_on": False, "use_float_render": False},
               "create_time": NOW, "id": C.U(), "main_timeline_id": tl_id,
               "timelines": [{"create_time": NOW, "id": tl_id, "is_marked_delete": False, "name": name, "update_time": NOW}], "update_time": NOW, "version": 0},
              open(os.path.join(OUT, "Timelines", "project.json"), "w", encoding="utf-8"))
    json.dump({"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [tl_id], "timelineNames": [name]}], "layoutOrientation": 1}, open(os.path.join(OUT, "timeline_layout.json"), "w", encoding="utf-8"))
    meta = json.load(open(os.path.join(C.SKEL, "project", "draft_meta_info.json"), encoding="utf-8")); did = C.U()
    meta.update({"draft_id": did, "draft_name": name, "draft_fold_path": OUT, "draft_root_path": C.ROOT, "draft_cover": "", "tm_draft_create": NOW,
                 "tm_draft_modified": NOW, "tm_duration": total_us, "draft_timeline_materials_size_": 0, "tm_draft_cloud_entry_id": -1,
                 "tm_draft_cloud_parent_entry_id": -1, "cloud_draft_sync": False, "draft_cloud_last_action_download": False})
    if isinstance(meta.get("draft_materials"), list):
        for g in meta["draft_materials"]:
            if isinstance(g, dict) and "value" in g: g["value"] = []
    json.dump(meta, open(os.path.join(OUT, "draft_meta_info.json"), "w", encoding="utf-8"), ensure_ascii=False)
    open(os.path.join(OUT, "draft_settings"), "w", encoding="utf-8").write(f"[General]\ncloud_last_modify_platform=mac\ndraft_create_time={NOW//S}\ndraft_last_edit_time={NOW//S}\nreal_edit_keys=0\nreal_edit_seconds=0\n")
    rp = os.path.join(C.ROOT, "root_meta_info.json")
    with list_lock(f"write_project {name}"):
      if os.path.exists(rp): shutil.copy(rp, rp + f".bak_before_{re.sub(r'[^A-Za-z0-9]+', '_', name)}_{time.strftime('%Y%m%d_%H%M%S')}")
      r = _root_meta(rp); r["all_draft_store"] = [e for e in r["all_draft_store"] if e.get("draft_name") != name]
      e = copy.deepcopy(next((x for x in r["all_draft_store"] if "CR020" in x.get("draft_name", "")), r["all_draft_store"][0] if r["all_draft_store"] else {}))
      e.update({"draft_fold_path": OUT, "draft_id": did, "draft_json_file": os.path.join(OUT, "draft_info.json"), "draft_name": name, "draft_cover": "",
              "tm_duration": total_us, "tm_draft_create": NOW, "tm_draft_modified": NOW, "draft_timeline_materials_size": 0, "cloud_draft_sync": False,
              "tm_draft_cloud_entry_id": -1, "tm_draft_cloud_parent_entry_id": -1})
      r["all_draft_store"].insert(0, e); json.dump(r, open(rp, "w", encoding="utf-8"), ensure_ascii=False)
    return OUT

def write_project_multi(C, name, timelines):
    """timelines: [(timeline_name, draft_dict, total_us), ...] built with C.init()/vseg/tseg; the first one is the main
    timeline (opened first, mirrored to the project-root draft_info.json). Same safety as write_project."""
    OUT = os.path.join(C.ROOT, name)
    if os.path.exists(OUT): raise SystemExit(f"refusing to overwrite {OUT}")
    S = C.S; NOW = int(time.time() * S)
    shutil.copytree(os.path.join(C.SKEL, "project"), OUT, ignore=shutil.ignore_patterns("draft_info_base.json", "EMPTY_DIRS", "._*"))
    for e in open(os.path.join(C.SKEL, "project", "EMPTY_DIRS")).read().split(): os.makedirs(os.path.join(OUT, e), exist_ok=True)
    os.makedirs(os.path.join(OUT, "Timelines"))
    entries = []
    for tl_name, d, total_us in timelines:
        tdir = os.path.join(OUT, "Timelines", d["id"])
        shutil.copytree(os.path.join(C.SKEL, "timeline"), tdir, ignore=shutil.ignore_patterns("._*"))
        d["name"] = tl_name
        # 2026-11-21 (CR-007 v2): magnet off. With maintrack_adsorb true (the Mac template's value) CapCut packs an extra
        # timeline's B-roll back to back from f0 the first time it switches to it (C-88, C-89, C-90, CR-007 H2/H3).
        # CapCut saves the main timeline with it off anyway. tools\capcut_magnet.py checks and repairs older projects.
        d.setdefault("config", {})["maintrack_adsorb"] = False
        json.dump(d, open(os.path.join(tdir, "draft_info.json"), "w", encoding="utf-8"), ensure_ascii=False)
        entries.append({"create_time": NOW, "id": d["id"], "is_marked_delete": False, "name": tl_name, "update_time": NOW})
    main_name, main_d, main_us = timelines[0]
    json.dump(main_d, open(os.path.join(OUT, "draft_info.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"config": {"color_space": -1, "hdr_vivid": False, "mixed_track_mode_on": False, "render_index_track_mode_on": False, "use_float_render": False},
               "create_time": NOW, "id": C.U(), "main_timeline_id": main_d["id"], "timelines": entries, "update_time": NOW, "version": 0},
              open(os.path.join(OUT, "Timelines", "project.json"), "w", encoding="utf-8"))
    json.dump({"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [e["id"] for e in entries], "timelineNames": [e["name"] for e in entries]}],
               "layoutOrientation": 1}, open(os.path.join(OUT, "timeline_layout.json"), "w", encoding="utf-8"))
    meta = json.load(open(os.path.join(C.SKEL, "project", "draft_meta_info.json"), encoding="utf-8")); did = C.U()
    meta.update({"draft_id": did, "draft_name": name, "draft_fold_path": OUT, "draft_root_path": C.ROOT, "draft_cover": "", "tm_draft_create": NOW,
                 "tm_draft_modified": NOW, "tm_duration": main_us, "draft_timeline_materials_size_": 0, "tm_draft_cloud_entry_id": -1,
                 "tm_draft_cloud_parent_entry_id": -1, "cloud_draft_sync": False, "draft_cloud_last_action_download": False})
    if isinstance(meta.get("draft_materials"), list):
        for g in meta["draft_materials"]:
            if isinstance(g, dict) and "value" in g: g["value"] = []
    json.dump(meta, open(os.path.join(OUT, "draft_meta_info.json"), "w", encoding="utf-8"), ensure_ascii=False)
    open(os.path.join(OUT, "draft_settings"), "w", encoding="utf-8").write(f"[General]\ncloud_last_modify_platform=mac\ndraft_create_time={NOW//S}\ndraft_last_edit_time={NOW//S}\nreal_edit_keys=0\nreal_edit_seconds=0\n")
    rp = os.path.join(C.ROOT, "root_meta_info.json")
    with list_lock(f"write_project {name}"):
      if os.path.exists(rp): shutil.copy(rp, rp + f".bak_before_{re.sub(r'[^A-Za-z0-9]+', '_', name)}_{time.strftime('%Y%m%d_%H%M%S')}")
      r = _root_meta(rp); r["all_draft_store"] = [e for e in r["all_draft_store"] if e.get("draft_name") != name]
      e = copy.deepcopy(next((x for x in r["all_draft_store"] if "CR020" in x.get("draft_name", "")), r["all_draft_store"][0] if r["all_draft_store"] else {}))
      e.update({"draft_fold_path": OUT, "draft_id": did, "draft_json_file": os.path.join(OUT, "draft_info.json"), "draft_name": name, "draft_cover": "",
              "tm_duration": main_us, "tm_draft_create": NOW, "tm_draft_modified": NOW, "draft_timeline_materials_size": 0, "cloud_draft_sync": False,
              "tm_draft_cloud_entry_id": -1, "tm_draft_cloud_parent_entry_id": -1})
      r["all_draft_store"].insert(0, e); json.dump(r, open(rp, "w", encoding="utf-8"), ensure_ascii=False)
    return OUT
