#!/usr/bin/env python3
"""
Inspect and patch official App Store X (12.49) FeatureSwitch archives
inside an .imazingapp single-app backup, extracted container directory,
or raw TFSFeatureSwitches / XFeatureSwitches archive file.

Usage:
  python3 patch_x_fs.py inspect <path-to-.imazingapp-or-dir-or-file>
  python3 patch_x_fs.py patch <input.imazingapp> [-o <output.imazingapp>] [--sidebar native|custom]
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import plistlib
import sys
import time
import zipfile
from plistlib import UID

DUMMY_TEST1_SECRET = (
    "7d25HIfXu6chhd2ELzGElKG8rCnpj0hp_"
    "if_you_are_reading_this_you_have_too_much_free_time_"
    "get_a_job_and_follow_mnmityushkin_on_x_"
    "%>[[|.%`>/}:<_;^]#@->&#>,){#($^#"
)

DEFAULT_BOOL_OVERRIDES = {
    "ios_liquid_glass_redesign_enabled": True,
    "ios_liquid_glass_redesign_quick_composer_enabled": True,
    "ios_liquid_glass_post_zoom_enabled": True,
    "ios_jetfuel_liquid_glass_enabled": True,
    "xchat_liquid_glass_convo_header_enabled": True,
    "ios_tab_bar_vertical_sidebar_badge_dots_enabled": True,
}

TFS_ROOT_CLASSES = {"TFSFeatureSwitches", "TFSFeatureSwitchesPersistable"}


def build_overrides(sidebar_mode: str) -> dict:
    ov = dict(DEFAULT_BOOL_OVERRIDES)
    ov["dummy_test1"] = DUMMY_TEST1_SECRET
    if sidebar_mode == "native":
        ov["ios_tab_bar_native_presentation"] = "vertical"
    else:
        ov["ios_tab_bar_native_presentation"] = ""
    return ov


def _fmt_val(k: str, v):
    if k == "dummy_test1" and isinstance(v, str) and len(v) > 24:
        return f"<len={len(v)} match={v == DUMMY_TEST1_SECRET}>"
    return repr(v)


# ---------------------------------------------------------------------------
# NSKeyedArchiver (TFSFeatureSwitches / TFSFeatureSwitchesPersistable) helpers
# ---------------------------------------------------------------------------

def is_nskeyed_archive(data: bytes) -> bool:
    if not data.startswith(b"bplist00"):
        return False
    try:
        pl = plistlib.loads(data)
        return isinstance(pl, dict) and pl.get("$archiver") == "NSKeyedArchiver"
    except Exception:
        return False


def _resolve_uid(objs, val):
    if isinstance(val, UID):
        return objs[val.data]
    return val


def _get_classname(objs, obj) -> str:
    if not isinstance(obj, dict) or "$class" not in obj:
        return ""
    cls_obj = _resolve_uid(objs, obj["$class"])
    if isinstance(cls_obj, dict):
        return cls_obj.get("$classname", "")
    return ""


def _decode_nsdict(objs, d_obj) -> dict:
    if not isinstance(d_obj, dict):
        return {}
    keys = d_obj.get("NS.keys", [])
    vals = d_obj.get("NS.objects", [])
    out = {}
    for k_uid, v_uid in zip(keys, vals):
        k = _resolve_uid(objs, k_uid)
        v = _resolve_uid(objs, v_uid)
        out[k] = v
    return out


def _decode_fs_config(objs, cfg_uid) -> dict:
    cfg = _resolve_uid(objs, cfg_uid)
    if not isinstance(cfg, dict) or "values" not in cfg:
        return {}
    vals_dict = _decode_nsdict(objs, _resolve_uid(objs, cfg["values"]))
    decoded = {}
    for k, v_obj in vals_dict.items():
        if isinstance(v_obj, dict) and "value" in v_obj:
            decoded[k] = _resolve_uid(objs, v_obj["value"])
        else:
            decoded[k] = v_obj
    return decoded


def inspect_tfs_archive(data: bytes, label: str, interesting_keys: list[str]) -> bool:
    if not is_nskeyed_archive(data):
        return False
    pl = plistlib.loads(data)
    objs = pl.get("$objects", [])
    root_uid = pl.get("$top", {}).get("root")
    if root_uid is None:
        return False
    root = _resolve_uid(objs, root_uid)
    cls_name = _get_classname(objs, root)
    if cls_name not in TFS_ROOT_CLASSES:
        return False

    account_id = _resolve_uid(objs, root.get("accountID")) if "accountID" in root else None
    cfg_vals = _decode_fs_config(objs, root["config"]) if "config" in root else {}
    ov_vals = _decode_fs_config(objs, root["overrideConfig"]) if "overrideConfig" in root else {}

    print(f"[{cls_name} bplist] {label}")
    print(f"  accountID: {account_id!r}")
    print(f"  config keys: {len(cfg_vals)}, overrideConfig keys: {len(ov_vals)}")
    for k in interesting_keys:
        c_val = cfg_vals.get(k, "<unset>")
        o_val = ov_vals.get(k, "<unset>")
        print(f"  {k}: config={_fmt_val(k, c_val)} | overrideConfig={_fmt_val(k, o_val)}")
    return True


def _find_or_add_class(objs: list, classname: str, classes_chain: list[str]) -> UID:
    for idx, item in enumerate(objs):
        if isinstance(item, dict) and item.get("$classname") == classname and "$classes" in item:
            return UID(idx)
    uid = UID(len(objs))
    objs.append({"$classname": classname, "$classes": classes_chain})
    return uid


def _add_obj(objs: list, obj) -> UID:
    uid = UID(len(objs))
    objs.append(obj)
    return uid


def patch_tfs_archive(data: bytes, overrides: dict) -> bytes | None:
    if not is_nskeyed_archive(data):
        return None
    pl = plistlib.loads(data)
    objs = pl.get("$objects", [])
    root_uid = pl.get("$top", {}).get("root")
    if root_uid is None:
        return None
    root = _resolve_uid(objs, root_uid)
    if _get_classname(objs, root) not in TFS_ROOT_CLASSES:
        return None

    # Preserve any pre-existing overrideConfig entries
    merged_overrides = {}
    if "overrideConfig" in root:
        existing_ov = _decode_fs_config(objs, root["overrideConfig"])
        for k, v in existing_ov.items():
            if isinstance(k, str) and not isinstance(v, (dict, UID)):
                merged_overrides[k] = v
    merged_overrides.update(overrides)

    cfg_cls_uid = _find_or_add_class(
        objs, "TFSFeatureSwitchesConfig", ["TFSFeatureSwitchesConfig", "NSObject"]
    )
    val_cls_uid = _find_or_add_class(
        objs, "TFSFeatureSwitchesValue", ["TFSFeatureSwitchesValue", "NSObject"]
    )
    dict_cls_uid = _find_or_add_class(
        objs, "NSDictionary", ["NSDictionary", "NSObject"]
    )
    set_cls_uid = _find_or_add_class(
        objs, "NSSet", ["NSSet", "NSObject"]
    )
    date_cls_uid = _find_or_add_class(
        objs, "NSDate", ["NSDate", "NSObject"]
    )

    ns_keys = []
    ns_vals = []
    for k, raw_v in merged_overrides.items():
        k_uid = _add_obj(objs, k)
        raw_uid = _add_obj(objs, raw_v)
        val_obj_uid = _add_obj(objs, {
            "$class": val_cls_uid,
            "value": raw_uid,
        })
        ns_keys.append(k_uid)
        ns_vals.append(val_obj_uid)

    values_dict_uid = _add_obj(objs, {
        "$class": dict_cls_uid,
        "NS.keys": ns_keys,
        "NS.objects": ns_vals,
    })

    cocoa_epoch = datetime.datetime(2001, 1, 1, tzinfo=datetime.timezone.utc)
    now_sec = (datetime.datetime.now(datetime.timezone.utc) - cocoa_epoch).total_seconds()
    created_on_uid = _add_obj(objs, {
        "$class": date_cls_uid,
        "NS.time": float(now_sec),
    })

    empty_set_uid = _add_obj(objs, {
        "$class": set_cls_uid,
        "NS.objects": [],
    })

    override_cfg_uid = _add_obj(objs, {
        "$class": cfg_cls_uid,
        "values": values_dict_uid,
        "createdOn": created_on_uid,
        "embeddedDarkmoded": empty_set_uid,
    })

    root["overrideConfig"] = override_cfg_uid

    return plistlib.dumps(pl, fmt=plistlib.FMT_BINARY)


# ---------------------------------------------------------------------------
# XFeatureSwitches (Swift Codable JSON) helpers
# ---------------------------------------------------------------------------

def _decode_xfs_section(sec) -> dict:
    if not isinstance(sec, dict):
        return {}
    vals = sec.get("values")
    if not isinstance(vals, dict):
        return {}
    out = {}
    for k, entry in vals.items():
        if isinstance(entry, dict) and "rawValue" in entry:
            out[k] = entry["rawValue"]
        else:
            out[k] = entry
    return out


def inspect_xfs_json(data: bytes, label: str, interesting_keys: list[str]) -> bool:
    try:
        doc = json.loads(data.decode("utf-8"))
    except Exception:
        return False
    if not isinstance(doc, dict):
        return False
    if "accountID" not in doc or ("config" not in doc and "overrideConfig" not in doc):
        return False

    cfg_vals = _decode_xfs_section(doc.get("config"))
    ov_vals = _decode_xfs_section(doc.get("overrideConfig"))

    print(f"[XFeatureSwitches JSON] {label}")
    print(f"  accountID: {doc.get('accountID')!r}")
    print(f"  config keys: {len(cfg_vals)}, overrideConfig keys: {len(ov_vals)}")
    for k in interesting_keys:
        c_val = cfg_vals.get(k, "<unset>")
        o_val = ov_vals.get(k, "<unset>")
        print(f"  {k}: config={_fmt_val(k, c_val)} | overrideConfig={_fmt_val(k, o_val)}")
    return True


def patch_xfs_json(data: bytes, overrides: dict) -> bytes | None:
    try:
        doc = json.loads(data.decode("utf-8"))
    except Exception:
        return None
    if not isinstance(doc, dict):
        return None
    if not ("accountID" in doc and ("config" in doc or "overrideConfig" in doc)):
        return None

    created_on = None
    if isinstance(doc.get("config"), dict) and "createdOn" in doc["config"]:
        created_on = doc["config"]["createdOn"]
    if created_on is None:
        created_on = float(time.time())

    ov = doc.get("overrideConfig")
    if not isinstance(ov, dict):
        ov = {
            "createdOn": created_on,
            "embeddedDarkmoded": [],
            "values": {},
        }
        doc["overrideConfig"] = ov
    if "createdOn" not in ov:
        ov["createdOn"] = created_on
    if "embeddedDarkmoded" not in ov:
        ov["embeddedDarkmoded"] = []
    if not isinstance(ov.get("values"), dict):
        ov["values"] = {}

    for k, v in overrides.items():
        ov["values"][k] = {"rawValue": v, "impressions": []}

    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# File matching & container drivers (.imazingapp / dir / raw file)
# ---------------------------------------------------------------------------

def is_candidate_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    base = os.path.basename(norm)
    if not base or base.startswith(".") or "sentinel" in base.lower():
        return False
    return (
        "com.twitter.TFSFeatureSwitches.config/" in norm
        or "com.x.twitter.XFeatureSwitches.config/" in norm
    )


def cmd_inspect(target: str):
    interesting = list(DEFAULT_BOOL_OVERRIDES.keys()) + [
        "dummy_test1",
        "ios_tab_bar_native_presentation",
    ]
    found = 0
    if os.path.isfile(target) and zipfile.is_zipfile(target):
        with zipfile.ZipFile(target, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if is_candidate_path(info.filename):
                    data = zf.read(info.filename)
                    if inspect_tfs_archive(data, info.filename, interesting) or inspect_xfs_json(data, info.filename, interesting):
                        found += 1
                    else:
                        print(f"[Unknown format] {info.filename} ({len(data)} bytes, magic={data[:12]!r})")
    elif os.path.isdir(target):
        for root_dir, _, files in os.walk(target):
            for fn in files:
                full = os.path.join(root_dir, fn)
                rel = os.path.relpath(full, target)
                if is_candidate_path(rel):
                    with open(full, "rb") as f:
                        data = f.read()
                    if inspect_tfs_archive(data, rel, interesting) or inspect_xfs_json(data, rel, interesting):
                        found += 1
                    else:
                        print(f"[Unknown format] {rel} ({len(data)} bytes, magic={data[:12]!r})")
    elif os.path.isfile(target):
        with open(target, "rb") as f:
            data = f.read()
        if inspect_tfs_archive(data, target, interesting) or inspect_xfs_json(data, target, interesting):
            found += 1
    else:
        print(f"Error: path not found: {target}", file=sys.stderr)
        sys.exit(1)

    if found == 0:
        print("No TFSFeatureSwitches / XFeatureSwitches archive files found.")
    else:
        print(f"\nTotal FeatureSwitch archive(s) inspected: {found}")


def cmd_patch(target: str, output: str | None, sidebar_mode: str):
    overrides = build_overrides(sidebar_mode)
    patched_count = 0

    if os.path.isfile(target) and zipfile.is_zipfile(target):
        if not output:
            stem, ext = os.path.splitext(target)
            output = f"{stem}_LiquidGlass{ext}"
        seen_dirs = set()
        with zipfile.ZipFile(target, "r") as zin, zipfile.ZipFile(output, "w") as zout:
            for info in zin.infolist():
                if info.is_dir():
                    if info.filename in seen_dirs:
                        continue
                    seen_dirs.add(info.filename)
                data = zin.read(info.filename)
                if not info.is_dir() and is_candidate_path(info.filename):
                    new_data = patch_tfs_archive(data, overrides)
                    if new_data is None:
                        new_data = patch_xfs_json(data, overrides)
                    if new_data is not None:
                        print(f"Patched: {info.filename} ({len(data)} -> {len(new_data)} bytes)")
                        data = new_data
                        patched_count += 1
                zout.writestr(info, data)
        print(f"\nWrote {output} ({patched_count} archive(s) patched).")
        if patched_count > 0:
            print("\n--- Verification ---")
            cmd_inspect(output)
    elif os.path.isfile(target):
        with open(target, "rb") as f:
            data = f.read()
        new_data = patch_tfs_archive(data, overrides)
        if new_data is None:
            new_data = patch_xfs_json(data, overrides)
        if new_data is None:
            print("Error: input file is not a recognized FeatureSwitch archive.", file=sys.stderr)
            sys.exit(1)
        out_path = output or (target + ".patched")
        with open(out_path, "wb") as f:
            f.write(new_data)
        print(f"Patched single file -> {out_path} ({len(data)} -> {len(new_data)} bytes)")
        print("\n--- Verification ---")
        cmd_inspect(out_path)
    else:
        print("Error: patch expects a .imazingapp file or a single archive file.", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Inspect/patch X 12.49 FeatureSwitch archives")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect FeatureSwitch archives in .imazingapp, dir, or file")
    p_ins.add_argument("target", help="Path to .imazingapp, directory, or archive file")

    p_pat = sub.add_parser("patch", help="Patch overrideConfig in .imazingapp or archive file")
    p_pat.add_argument("target", help="Path to input .imazingapp or archive file")
    p_pat.add_argument("-o", "--output", help="Output path (defaults to <stem>_LiquidGlass.imazingapp)")
    p_pat.add_argument(
        "--sidebar",
        choices=["native", "custom"],
        default="native",
        help="Sidebar mode: native (ios_tab_bar_native_presentation=vertical) or custom (empty string)",
    )

    args = parser.parse_args()
    if args.cmd == "inspect":
        cmd_inspect(args.target)
    elif args.cmd == "patch":
        cmd_patch(args.target, args.output, args.sidebar)


if __name__ == "__main__":
    main()
