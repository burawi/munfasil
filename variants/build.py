"""Build eight independently drawn Munfasil typefaces."""

import argparse
import json
from pathlib import Path

from fontTools.misc.roundTools import otRound

from build_font import Design, build, load_source

ROOT = Path(__file__).resolve().parent


def designs():
    return json.loads((ROOT / "designs.json").read_text(encoding="utf-8"))


def font_design(profile):
    suffix = profile["name"]
    return Design(
        family=f"Munfasil {suffix}",
        arabic_family=f"الخط المنفصل {profile['arabic_name']}",
        postscript=f"Munfasil{suffix}-Regular",
        filename=f"Munfasil-{suffix}-Regular",
        stroke=profile["stroke"], side_bearing=profile["side_bearing"], space=profile["space"],
        dot_gap=profile["dot_gap"], dot_pitch=profile["dot_pitch"], dot_rise=profile["dot_rise"],
        width_class=profile.get("width_class", 5), cap_height=profile["cap_height"],
        body_height=profile["body_height"], dot_path=profile.get("dot_path"), cell=profile.get("cell"),
        mark_gap=profile.get("mark_gap", 32),
    )


def body_spec(source, defaults):
    spec = {**defaults, **({"stroke": source} if isinstance(source, str) else source)}
    if "parts" in spec:
        spec["parts"] = [body_spec(part, defaults) for part in spec["parts"]]
    return spec


def sources(profile):
    arabic = load_source("arabic.json")
    symbols = load_source("symbols.json")
    defaults = {"width": profile["stroke"], "cap": profile.get("cap", "BUTT"),
                "join": profile.get("join", "ROUND")}
    bodies = profile["bodies"]
    required = arabic["bodies"].keys() - {"dotted-circle"}
    if required != (bodies.keys() - {"numerals"}):
        raise ValueError(f"{profile['name']} must provide every letter body")
    for body in required:
        arabic["bodies"][body] = body_spec(bodies[body], defaults)

    for spec in arabic["letters"].values():
        base = arabic["letters"][spec["base"]] if "base" in spec else spec
        bearing = profile.get("bearings", {}).get(base["body"])
        if bearing:
            spec["bearing"] = bearing

    # The dot on ظ is above the bowl, independently of the height of its stem.
    arabic["letters"]["ظ"]["dot_edge"] = profile["body_height"] + 12
    for char, spec in arabic["marks"].items():
        if char in "ٕٔ":
            # Keep the same mirrored form on the line and in both combining positions.
            arabic["marks"][char] = {"parts": [arabic["bodies"]["hamza"]], "scale": 0.48,
                                    "below": spec.get("below", False)}
        else:
            spec["cap"] = defaults["cap"]
            spec["width"] = otRound(spec["width"] * profile.get("mark_weight", profile["numeral_width"]) / 68)
    arabic["marks"].update(profile.get("marks", {}))

    # Keep the common numeral and punctuation skeletons, using each face's stroke treatment.
    for spec in symbols.values():
        if "stroke" in spec:
            spec["width"] = otRound(spec.get("width", 68) * profile["numeral_width"] / 68)
            spec["join"] = defaults["join"]
            spec["cap"] = defaults["cap"]
            if profile["name"] == "Impact":
                spec["scale_x"] = 0.70
    symbols.update(bodies.get("numerals", {}))
    symbols.update(profile.get("symbols", {}))
    return arabic, symbols


def build_variants(destination):
    for profile in designs():
        arabic, symbols = sources(profile)
        build(destination, font_design(profile), arabic=arabic, symbols=symbols)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "fonts")
    build_variants(parser.parse_args().output)
