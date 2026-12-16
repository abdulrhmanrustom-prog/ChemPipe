const ruleName = k => ({
    Egan: "Egan · rectangular RDKit adaptation",
    Muegge: "Muegge-inspired RDKit adaptation"
})[k] || k;
const descriptorNames = {
    MW: "Molecular weight (Da)",
    LogP: "Calculated LogP",
    TPSA: "TPSA (Å²)",
    RotB: "Rotatable bonds",
    HBD: "Hydrogen bond donors",
    HBA: "Hydrogen bond acceptors",
    MR: "Molar refractivity",
    Fsp3: "Fraction Csp³"
};
let activeName="", recovered=null;
let activeConfig, activeId, defaultId, inputCount = 0;

function overview() {
    const ranked = Object.keys(config.rules).filter(k => config.rules[k].mode === "rank");
    $("ranking").textContent = ranked.length ? "One point for each passing rule: " + ranked.map(ruleName).join(", ") + ". Maximum score " + ranked.length + "." : "Ranking disabled. Canonical molecular identity resolves selection order.";
    const stages = {
        validation: "mandatory",
        standardization: config.standardize ? "enabled" : "disabled",
        duplicates: config.identity,
        descriptors: "enabled",
        alerts: Object.entries(config.alerts).map(([k, v]) => k + " " + v).join(", "),
        ranking: ranked.length ? "enabled" : "disabled",
        scaffolds: config.scaffold,
        selection: config.cap ? "cap " + config.cap : "disabled",
        export: "enabled"
    };
    $("sequence").replaceChildren(...config.order.map(k=>{
        const mode=config.rules[k]?.mode||stages[k];
        const item=el("li");item.dataset.mode=k==="alerts"?(Object.values(config.alerts).includes("exclude")?"exclude":Object.values(config.alerts).includes("annotate")?"annotate":"disabled"):k==="ranking"&&ranked.length?"rank":mode;
        item.append(el("strong",k[0].toUpperCase()+k.slice(1)),el("span",mode));return item
    }));
}

function advanced() {
    const box = $("custom");
    box.replaceChildren();

    function section(title, text) {
        const s = el("fieldset");
        s.disabled = $("mode").value === "Recommended";
        s.append(el("legend", title), el("p", text));
        box.append(s);
        return s
    }
    const structure = section("1. Structure validation and chemical standardization", "Validation is mandatory. ChEMBL-derived normalization and charge handling preserve supported parent structures. Unresolved mixtures and unsupported chemistry are excluded. The engine checks specified stereo and isotopes and omits tautomer canonicalization.");
    control(structure, "Standardization", config.standardize ? "on" : "off", ["on", "off"], v => {
        config.standardize = v === "on";
        config.remove_fragments = config.standardize;
        advanced()
    });
    if (config.standardize) control(structure, "Recognized salt / solvent removal", config.remove_fragments ? "on" : "off", ["on", "off"], v => config.remove_fragments = v === "on");
    const duplicate = section("2. Duplicate removal", "Recommended identity uses canonical isomeric SMILES. Connectivity mode may merge stereoisomers and isotopically distinct compounds.");
    control(duplicate, "Duplicate identity", config.identity, ["isomeric", "connectivity", "disabled"], v => {
        config.identity = v;
        overview()
    });
    const rules = section("3. Physicochemical properties and drug-likeness rules", "Bounds are inclusive. Blank entries leave the corresponding bound open. Comparisons use unrounded descriptors.");

    function bounds(parent, limits, keys) {
        const t = el("table"),
            h = t.createTHead().insertRow();
        ["Descriptor", "Minimum", "Maximum"].forEach(x => h.append(el("th", x)));
        const b = t.createTBody();
        keys.forEach(k => {
            const row = b.insertRow();
            row.append(el("th", descriptorNames[k] || k));
            [0, 1].forEach(i => {
                const input = el("input");
                input.type = "number";
                input.step = "any";
                input.value = limits[k]?.[i] ?? "";
                input.setAttribute("aria-label", k + (i ? " maximum" : " minimum"));
                input.onchange = () => {
                    (limits[k] ??= [null, null])[i] = input.value === "" ? null : Number(input.value)
                };
                row.insertCell().append(input)
            })
        });
        parent.append(t)
    }
    Object.entries(config.rules).forEach(([k, r]) => {
        const group = el("details");
        group.open = k === "Lipinski";
        const summary = el("summary", ruleName(k));
        group.append(summary);
        rules.append(group);

        function label() {
            const baseline = defaults.rules[k];
            summary.textContent = ruleName(k) + (r.violations !== baseline.violations || Object.keys(r.limits).some(f => r.limits[f].some((v, i) => v !== baseline.limits[f][i])) ? " · modified thresholds" : "")
        }
        group.onchange = label;
        label();
        control(group, "Rule behavior", r.mode, ["exclude", "rank", "annotate", "disabled"], v => {
            r.mode = v;
            overview()
        });
        control(group, "Allowed violations", r.violations, null, v => r.violations = v);
        bounds(group, r.limits, Object.keys(r.limits))
    });
    const extra = el("details");
    extra.append(el("summary", "Custom molecular property filters"));
    rules.append(extra);
    bounds(extra, config.descriptor_limits, fields);
    const alerts = section("4. Structural alert screening", "PAINS and BRENK annotate by default. Matches flag features for review and do not establish toxicity or biological inactivity.");
    Object.keys(config.alerts).forEach(k => control(alerts, k, config.alerts[k], ["annotate", "exclude", "disabled"], v => {
        config.alerts[k] = v;
        overview()
    }));
    const rank = section("5. Compound prioritization", "Choose Rank in a rule’s behavior setting to include it in the compliance score.");
    const desc = el("p");
    desc.id = "ranking";
    rank.append(desc);
    const scaffold = section("6. Scaffold generation and representative selection", "Typed Bemis–Murcko scaffolds retain atom and bond types. Grouping ignores stereo and isotopes. Molecular identity preserves both. Selection sorts by decreasing score, then canonical identity, source ID and record content. Eligible acyclic compounds bypass the cap.");
    control(scaffold, "Scaffold type", config.scaffold, ["typed", "generic", "disabled"], v => {
        config.scaffold = v;
        if (v === "disabled") config.cap = 0;
        advanced()
    });
    if (config.scaffold !== "disabled") control(scaffold, "Cap per scaffold (0 disables)", config.cap, null, v => {
        config.cap = v;
        overview()
    });
    overview()
}

function showActive() {
    const title=activeName||(activeId===defaultId?"Recommended workflow":"Custom workflow");
    for(const id of ["active","workflowHash"]){const full=el("details");full.append(el("summary","Full identifier"),el("code",activeId));
      $(id).replaceChildren(el("strong",title+"  "),el("code","CW-"+activeId.slice(0,8).toUpperCase()),full)}

}

function navigate() {
    const page = ["home", "database", "workflow", "references"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "home";
    document.querySelectorAll("main>article").forEach(a => a.hidden = a.id !== page);
    document.querySelectorAll("nav a").forEach(a => {
        if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current")
    });
    document.title = "ChemPipe · " + page[0].toUpperCase() + page.slice(1)
}
async function bibliography() {
    const refs = await api("/references.json");
    Object.entries(refs).forEach(([group, items]) => {
        const list = el("ol");
        for (const item of items) {
            const li = el("li", item.citation + " ");
            const a = el("a", item.url.includes("doi.org") ? "DOI" : "Software documentation");
            a.href = item.url;
            a.target = "_blank";
            a.rel = "noopener";
            li.append(a);
            list.append(li)
        }
        $("bibliography").append(el("h2", group), list)
    });
    $("bibliography").append(el("h2", "Implementation notes"), el("p", "ChemPipe uses a ChEMBL-derived standardization procedure adapted for molecular identity preservation. Egan uses rectangular RDKit bounds, and the nine-criterion Muegge-inspired adaptation uses physicochemical thresholds. Both use Wildman–Crippen LogP. Deterministic selection within RDKit scaffolds is a ChemPipe policy."), el("p", "RDKit " + defaults.versions.rdkit + " (BSD 3-Clause) and ChEMBL Structure Pipeline " + defaults.versions["chembl-structure-pipeline"] + " (MIT) provide the chemistry implementation. ChemPipe is distributed under the MIT license."));
}