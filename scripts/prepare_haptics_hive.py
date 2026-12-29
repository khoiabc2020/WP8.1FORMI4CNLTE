"""Prepare a copy of a live WP8.1 SYSTEM hive with only Mi 4 button settings changed."""

import argparse
import hashlib
from pathlib import Path
import shutil
import struct

import hivex
from hv import Hive

BUTTONS = r"Touch\Buttons"
DRIVER = r"ControlSet001\Services\hwnhaptics"


def child(hive, parent, name):
    return next((node for node in hive.node_children(parent)
                 if hive.node_name(node).casefold() == name.casefold()), None)


def node_at(hive, path):
    node = hive.root()
    for component in path.split("\\"):
        node = child(hive, node, component)
        if node is None:
            raise ValueError(f"Hive is missing {path}")
    return node


def values(hive, node):
    return {hive.value_key(value): hive.value_value(value) for value in hive.node_values(node)}


def copy_branch(source, source_node, target, target_parent, name):
    new = target.node_add_child(target_parent, name)
    target.node_set_values(new, [
        {"key": key, "t": kind, "value": raw}
        for key, (kind, raw) in values(source, source_node).items()
    ])
    for node in source.node_children(source_node):
        copy_branch(source, node, target, new, source.node_name(node))


def snapshot(path):
    return {key.casefold(): value for key, _, value in Hive(path).walk()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current_system_copy", type=Path)
    parser.add_argument("built_haptics_system", type=Path)
    parser.add_argument("output_copy", type=Path)
    args = parser.parse_args()

    original = args.current_system_copy.read_bytes()
    if original[:4] != b"regf" or original[4:8] != original[8:12]:
        raise ValueError("The original SYSTEM hive is not clean. Do not use a live or incomplete copy.")
    source = hivex.Hivex(str(args.built_haptics_system))
    current = hivex.Hivex(str(args.current_system_copy))
    driver = {k.casefold(): v for k, v in values(current, node_at(current, DRIVER)).items()}
    if "qchwnhaptics.sys" not in driver["imagepath"][1].decode("utf-16le").casefold():
        raise ValueError("The current SYSTEM hive does not use the Mi 4 haptics driver.")
    source_node = node_at(source, BUTTONS)
    settings = {k.casefold(): v for k, v in values(source, source_node).items()}
    if (settings["area"] != (1, "0,1920 1080,2030\0".encode("utf-16le"))
            or any(settings[key] != (4, struct.pack("<I", expected))
                   for key, expected in {"count": 3, "duration": 25, "intensity": 50, "vibrate": 1}.items())):
        raise ValueError("The source hive does not contain the checked Mi 4 haptics settings.")

    prefix = "\\" + BUTTONS.casefold()
    is_buttons = lambda key: key == prefix or key.startswith(prefix + "\\")
    before = snapshot(args.current_system_copy)
    expected = snapshot(args.built_haptics_system)
    with args.output_copy.open("xb") as stream:
        stream.write(original)
    output = hivex.Hivex(str(args.output_copy), write=True)
    parent = node_at(output, "Touch")
    output.node_delete_child(node_at(output, BUTTONS))
    copy_branch(source, source_node, output, parent, "Buttons")
    output.commit(None)

    after = snapshot(args.output_copy)
    if {k: v for k, v in before.items() if not is_buttons(k)} != {
            k: v for k, v in after.items() if not is_buttons(k)}:
        raise ValueError("Unexpected changes outside touch buttons. Do not use the output.")
    if {k: v for k, v in expected.items() if is_buttons(k)} != {
            k: v for k, v in after.items() if is_buttons(k)}:
        raise ValueError("The output does not match the build. Do not use it.")
    print("Only SYSTEM\\Touch\\Buttons differs from the current hive.")
    print("Patched copy SHA-256:", hashlib.sha256(args.output_copy.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
