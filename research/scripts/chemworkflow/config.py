import copy
import hashlib
import json
import math
from importlib.metadata import version
from . import __version__

STAGES = [
    "validation",
    "standardization",
    "duplicates",
    "descriptors",
    "Lipinski",
    "Veber",
    "alerts",
    "Ghose",
    "Egan",
    "Muegge",
    "ranking",
    "scaffolds",
    "selection",
    "export",
]
FIELDS = "MW LogP TPSA HBA HBD RotB MR heavy_atoms total_atoms rings carbons heteroatoms Fsp3 formal_charge".split()
LIMITS = {
    "Lipinski": {
        "MW": [None, 500],
        "LogP": [None, 5],
        "HBA": [None, 10],
        "HBD": [None, 5],
    },
    "Veber": {"TPSA": [None, 140], "RotB": [None, 10]},
    "Ghose": {
        "MW": [160, 480],
        "LogP": [-0.4, 5.6],
        "MR": [40, 130],
        "total_atoms": [20, 70],
    },
    "Egan": {"LogP": [None, 5.88], "TPSA": [None, 131.6]},
    "Muegge": {
        "MW": [200, 600],
        "LogP": [-2, 5],
        "TPSA": [None, 150],
        "rings": [None, 7],
        "carbons": [5, None],
        "heteroatoms": [2, None],
        "RotB": [None, 15],
        "HBA": [None, 10],
        "HBD": [None, 5],
    },
}


def recommended():
    return dict(
        schema=2,
        methods={
            "Muegge": "nine-criterion RDKit property adaptation",
            "Egan": "rectangular RDKit property adaptation",
            "acyclic": "retain without cap",
            "tautomers": "no canonicalization",
            "missing": "calculation failure excludes; no score for unevaluated rule",
            "rank": "one point per passing rank-mode rule",
            "fragments": "ChEMBL fragment parent plus explicit alkali counterions and charge-balanced inorganic fallback v1 and explicit salt balance guard v1",
            "isotopes": "retain isotope labels",
            "scaffold_isotopes": "ignore on scaffold copy",
            "stereo_check": "parent graph correspondence with chirality; warn on unresolved correspondence",
        },
        versions={
            "engine": __version__,
            **{k: version(k) for k in ("rdkit", "chembl-structure-pipeline")},
        },
        order=STAGES.copy(),
        standardize=True,
        remove_fragments=True,
        identity="isomeric",
        stereo="preserve supplied; flag unspecified",
        ties="score descending, canonical identity, source ID, sorted source JSON, row",
        seed=None,
        descriptor_limits={},
        rules={
            k: dict(
                mode="exclude" if k in ("Lipinski", "Veber") else "rank",
                violations=0,
                limits=copy.deepcopy(v),
            )
            for k, v in LIMITS.items()
        },
        alerts={"PAINS": "annotate", "BRENK": "annotate"},
        scaffold="typed",
        cap=3,
    )


def canonical(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def bounds(values, allowed):
    if not isinstance(values, dict) or set(values) - set(allowed):
        raise ValueError("Unrecognized descriptor")
    for k, pair in values.items():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"Expected [minimum, maximum] for {k}")
        for i, x in enumerate(pair):
            if x is None:
                continue
            if type(x) not in (float, int) or not math.isfinite(x):
                raise ValueError(f"Invalid limit for {k}")
            if int(x) == x:
                pair[i] = int(x)
        if None not in pair and pair[0] > pair[1]:
            raise ValueError(f"Reversed limits for {k}")


def validate(data):
    c = copy.deepcopy(data.get("configuration", data))
    base = recommended()
    if set(c) != set(base) or any(
        c[k] != base[k]
        for k in ("schema", "methods", "versions", "order", "ties", "stereo", "seed")
    ):
        raise ValueError(
            "Incompatible schema, software version or processing policy. For v0.1.0 settings, start from Recommended and reapply custom thresholds. Schema 2 changes scaffold isotope grouping and stereo verification."
        )
    if any(type(c[k]) is not bool for k in ("standardize", "remove_fragments")) or (
        not c["standardize"] and c["remove_fragments"]
    ):
        raise ValueError("Parent generation requires standardization")
    if c["identity"] not in ("isomeric", "connectivity", "disabled") or c[
        "scaffold"
    ] not in ("typed", "generic", "disabled"):
        raise ValueError("Unsupported identity or scaffold mode")
    if (
        type(c["cap"]) is not int
        or c["cap"] < 0
        or (c["scaffold"] == "disabled" and c["cap"])
    ):
        raise ValueError("Cap must be nonnegative and requires scaffold generation")
    bounds(c["descriptor_limits"], FIELDS)
    c["descriptor_limits"] = {
        k: v for k, v in c["descriptor_limits"].items() if v != [None, None]
    }
    if set(c["rules"]) != set(LIMITS) or set(c["alerts"]) != {"PAINS", "BRENK"}:
        raise ValueError("Invalid rule or catalog set")
    for k, r in c["rules"].items():
        if (
            set(r) != {"mode", "limits", "violations"}
            or r["mode"] not in ("disabled", "rank", "annotate", "exclude")
            or type(r["violations"]) is not int
            or not 0 <= r["violations"] <= len(LIMITS[k])
            or set(r["limits"]) != set(LIMITS[k])
        ):
            raise ValueError(f"Invalid {k} settings")
        bounds(r["limits"], LIMITS[k])
        if r["mode"] == "disabled":
            r.update(limits=copy.deepcopy(LIMITS[k]), violations=0)
    if any(x not in ("disabled", "exclude", "annotate") for x in c["alerts"].values()):
        raise ValueError("Invalid alert behavior")
    return c


def import_config(data):
    """Stage known legacy settings for explicit application under current chemistry."""
    old = copy.deepcopy(data.get("configuration", data))
    if old.get("schema") != 1:
        return validate(old), ""
    current = recommended()
    legacy_methods = {
        k: v
        for k, v in current["methods"].items()
        if k not in ("scaffold_isotopes", "stereo_check")
    }
    if (
        old.get("versions") != {**current["versions"], "engine": "0.1.0"}
        or old.get("methods") != legacy_methods
    ):
        raise ValueError("Unknown legacy chemical implementation or dependency version")
    old.update(
        schema=current["schema"],
        methods=current["methods"],
        versions=current["versions"],
    )
    return (
        validate(old),
        "Migrated v0.1.0 draft: scaffold grouping ignores isotopes and stereo verification has changed. Review and apply to use the new Workflow ID.",
    )


def workflow_id(config):
    return hashlib.sha256(canonical(validate(config)).encode()).hexdigest()
