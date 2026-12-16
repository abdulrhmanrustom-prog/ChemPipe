"use strict";
const $ = id => document.getElementById(id);
const el = (tag, text) => {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    return n
};
let defaults, fields, config, token, job, busy = false,
    generation = 0;
async function api(path, data) {
    const res = await fetch(path, data === undefined ? {} : {
        method: "POST",
        headers: {
            "X-ChemWorkflow": "local"
        },
        body: JSON.stringify(data)
    });
    const obj = await res.json();
    if (!res.ok) throw Error(obj.error || res.statusText);
    return obj;
}

function message(text) {
    $(location.hash === "#workflow" ? "feedback" : "status").textContent = text
}

function action(fn) {
    return async () => {
        try {
            await fn()
        } catch (e) {
            message(e.message)
        }
    }
}

function table(node, rows, columns) {
    node.replaceChildren();
    if (!rows.length) {
        node.textContent = "No retained records.";
        return
    }
    const t = el("table"),
        head = t.createTHead().insertRow(),
        keys = columns || Object.keys(rows[0]);
    keys.forEach(k => head.append(el("th", k)));
    const body = t.createTBody();
    rows.forEach(row => {
        const tr = body.insertRow();
        keys.forEach(k => {const cell=el("td", row[k] ?? "");if (/smiles|molblock|inchi|identifier|(^|_)id$/i.test(k)||k===$("smiles").value||k===$("idcol").value) cell.className="chemical";tr.append(cell)})
    });
    node.append(t)
}

function options(sel, values, value) {
    sel.replaceChildren();
    values.forEach(k => sel.add(new Option(k || "None", k)));
    sel.value = value
}

function control(node, title, value, choices, change) {
    const l = el("label", title),
        i = el(choices ? "select" : "input");
    l.append(i);
    node.append(l);
    if (choices) options(i, choices, String(value));
    else {
        i.type = "number";
        i.step = "any";
        i.value = value ?? ""
    }
    i.onchange = () => change(choices ? i.value : i.value === "" ? null : Number(i.value));
    return i
}

addEventListener("hashchange", navigate);
navigate();
$("reset").onclick = () => {
    $("workflowName").value="";
    $("mode").value = "Recommended";
    config = structuredClone(defaults);
    advanced();
    message("Recommended draft loaded. Apply to activate.")
};
$("apply").onclick = action(async () => {
    const result = await api("/apply", {configuration:config,name:$("workflowName").value});
    activeName=result.name;
    activeConfig = result.config;
    activeId = result.workflow_id;
    showActive();
    message("Settings applied.")
});
$("mode").onchange = () => {
    if ($("mode").value === "Recommended") config = structuredClone(defaults);
    advanced()
};
$("file").onchange = action(async () => {
    const seq = ++generation,
        f = $("file").files[0];
    token = null;
    $("run").disabled = true;
    $("source").hidden = true;
    $("results").hidden = true;
    if (!f) return;
    message("Reading database…");
    const res = await fetch("/import?name=" + encodeURIComponent(f.name), {
        method: "POST",
        headers: {
            "X-ChemWorkflow": "local"
        },
        body: f
    });
    const data = await res.json();
    if (seq !== generation) return;
    if (!res.ok) throw Error(data.error);
    token = data.token;
    inputCount = data.count;
    $("previewCount").textContent = f.name + " · " + data.preview.length + " of " + data.count + " records displayed.";
    $("source").hidden = false;
    $("count").textContent = data.count + " input records";
    options($("smiles"), data.columns, data.columns.find(k => /^(smiles|molblock)$/i.test(k)) || data.columns[0]);
    options($("idcol"), ["", ...data.columns], data.columns.find(k => /^(compound_id|id|name)$/i.test(k)) || "");
    table($("inputPreview"), data.preview, data.columns);
    $("run").disabled = busy;
    message("")
});
$("load").onchange = action(async () => {
    const f = $("load").files[0];
    if (!f) return;
    const imported = await api("/import-config", JSON.parse(await f.text()));
    config = imported.config;
    $("workflowName").value=imported.name;
    $("mode").value = "Custom";
    advanced();
    message(imported.notice || "Configuration imported as a draft. Apply to activate.");
    $("load").value = ""
});
$("save").onclick = action(async () => {
    const c = await api("/export-config", {configuration:config,name:$("workflowName").value}),
        a = el("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(c, null, 2)], {
        type: "application/json"
    }));
    a.download = "Configuration.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
});

function bars(title, rows, max, paired = false) {
    const fig = el("figure");
    fig.append(el("figcaption", title));
    rows.forEach(([name, ...vals]) => {
        const row = el("div");
        row.className = "barrow";
        row.append(el("span", name));
        const wrap = el("div");
        wrap.className = "pair";
        vals.forEach((n, i) => {
            const b = el("div");
            b.className = "bar" + (paired && !i ? " before" : "");
            b.style.width = 100 * n / Math.max(1, max) + "%";
            wrap.append(b)
        });
        row.append(wrap, el("span", vals.join(" / ")));
        fig.append(row)
    });
    $("figures").append(fig)
}

function results(state) {
    const {
        result,
        preview,
        files
    } = state, r = result.run;
    $("results").hidden = false;
    table($("metrics"), [{
        "Input records": r.records,
        "Retained": r.retained,
        "Excluded": r.records - r.retained,
        "Reduction (%)": (100 * (1 - r.retained / r.records)).toFixed(1),
        "Engine time (s)": r.seconds.toFixed(3)
    }]);
    $("metrics").append(el("p", "Workflow ID " + result.workflow_id));
    const stages=el("details"), counts=el("div");
    stages.append(el("summary","Stage-wise processing summary"),counts);
    table(counts,result.configuration.order.map(k=>({Stage:k,Entering:r.stages[k].entering,Excluded:r.stages[k].excluded,Remaining:r.stages[k].remaining})));
    $("metrics").append(stages);
    $("downstream").textContent = "For downstream analysis, use " + r.fields.standardized_smiles + ". Original structures are retained for traceability. Showing " + preview.length + " of " + r.retained + " retained records.";
    $("figures").replaceChildren();
    bars("Compounds remaining after each stage", [
        ["Input", r.records], ...result.configuration.order.map(k => [k, r.stages[k].remaining])
    ], r.records);
    if (result.configuration.cap) {
        const a = r.scaffold_frequency_before,
            b = r.scaffold_frequency_after,
            keys = [...new Set([...Object.keys(a), ...Object.keys(b)])].sort((x, y) => x - y);
        if (keys.length) bars("Non-empty scaffolds by group size · before / after selection", keys.map(k => [k + " per group", a[k] || 0, b[k] || 0]), Math.max(...Object.values(a), ...Object.values(b)), true)
    }
    const s = r.alert_summary;
    $("alerts").textContent = `Alerts evaluated on ${s.evaluated} compounds. PAINS ${s.PAINS}, BRENK ${s.BRENK}, both ${s.overlap}. Excluding all matches from evaluated catalogs at this stage would remove ${s.union}. Eligible acyclic compounds recorded at scaffold generation: ${r.acyclic}.`;
    table($("cleanPreview"), preview);
    $("downloads").replaceChildren();
    files.forEach(f => {
        const a = el("a", f);
        a.href = "/jobs/" + job + "/" + f;
        a.download = f;
        $("downloads").append(a)
    })
}
$("cancel").onclick = action(async () => {
    await api("/cancel", {
        job
    });
    message("Cancellation requested…")
});
$("run").onclick = action(async () => {
    busy = true;
    $("editor").disabled = true;
    $("progress").hidden = false;
    $("progress").removeAttribute("value");
    $("run").disabled = true;
    $("file").disabled = true;
    $("results").hidden = true;
    message("Starting workflow…");
    const start = Date.now();
    try {
        const data = await api("/run", {
            configuration: activeConfig,
            token,
            smiles: $("smiles").value,
            id: $("idcol").value,
            sdf: $("sdf").checked
        });
        job = data.job;
        $("cancel").hidden = false;
        for (;;) {
            const state = await api("/jobs/" + job);
            if (state.status === "complete") {
                results(state);
                $("status").textContent = "Workflow complete.";
                break
            }
            if (state.status !== "running") {
                $("status").textContent = state.error || "Run cancelled.";
                break
            }
            if (["Validation and standardization", "Descriptors, rules and scaffolds", "Export"].includes(state.stage)) {
                $("progress").max = inputCount;
                $("progress").value = state.processed
            } else $("progress").removeAttribute("value");
            $("status").textContent = (state.stage + " · " + state.processed + " records processed in stage · " + ((Date.now() - start) / 1000).toFixed(1) + " s");
            await new Promise(resolve => setTimeout(resolve, 200))
        }
    } finally {
        busy = false;
        $("editor").disabled = false;
        $("progress").hidden = true;
        $("file").disabled = false;
        $("cancel").hidden = true;
        $("run").disabled = !token
    }
});
action(async () => {
    const d = await api("/defaults");
    defaults = d.config;
    fields = d.descriptors;
    config = structuredClone(defaults);
    activeConfig = structuredClone(defaults);
    defaultId = activeId = d.workflow_id;
    advanced();
    showActive();
    await bibliography();
})();
function clearLookup(){recovered=null;$("retrieved").hidden=true;$("lookupMsg").textContent="";$("importLink").hidden=true}
$("lookup").oninput=clearLookup;
$("retrieve").onclick=async()=>{
    clearLookup();const requested=$("lookup").value;
    try{const result=await api("/retrieve",{id:requested});if($("lookup").value!==requested)return;
        recovered=result;$("record").replaceChildren(el("strong",result.name||"Registered workflow"),el("p",result.short_id+" · Engine "+result.config.versions.engine+" · Schema "+result.config.schema+" · "+(result.compatible?"Compatible":"Incompatible")),el("code",result.workflow_id));
        $("parameters").textContent=JSON.stringify(result.config,null,2);
        $("retrieved").hidden=false;$("accept").disabled=!result.compatible;
    }catch(e){if($("lookup").value===requested){$("lookupMsg").textContent=e.message;$("importLink").hidden=false}}
};
$("importLink").onclick=e=>{e.preventDefault();$("load").click()};
$("accept").onclick=action(async()=>{
    if(!recovered||!recovered.compatible)return;
    const result=await api("/apply",{configuration:recovered.config,name:recovered.name});
    activeConfig=result.config;activeName=result.name;activeId=result.workflow_id;config=structuredClone(activeConfig);
    $("workflowName").value=activeName;$("mode").value=activeId===defaultId?"Recommended":"Custom";
    advanced();showActive();message("Retrieved workflow applied. Use Database to run it.");
});
