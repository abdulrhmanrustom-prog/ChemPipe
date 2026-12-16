from rdkit import Chem
from chembl_structure_pipeline import standardizer as S
from collections import Counter


class Unsupported(ValueError):
    pass


def parse(value, molblock=False):
    if not value.strip():
        raise ValueError("Missing structure")
    if molblock:
        m = Chem.MolFromMolBlock(value, sanitize=False, removeHs=False)
    else:
        p = Chem.SmilesParserParams()
        p.parseName = False
        p.sanitize = False
        p.removeHs = False
        m = Chem.MolFromSmiles(value.strip(), p)
    if m is None or not m.GetNumAtoms():
        raise ValueError("Invalid molecular syntax")
    Chem.SanitizeMol(m)
    if (
        m.GetStereoGroups()
        or Chem.GetMolSubstanceGroups(m)
        or any(
            a.HasQuery() or a.GetAtomMapNum() or a.GetNumRadicalElectrons()
            for a in m.GetAtoms()
        )
    ):
        raise Unsupported(
            "Enhanced stereo, substance groups, queries, mapped atoms or radicals"
        )
    if any(
        str(a.GetChiralTag())
        not in ("CHI_UNSPECIFIED", "CHI_TETRAHEDRAL_CCW", "CHI_TETRAHEDRAL_CW")
        for a in m.GetAtoms()
    ) or any(
        str(b.GetStereo()) in ("STEREOANY", "STEREOATROPCW", "STEREOATROPCCW")
        for b in m.GetBonds()
    ):
        raise Unsupported("Uncertain or unsupported bond or atom stereochemistry")
    m = Chem.RemoveHs(m)
    Chem.AssignStereochemistry(m, cleanIt=True, force=True)
    return m


def signature(m):
    return (
        Counter(
            (a.GetAtomicNum(), a.GetIsotope()) for a in m.GetAtoms() if a.GetIsotope()
        ),
        Counter(
            str(x.type)
            for x in Chem.FindPotentialStereo(m)
            if str(x.specified) == "Specified"
        ),
    )


_INORGANIC_IONS = {"[Cl-]", "[Br-]", "[I-]", "[F-]", "[Na+]", "[K+]", "[Li+]",
            "[Ca+2]", "[Mg+2]", "[NH4+]", "O=S(=O)([O-])[O-]"}


def _guard_explicit_salt(source):
    """Apply only to one explicitly charged organic fragment with known inorganic ions."""
    parts = Chem.GetMolFrags(source, asMols=True)
    if len(parts) < 2:
        return
    org = [f for f in parts if any(a.GetAtomicNum() == 6 for a in f.GetAtoms())]
    if len(org) != 1 or not Chem.GetFormalCharge(org[0]):
        return
    others = [f for f in parts if f is not org[0]]
    if all(Chem.MolToSmiles(f) in _INORGANIC_IONS for f in others):
        q = Chem.GetFormalCharge(org[0])
        if Chem.GetFormalCharge(source) != 0 or any(q * Chem.GetFormalCharge(f) >= 0 for f in others):
            raise Unsupported("Explicit salt charge or stoichiometry mismatch")


def _balanced_parent(m):
    """Fail closed unless the complete assembly is one organic ion plus known counterions."""
    fragments = Chem.GetMolFrags(m, asMols=True)
    organic = [f for f in fragments if any(a.GetAtomicNum() == 6 for a in f.GetAtoms())]
    if len(organic) != 1 or len(fragments) < 2:
        return None
    parent = organic[0]
    charge = Chem.GetFormalCharge(parent)
    if not charge or any(a.GetAtomicNum() not in {1, 5, 6, 7, 8, 9, 14, 15, 16, 17, 35, 53}
                         for a in parent.GetAtoms()):
        return None
    # Explicit charged forms of recognized inorganic ions. No partial neutralization.
    total = charge
    for f in fragments:
        if f is parent:
            continue
        q = Chem.GetFormalCharge(f)
        if q * charge >= 0 or Chem.MolToSmiles(f) not in _INORGANIC_IONS:
            return None
        total += q
    return parent if total == 0 else None


def prepare(m, c):
    source = Chem.Mol(m)
    initial = signature(m)
    if c["standardize"]:
        if S.exclude_flag(m):
            raise Unsupported("ChEMBL exclusion policy (e.g. transition metal)")
        if c["remove_fragments"]:
            _guard_explicit_salt(source)
        # Apply ChEMBL normalization without tartrate stereo flattening.
        for step in (
            S.update_mol_valences,
            S.kekulize_mol,
            S.remove_hs_from_mol,
            S.normalize_mol,
            S.uncharge_mol,
        ):
            m = step(m)
        Chem.SanitizeMol(m)
        if c["remove_fragments"]:
            frags = Chem.GetMolFrags(m, asMols=True)
            if len(frags) > 1:
                # Acetate itself occurs in the salt dictionary. Remove only
                # explicit alkali counterions when one organic fragment remains.
                organic = [
                    f for f in frags if any(a.GetAtomicNum() == 6 for a in f.GetAtoms())
                ]
                if len(organic) == 1 and all(
                    any(a.GetAtomicNum() == 6 for a in f.GetAtoms())
                    or (
                        f.GetNumAtoms() == 1
                        and Chem.MolToSmiles(f) in ("[Na+]", "[K+]", "[Li+]")
                    )
                    for f in frags
                ):
                    m = organic[0]
            m, excluded = S.get_fragment_parent_mol(m, neutralize=True)
            if excluded:
                raise Unsupported("Parent excluded by ChEMBL")
            if len(Chem.GetMolFrags(m)) > 1:
                # Check source as well as residual to prevent rescue after partial stripping.
                candidate = _balanced_parent(m)
                if candidate is not None and _balanced_parent(source) is not None:
                    m = candidate
    Chem.SanitizeMol(m)
    Chem.AssignStereochemistry(m, cleanIt=True, force=True)
    if len(Chem.GetMolFrags(m)) != 1:
        raise Unsupported("Unresolved multicomponent structure")
    atoms = {a.GetAtomicNum() for a in m.GetAtoms()}
    if 6 not in atoms or atoms - {1, 5, 6, 7, 8, 9, 14, 15, 16, 17, 35, 53}:
        raise Unsupported("Outside supported organic element policy")
    if signature(m) != initial:
        raise Unsupported(
            "Isotope or specified stereo count changed during preparation"
        )
    if initial[1]:
        warning = verify_stereo(source, m)
        if warning:
            m.SetProp("_CW_stereo_warning", warning)
    return m


def verify_stereo(source, parent):
    """Use full parent graph correspondence, invariant to atom ordering and CIP names."""
    for fragment in Chem.GetMolFrags(source, asMols=True):
        plain = Chem.Mol(fragment)
        target = Chem.Mol(parent)
        Chem.RemoveStereochemistry(plain)
        Chem.RemoveStereochemistry(target)
        if Chem.MolToSmiles(plain) != Chem.MolToSmiles(target):
            continue
        # Canonical isomeric graph equality includes the location of unspecified sites,
        # tetrahedral ligand parity and directional double bonds, modulo graph symmetry.
        if Chem.MolToSmiles(fragment) == Chem.MolToSmiles(parent):
            return ""
        raise Unsupported("Site-specific stereochemical configuration changed")
    return "Stereo correspondence unverified after a change in parent constitution or charge"


def identities(m):
    smiles = Chem.MolToSmiles(m)
    stereo = list(Chem.FindPotentialStereo(m))
    n = sum(str(s.specified) != "Specified" for s in stereo)
    status = (
        "none applicable"
        if not stereo
        else (
            "specified"
            if not n
            else "unspecified" if n == len(stereo) else "partially specified"
        )
    )
    try:
        key = Chem.MolToInchiKey(m)
    except RuntimeError:
        key = ""
    return dict(
        standardized_smiles=smiles,
        inchikey=key,
        stereo_status=status,
        unspecified_count=n,
        warnings="; ".join(
            filter(
                None,
                [
                    (
                        m.GetProp("_CW_stereo_warning")
                        if m.HasProp("_CW_stereo_warning")
                        else ""
                    ),
                    "" if key else "InChIKey unavailable",
                ],
            )
        ),
    )


def recover_parent(parent, identity):
    """Verify a second serialization against the prepared isomeric parent."""
    if Chem.MolToSmiles(parent) != identity:
        raise Unsupported("Reconstructed parent identity differs")
    alternate = Chem.MolToSmiles(parent, kekuleSmiles=True, isomericSmiles=True)
    candidate = Chem.MolFromSmiles(alternate)
    if candidate is None:
        raise Unsupported("Kekule representation could not be parsed")
    Chem.AssignStereochemistry(candidate, cleanIt=True, force=True)
    # The canonical isomeric key verifies placement, not just totals.
    def inventory(m):
        return Counter((a.GetAtomicNum(), a.GetIsotope(), a.GetFormalCharge())
                       for a in m.GetAtoms())
    if (Chem.MolToSmiles(candidate) != identity
            or inventory(candidate) != inventory(parent)
            or signature(candidate) != signature(parent)
            or Chem.GetFormalCharge(candidate) != Chem.GetFormalCharge(parent)
            or candidate.GetNumBonds() != parent.GetNumBonds()):
        raise Unsupported("Recovered parent identity, stereo, isotope or charge differs")
    return candidate


def connectivity(m):
    plain = Chem.MolFromSmiles(Chem.MolToSmiles(m, isomericSmiles=False))
    if plain is None:
        raise Unsupported("Connectivity grouping key could not be parsed")
    return Chem.MolToSmiles(Chem.RemoveHs(plain), isomericSmiles=False)
