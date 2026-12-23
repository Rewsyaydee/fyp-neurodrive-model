/* Shared participant-friendly questionnaire renderer for NeuroDrive.
 *
 * Used by the live dashboard questionnaire gates and the Review session page.
 * Exposes window.NeuroQuestionnaire.render(container, timepointId, schema, raw).
 */
(function () {
    "use strict";

    const STYLE_ID = "ndq-style";
    const STYLE_TEXT = `
.ndq-wrap { display: flex; flex-direction: column; gap: 14px; color: var(--text, #fff); }
.ndq-intro { font-size: 14px; line-height: 1.45; color: var(--muted, rgba(255,255,255,.78)); margin: 0; }
.ndq-instrument { border: 1px solid var(--line, rgba(255,255,255,.16)); border-radius: 14px; padding: 14px 15px; background: var(--panel, rgba(255,255,255,.04)); }
.ndq-instrument h3 { margin: 0 0 4px; font-size: 16px; line-height: 1.25; }
.ndq-note { margin: 0 0 12px; font-size: 13px; line-height: 1.4; color: var(--muted, rgba(255,255,255,.7)); }
.ndq-row { padding: 10px 0; border-top: 1px dashed var(--line, rgba(255,255,255,.12)); }
.ndq-row:first-of-type { border-top: none; }
.ndq-row.ndq-missing { background: rgba(255, 209, 102, .07); border-radius: 8px; padding-left: 8px; padding-right: 8px; }
.ndq-question { font-size: 14px; line-height: 1.4; margin-bottom: 8px; font-weight: 600; }
.ndq-question .ndq-req { color: var(--accent, #ff85a2); margin-left: 3px; }
.ndq-hint { font-size: 12px; line-height: 1.35; color: var(--muted, rgba(255,255,255,.65)); font-weight: 400; margin-top: 2px; }
.ndq-choices { display: flex; flex-wrap: wrap; gap: 7px; }
.ndq-choice { appearance: none; border: 1px solid var(--line, rgba(255,255,255,.18)); background: var(--panel, rgba(255,255,255,.05)); color: var(--text, #fff); border-radius: 10px; padding: 9px 12px; font: inherit; font-size: 13px; line-height: 1.25; cursor: pointer; min-height: 40px; text-align: center; flex: 1 1 auto; }
.ndq-choice:hover { border-color: var(--accent, #ff85a2); }
.ndq-choice.active { background: rgba(255, 133, 162, .22); border-color: var(--accent, #ff85a2); color: var(--text, #fff); font-weight: 700; }
.ndq-item { padding: 10px 0; border-top: 1px dashed var(--line, rgba(255,255,255,.12)); }
.ndq-item:first-of-type { border-top: none; }
.ndq-item.ndq-missing { background: rgba(255, 209, 102, .07); border-radius: 8px; padding-left: 8px; padding-right: 8px; }
.ndq-item-title { font-size: 14px; font-weight: 600; margin-bottom: 8px; line-height: 1.35; }
.ndq-slider-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 12px; align-items: center; }
.ndq-slider-label { grid-column: 1 / -1; font-size: 14px; line-height: 1.4; font-weight: 600; }
.ndq-slider-hint { grid-column: 1 / -1; font-size: 12px; line-height: 1.35; color: var(--muted, rgba(255,255,255,.68)); margin-top: -2px; }
.ndq-slider-main { display: flex; align-items: center; gap: 10px; grid-column: 1 / -1; }
.ndq-slider-main input[type="range"] { flex: 1 1 auto; min-width: 120px; accent-color: var(--accent, #ff85a2); height: 28px; cursor: pointer; }
.ndq-value-badge { min-width: 62px; text-align: center; padding: 5px 8px; border-radius: 9px; border: 1px solid var(--line, rgba(255,255,255,.16)); background: var(--panel, rgba(255,255,255,.05)); font-variant-numeric: tabular-nums; font-size: 14px; font-weight: 700; }
.ndq-value-badge.unset { color: var(--muted, rgba(255,255,255,.6)); font-weight: 500; font-size: 11px; }
.ndq-anchors { grid-column: 1 / -1; display: flex; justify-content: space-between; gap: 8px; font-size: 11px; color: var(--muted, rgba(255,255,255,.65)); margin-top: -1px; }
.ndq-anchors span:nth-child(2) { text-align: center; }
.ndq-anchors span:last-child { text-align: right; }
.ndq-field-row { display: grid; grid-template-columns: minmax(190px, 1fr) minmax(180px, 1.2fr); gap: 8px 12px; align-items: center; padding: 9px 0; border-top: 1px dashed var(--line, rgba(255,255,255,.12)); }
.ndq-field-row:first-of-type { border-top: none; }
.ndq-field-row.ndq-missing { background: rgba(255, 209, 102, .07); border-radius: 8px; padding-left: 8px; padding-right: 8px; }
.ndq-field-label { font-size: 13px; line-height: 1.35; font-weight: 600; }
.ndq-field-row input[type="text"], .ndq-field-row input[type="number"], .ndq-field-row select, .ndq-field-row textarea { width: 100%; box-sizing: border-box; background: var(--panel, rgba(255,255,255,.06)); color: var(--text, #fff); border: 1px solid var(--line, rgba(255,255,255,.18)); border-radius: 9px; padding: 9px 10px; font: inherit; font-size: 13px; min-height: 40px; }
.ndq-field-row textarea { min-height: 64px; resize: vertical; }
.ndq-check { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; cursor: pointer; }
.ndq-check input { width: 20px; height: 20px; accent-color: var(--accent, #ff85a2); }
.ndq-safety { margin-top: 5px; color: #ffd166; font-size: 12px; font-weight: 600; }
.ndq-errors { border: 1px solid rgba(255, 102, 128, .5); background: rgba(255, 102, 128, .12); color: #ffb3c1; border-radius: 10px; padding: 9px 11px; font-size: 13px; line-height: 1.4; }
@media (max-width: 700px) {
  .ndq-field-row { grid-template-columns: 1fr; }
  .ndq-choice { flex-basis: 45%; }
}
`;

    function injectStyles() {
        if (document.getElementById(STYLE_ID)) return;
        const style = document.createElement("style");
        style.id = STYLE_ID;
        style.textContent = STYLE_TEXT;
        document.head.appendChild(style);
    }

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function numberOrNull(value) {
        if (value === null || value === undefined || value === "") return null;
        const n = Number(value);
        return Number.isFinite(n) ? n : null;
    }

    function fieldRequired(field) {
        if (field.required !== undefined) return Boolean(field.required);
        return !["text", "textarea"].includes(field.type || "scale");
    }

    function addSliderControl(parent, options) {
        const row = el("div", "ndq-item");
        const sliderRow = el("div", "ndq-slider-row");
        const label = el("div", "ndq-slider-label");
        label.textContent = options.label || "";
        if (options.required) label.appendChild(el("span", "ndq-req", " *"));
        const hint = el("div", "ndq-slider-hint", options.hint || "");
        const main = el("div", "ndq-slider-main");
        const input = document.createElement("input");
        input.type = "range";
        input.min = String(options.min);
        input.max = String(options.max);
        input.step = String(options.step || 1);
        const midpoint = Math.round((Number(options.min) + Number(options.max)) / 2);
        let answered = options.value !== null && options.value !== undefined;
        input.value = String(answered ? options.value : midpoint);
        input.setAttribute("aria-label", options.label || "Rating");
        const badge = el("span", "ndq-value-badge");
        const setBadge = () => {
            if (answered) {
                badge.textContent = String(input.value);
                badge.classList.remove("unset");
            } else {
                badge.textContent = "Not answered";
                badge.classList.add("unset");
            }
        };
        setBadge();
        const onInput = () => {
            answered = true;
            setBadge();
            row.classList.remove("ndq-missing");
        };
        input.addEventListener("input", onInput);
        input.addEventListener("change", onInput);
        main.appendChild(input);
        main.appendChild(badge);
        const anchors = el("div", "ndq-anchors");
        anchors.appendChild(el("span", "", options.minLabel || String(options.min)));
        if (options.midLabel) anchors.appendChild(el("span", "", options.midLabel));
        else anchors.appendChild(el("span", "", ""));
        anchors.appendChild(el("span", "", options.maxLabel || String(options.max)));
        sliderRow.appendChild(label);
        if (options.hint) sliderRow.appendChild(hint);
        sliderRow.appendChild(main);
        sliderRow.appendChild(anchors);
        row.appendChild(sliderRow);
        parent.appendChild(row);
        return {
            row: row,
            read: () => (answered ? numberOrNull(input.value) : null),
            validate: () => {
                if (!options.required || answered) return true;
                row.classList.add("ndq-missing");
                return false;
            },
            focus: () => input.focus(),
        };
    }

    function renderFields(parent, instrument, timepoint, rawValue) {
        const values = rawValue && typeof rawValue === "object" ? rawValue : {};
        const controls = {};
        instrument.fields.forEach((field) => {
            const required = fieldRequired(field);
            const name = field.id;
            const existing = values[name];
            const type = field.type || "scale";
            if (type === "scale") {
                const control = addSliderControl(parent, {
                    label: field.label,
                    hint: field.hint || "",
                    min: field.min,
                    max: field.max,
                    step: field.step || 1,
                    minLabel: field.min_label || String(field.min),
                    midLabel: field.mid_label || "",
                    maxLabel: field.max_label || String(field.max),
                    required: required,
                    value: numberOrNull(existing),
                });
                controls[name] = {
                    kind: "field",
                    field: field,
                    required: required,
                    read: control.read,
                    validate: control.validate,
                    focus: control.focus,
                };
                return;
            }
            const row = el("div", "ndq-field-row");
            const label = el("div", "ndq-field-label");
            label.textContent = field.label || name;
            if (required) label.appendChild(el("span", "ndq-req", " *"));
            row.appendChild(label);
            let read;
            let validate;
            let focus;
            if (type === "select" && Array.isArray(field.options) && field.options.length === 1 && String(field.options[0]) === "Yes") {
                const wrap = el("label", "ndq-check");
                const checkbox = document.createElement("input");
                checkbox.type = "checkbox";
                checkbox.checked = String(existing || "").trim() === "Yes";
                wrap.appendChild(checkbox);
                wrap.appendChild(el("span", "", "Yes"));
                row.appendChild(wrap);
                read = () => (checkbox.checked ? "Yes" : "");
                validate = () => {
                    if (!required || checkbox.checked) return true;
                    row.classList.add("ndq-missing");
                    return false;
                };
                focus = () => checkbox.focus();
            } else if (type === "select") {
                const select = document.createElement("select");
                const blank = document.createElement("option");
                blank.value = "";
                blank.textContent = required ? "Select an answer..." : "Not answered";
                select.appendChild(blank);
                (field.options || []).forEach((option) => {
                    const opt = document.createElement("option");
                    opt.value = String(option);
                    opt.textContent = String(option);
                    select.appendChild(opt);
                });
                const existingText = existing === null || existing === undefined ? "" : String(existing);
                select.value = existingText;
                select.addEventListener("change", () => row.classList.remove("ndq-missing"));
                row.appendChild(select);
                read = () => select.value;
                validate = () => {
                    if (!required || select.value) return true;
                    row.classList.add("ndq-missing");
                    return false;
                };
                focus = () => select.focus();
            } else if (type === "number") {
                const input = document.createElement("input");
                input.type = "number";
                if (field.min !== undefined) input.min = String(field.min);
                if (field.max !== undefined) input.max = String(field.max);
                if (field.step !== undefined) input.step = String(field.step);
                input.value = existing === null || existing === undefined ? "" : String(existing);
                input.addEventListener("input", () => row.classList.remove("ndq-missing"));
                row.appendChild(input);
                read = () => numberOrNull(input.value);
                validate = () => {
                    if (!required || input.value !== "") return true;
                    row.classList.add("ndq-missing");
                    return false;
                };
                focus = () => input.focus();
            } else if (type === "textarea") {
                const textarea = document.createElement("textarea");
                textarea.rows = 2;
                textarea.value = existing === null || existing === undefined ? "" : String(existing);
                row.appendChild(textarea);
                read = () => textarea.value.trim();
                validate = () => true;
                focus = () => textarea.focus();
            } else {
                const input = document.createElement("input");
                input.type = "text";
                input.value = existing === null || existing === undefined ? "" : String(existing);
                row.appendChild(input);
                read = () => input.value.trim();
                validate = () => true;
                focus = () => input.focus();
            }
            parent.appendChild(row);
            controls[name] = {
                kind: "field",
                field: field,
                required: required,
                read: read,
                validate: validate,
                focus: focus,
            };
        });
        return controls;
    }

    function renderItems(parent, instrument, instId, rawValue) {
        const values = Array.isArray(rawValue) ? rawValue : [];
        const scale = instrument.scale || [];
        const scaleLabels = instrument.scale_labels || scale.map(String);
        const controls = [];
        const isSsq = instId === "ssq";
        instrument.items.forEach((text, index) => {
            const item = el("div", "ndq-item");
            const title = el("div", "ndq-item-title");
            title.textContent = text;
            title.appendChild(el("span", "ndq-req", " *"));
            item.appendChild(title);
            const choices = el("div", "ndq-choices");
            const buttons = [];
            let selected = numberOrNull(values[index]);
            const safety = el("div", "ndq-safety hidden");
            const refresh = () => {
                buttons.forEach((btn) => {
                    const active = selected !== null && Number(btn.dataset.value) === selected;
                    btn.classList.toggle("active", active);
                    btn.setAttribute("aria-pressed", active ? "true" : "false");
                });
                if (isSsq) {
                    if (selected !== null && selected >= 2) {
                        safety.textContent = "Moderate or severe symptom — please tell the researcher now.";
                        safety.classList.remove("hidden");
                    } else {
                        safety.classList.add("hidden");
                    }
                }
            };
            scale.forEach((value, valueIndex) => {
                const button = document.createElement("button");
                button.type = "button";
                button.className = "ndq-choice";
                button.dataset.value = String(value);
                const labelText = scaleLabels[valueIndex] !== undefined ? scaleLabels[valueIndex] : String(value);
                button.textContent = labelText;
                button.title = labelText + " (" + value + ")";
                button.addEventListener("click", () => {
                    selected = Number(value);
                    item.classList.remove("ndq-missing");
                    refresh();
                });
                buttons.push(button);
                choices.appendChild(button);
            });
            refresh();
            item.appendChild(choices);
            if (isSsq) item.appendChild(safety);
            parent.appendChild(item);
            controls.push({
                row: item,
                read: () => selected,
                validate: () => {
                    if (selected !== null) return true;
                    item.classList.add("ndq-missing");
                    return false;
                },
                focus: () => (buttons.find((btn) => btn.classList.contains("active")) || buttons[0] || { focus: () => {} }).focus(),
                label: text,
            });
        });
        return controls;
    }

    function renderScales(parent, instrument, rawValue) {
        const values = rawValue && typeof rawValue === "object" ? rawValue : {};
        const controls = {};
        instrument.scales.forEach((scale) => {
            const control = addSliderControl(parent, {
                label: scale.label,
                hint: scale.hint || "",
                min: scale.min,
                max: scale.max,
                step: scale.step || 1,
                minLabel: scale.min_label || String(scale.min),
                midLabel: scale.mid_label || "",
                maxLabel: scale.max_label || String(scale.max),
                required: true,
                value: numberOrNull(values[scale.id]),
            });
            controls[scale.id] = control;
        });
        return controls;
    }

    function renderSliders(parent, instrument, rawValue) {
        const values = rawValue && typeof rawValue === "object" ? rawValue : {};
        const controls = {};
        instrument.items.forEach((item) => {
            const value = numberOrNull(values[item.id]);
            const control = addSliderControl(parent, {
                label: item.label,
                hint: [item.question, item.hint].filter(Boolean).join(" "),
                min: instrument.min,
                max: instrument.max,
                step: instrument.step || 1,
                minLabel: item.min_label || String(instrument.min),
                midLabel: item.mid_label || "",
                maxLabel: item.max_label || String(instrument.max),
                required: true,
                value: value,
            });
            controls[item.id] = control;
        });
        return controls;
    }

    function render(container, timepointId, schema, rawValues, options) {
        injectStyles();
        const opts = options || {};
        const timepoints = schema.timepoints || [];
        const timepoint = timepoints.find((tp) => tp.id === timepointId);
        if (!timepoint) throw new Error("Unknown questionnaire timepoint: " + timepointId);
        const raw = rawValues && typeof rawValues === "object" ? rawValues : {};
        container.innerHTML = "";
        const wrap = el("div", "ndq-wrap");
        if (opts.intro) wrap.appendChild(el("p", "ndq-intro", opts.intro));
        const controls = {};
        timepoint.instruments.forEach((instId) => {
            const inst = (schema.instruments || {})[instId];
            if (!inst) return;
            const section = el("section", "ndq-instrument");
            section.dataset.instrument = instId;
            const labels = timepoint.instrument_labels || {};
            section.appendChild(el("h3", "", labels[instId] || inst.label || instId));
            if (inst.note) section.appendChild(el("p", "ndq-note", inst.note));
            const body = el("div");
            if (inst.type === "items") {
                controls[instId] = { kind: "items", label: inst.label, items: renderItems(body, inst, instId, raw[instId]) };
            } else if (inst.type === "scales") {
                controls[instId] = { kind: "scales", label: inst.label, scales: renderScales(body, inst, raw[instId]) };
            } else if (inst.type === "sliders") {
                controls[instId] = { kind: "sliders", label: inst.label, items: renderSliders(body, inst, raw[instId]) };
            } else if (inst.type === "fields") {
                controls[instId] = { kind: "fields", label: inst.label, fields: renderFields(body, inst, timepoint, raw[instId]) };
            }
            section.appendChild(body);
            wrap.appendChild(section);
        });
        container.appendChild(wrap);
        const errorBox = el("div", "ndq-errors hidden");
        container.appendChild(errorBox);

        function read() {
            const result = {};
            Object.keys(controls).forEach((instId) => {
                const control = controls[instId];
                if (control.kind === "items") {
                    result[instId] = control.items.map((item) => item.read());
                } else if (control.kind === "scales") {
                    const obj = {};
                    Object.keys(control.scales).forEach((key) => { obj[key] = control.scales[key].read(); });
                    result[instId] = obj;
                } else if (control.kind === "sliders") {
                    const obj = {};
                    Object.keys(control.items).forEach((key) => { obj[key] = control.items[key].read(); });
                    result[instId] = obj;
                } else if (control.kind === "fields") {
                    const obj = {};
                    Object.keys(control.fields).forEach((key) => { obj[key] = control.fields[key].read(); });
                    result[instId] = obj;
                }
            });
            return result;
        }

        function validate() {
            const errors = [];
            let firstFocus = null;
            Object.keys(controls).forEach((instId) => {
                const control = controls[instId];
                const inst = (schema.instruments || {})[instId] || {};
                const label = (timepoint.instrument_labels || {})[instId] || inst.label || instId;
                if (control.kind === "items") {
                    control.items.forEach((item, index) => {
                        if (!item.validate()) {
                            errors.push(label + ": question " + (index + 1) + " is unanswered.");
                            if (!firstFocus) firstFocus = item.focus;
                        }
                    });
                } else if (control.kind === "scales") {
                    Object.keys(control.scales).forEach((key) => {
                        if (!control.scales[key].validate()) {
                            const scale = (inst.scales || []).find((item) => item.id === key);
                            errors.push(label + ": " + (scale ? scale.label : key) + " is unanswered.");
                            if (!firstFocus) firstFocus = control.scales[key].focus;
                        }
                    });
                } else if (control.kind === "sliders") {
                    Object.keys(control.items).forEach((key) => {
                        if (!control.items[key].validate()) {
                            const item = (inst.items || []).find((entry) => entry.id === key);
                            errors.push(label + ": " + (item ? item.label : key) + " is unanswered.");
                            if (!firstFocus) firstFocus = control.items[key].focus;
                        }
                    });
                } else if (control.kind === "fields") {
                    Object.keys(control.fields).forEach((key) => {
                        const field = control.fields[key];
                        if (!field.validate()) {
                            errors.push(label + ": " + (field.field.label || key) + " is required.");
                            if (!firstFocus) firstFocus = field.focus;
                        }
                    });
                }
            });
            if (errors.length) {
                errorBox.textContent = "Please answer " + errors.length + " required item" + (errors.length === 1 ? "" : "s") + " before continuing.";
                errorBox.classList.remove("hidden");
                if (firstFocus) { try { firstFocus(); } catch (error) { /* ignore */ } }
            } else {
                errorBox.classList.add("hidden");
            }
            return errors;
        }

        function isComplete() {
            let complete = true;
            Object.keys(controls).forEach((instId) => {
                const control = controls[instId];
                if (control.kind === "items") {
                    control.items.forEach((item) => { if (item.read() === null) complete = false; });
                } else if (control.kind === "scales") {
                    Object.keys(control.scales).forEach((key) => { if (control.scales[key].read() === null) complete = false; });
                } else if (control.kind === "sliders") {
                    Object.keys(control.items).forEach((key) => { if (control.items[key].read() === null) complete = false; });
                } else if (control.kind === "fields") {
                    Object.keys(control.fields).forEach((key) => {
                        const entry = control.fields[key];
                        if (!entry.required) return;
                        const value = entry.read();
                        if (value === null || value === undefined || value === "") complete = false;
                    });
                }
            });
            return complete;
        }

        return {
            timepointId: timepointId,
            read: read,
            validate: validate,
            isComplete: isComplete,
            container: container,
        };
    }

    window.NeuroQuestionnaire = {
        render: render,
        injectStyles: injectStyles,
        fieldRequired: fieldRequired,
    };
})();
