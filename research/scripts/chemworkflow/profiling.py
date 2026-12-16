from functools import lru_cache
from math import isfinite
from rdkit import Chem
from rdkit.Chem import Descriptors, Crippen, rdMolDescriptors as D, FilterCatalog as FC
from rdkit.Chem.Scaffolds import MurckoScaffold


def descriptors(m):
    values = dict(
        MW=Descriptors.MolWt(m),
        LogP=Crippen.MolLogP(m),
        TPSA=D.CalcTPSA(m, includeSandP=False),
        HBA=D.CalcNumHBA(m),
        HBD=D.CalcNumHBD(m),
        RotB=D.CalcNumRotatableBonds(m, D.NumRotatableBondsOptions.Strict),
        MR=Crippen.MolMR(m),
        heavy_atoms=m.GetNumHeavyAtoms(),
        total_atoms=Chem.AddHs(m).GetNumAtoms(),
        rings=D.CalcNumRings(m),
        carbons=sum(a.GetAtomicNum() == 6 for a in m.GetAtoms()),
        heteroatoms=D.CalcNumHeteroatoms(m),
        Fsp3=D.CalcFractionCSP3(m),
        formal_charge=Chem.GetFormalCharge(m),
    )
    if not all(isfinite(value) for value in values.values()):
        raise ValueError("Non-finite descriptor")
    return values


def failures(values, limits):
    return [
        k
        for k, (lo, hi) in limits.items()
        if (lo is not None and values[k] < lo) or (hi is not None and values[k] > hi)
    ]


@lru_cache(maxsize=2)
def catalog(name):
    params = FC.FilterCatalogParams()
    params.AddCatalog(getattr(params.FilterCatalogs, name))
    return FC.FilterCatalog(params)


def matches(m, name):
    return sorted(x.GetDescription() for x in catalog(name).GetMatches(m))


def scaffold(m, kind):
    copy = Chem.Mol(m)
    for atom in copy.GetAtoms():
        atom.SetIsotope(0)
    core = MurckoScaffold.GetScaffoldForMol(Chem.RemoveHs(copy))
    if kind == "generic" and core.GetNumAtoms():
        core = MurckoScaffold.MakeScaffoldGeneric(core)
    Chem.RemoveStereochemistry(core)
    return Chem.MolToSmiles(core)
