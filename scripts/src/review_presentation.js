// noinspection DuplicatedCode
/* Trusted local presentation helpers. All report/agent strings are text, never HTML. */
const ReviewPresentation = (() => {
    'use strict';

    /**
     * @typedef {object} StepHeartbeat
     * @property {string} [phase]
     * @property {number} elapsed_sec
     * @property {number} remaining_sec
     * @property {number} idle_sec
     * @property {number} stdout_bytes
     * @property {number} stderr_bytes
     * @property {string} [at]
     * @property {Record<string, number>} [events]
     */
    /**
     * @typedef {object} RunState
     * @property {boolean} [running]
     * @property {boolean} [cancel_requested]
     * @property {boolean} [workspace_busy]
     * @property {number|null} [returncode]
     * @property {boolean} [recovered]
     * @property {string|null} [resource_scope]
     * @property {string|null} [resource_kind]
     * @property {string|null} [recorded_run_id]
     * @property {string|null} [manifest_status]
     * @property {string|null} [current_step]
     * @property {string|null} [started_at]
     * @property {string|null} [finished_at]
     * @property {string|null} [updated_at]
     * @property {string|null} [last_activity_at]
     * @property {StepHeartbeat|null} [step_heartbeat]
     * @property {string|null} [step_last_activity_at]
     */
    /**
     * @typedef {object} EvidenceDiagnostic
     * @property {string} kind
     * @property {string|null} [path]
     */
    /**
     * @typedef {object} AvailabilityView
     * @property {string|null} [agent]
     * @property {object|null} [evidence]
     * @property {string|null} [evidence_summary]
     * @property {string|null} [evidence_error]
     * @property {EvidenceDiagnostic[]} [evidence_diagnostics]
     * @property {object|null} [proposal]
     * @property {string|null} [proposal_error]
     */
    /**
     * @typedef {object} DecisionEvent
     * @property {string} [status]
     * @property {string} [time]
     * @property {string} [reason]
     * @property {string|null} [content_sha256]
     */
    /**
     * @typedef {object} EvidenceSource
     * @property {string} [kind]
     * @property {string} [path]
     * @property {string|null} [sha256]
     * @property {string|null} [source_snapshot_sha256]
     * @property {string[]} [claims]
     */
    /**
     * @typedef {object} FindingRecord
     * @property {string} [severity]
     * @property {string} [code]
     * @property {string} [category]
     * @property {number|null} [line]
     * @property {string} [detail]
     * @property {string} [message]
     * @property {string} [path]
     */
    /**
     * @typedef {object} EvidenceInventory
     * @property {string} [evidence_profile]
     * @property {EvidenceSource[]} [sources]
     * @property {string|null} [source_snapshot_sha256]
     * @property {FindingRecord[]} [findings]
     * @property {string[]} [limitations]
     */
    /**
     * @typedef {object} ProposalAgentClaims
     * @property {string} [reason]
     * @property {Record<string, unknown>} [metadata]
     */
    /**
     * @typedef {object} ProposalAudit
     * @property {string} [status]
     * @property {FindingRecord[]} [findings]
     * @property {string[]} [limitations]
     */
    /**
     * @typedef {object} ProposalRecord
     * @property {string} [run_id]
     * @property {ProposalAgentClaims} [agent_claims]
     * @property {ProposalAudit} [audit]
     */
    /**
     * @typedef {object} AgentAttemptRecord
     * @property {string|null} [outcome]
     * @property {string|null} [state]
     * @property {string|null} [run_id]
     * @property {string|null} [finished_at]
     * @property {string|null} [reason]
     * @property {string|null} [agent_reason]
     * @property {string[]} [inspected_sources]
     * @property {Array<{path: string, detail: string}>} [evidence]
     * @property {boolean} [can_iterate]
     */

    function node(tag, text, cls) {
        const element = document.createElement(tag);
        if (cls) element.className = cls;
        if (text != null) element.textContent = String(text);
        return element;
    }
    function empty(text) { return node('p', text, 'muted'); }
    function list(items, render, separated = false) {
        const ul = node('ul', null, 'record-list' + (separated ? ' separated' : ''));
        for (const item of items) {
            const li = node('li');
            render(li, item);
            ul.append(li);
        }
        return ul;
    }
    function definition(rows, cls = 'run-details') {
        const dl = node('dl', null, cls);
        for (const [label, value] of rows) {
            if (value == null) continue;
            const dt = node('dt', label), dd = node('dd', value);
            if (cls === 'metrics') {
                const group = node('div'); group.append(dt, dd); dl.append(group);
            } else dl.append(dt, dd);
        }
        return dl;
    }
    function rawJson(data) {
        const detail = node('details');
        const pre = node('pre', JSON.stringify(data, null, 2), 'short');
        pre.tabIndex = 0;
        detail.append(node('summary', 'Raw JSON'), pre);
        return detail;
    }
    function seconds(value, round = Math.floor) {
        if (!Number.isFinite(value)) return 'Unavailable';
        const n = Math.max(0, round(value));
        const h = Math.floor(n / 3600), m = Math.floor(n % 3600 / 60), s = n % 60;
        return (h ? h + 'h ' : '') + (h || m ? m + 'm ' : '') + s + 's';
    }
    function bytes(value) {
        if (!Number.isFinite(value)) return 'Unavailable';
        return value < 1000 ? value + ' B' : value < 1000000 ? (value / 1000).toFixed(1) + ' kB' : (value / 1000000).toFixed(2) + ' MB';
    }
    /**
     * @param {HTMLElement} element
     * @param {RunState} state
     */
    function runStatus(element, state) {
        const status = state.running ? (state.cancel_requested ? 'Cancellation requested' : 'Running') :
            state.workspace_busy ? 'Workspace busy (execution ownership unknown)' :
                state.returncode != null ? 'Finished (exit ' + state.returncode + ')' :
                    state.recovered ? 'Recovered manifest' : 'No run in this session';
        const rows = [['Resource', state.resource_scope ? state.resource_kind + ': ' + state.resource_scope : null],
            ['Recorded run', state.recorded_run_id], ['Manifest', state.manifest_status], ['Step', state.current_step]];
        if (state.started_at) {
            // A recovered or terminal record must not acquire elapsed time on every poll.
            const end = Date.parse(state.finished_at || (state.running && !state.recovered ? new Date().toISOString() : state.updated_at));
            const delta = end - Date.parse(state.started_at);
            if (Number.isFinite(delta)) rows.push(['Elapsed', seconds(delta / 1000)]);
        }
        if (state.last_activity_at) rows.push(['Last observed output', state.last_activity_at]);
        const fragment = [node('p', status, 'run-status'), definition(rows)];
        if (state.recovered) fragment.push(empty('Recovered diagnostic record; not proof of a live process.'));
        if (state.resource_scope && state.workspace_busy && !state.running) {
            fragment.push(empty('Workspace busy. The log below belongs to the selected resource, not necessarily the active execution.'));
        }
        // Avoid rebuilding identical live regions on every polling tick.
        const key = JSON.stringify([status, rows, !!state.recovered]);
        if (element.dataset.renderKey !== key) {
            element.replaceChildren(...fragment);
            element.dataset.renderKey = key;
        }
    }
    /**
     * @param {HTMLElement} element
     * @param {RunState} state
     */
    function heartbeat(element, state) {
        element.replaceChildren();
        if (!state.current_step || state.manifest_status !== 'RUNNING') return;
        const h = state.step_heartbeat;
        const recorded = state.recovered || !state.running;
        if (recorded) element.append(empty('Recorded supervisor snapshot (not a live progress indicator).'));
        if (!h || !Number.isFinite(h.elapsed_sec) || !Number.isFinite(h.remaining_sec) || !Number.isFinite(h.idle_sec)) {
            element.append(empty('No supervisor pulse recorded for this step.'));
        } else {
            element.append(node('h3', (h.phase || 'Agent') + ' invocation'), definition([
                ['Elapsed', seconds(h.elapsed_sec)],
                ['Remaining timeout', seconds(h.remaining_sec, Math.ceil)],
                ['Idle at pulse', seconds(h.idle_sec)],
                ['Stdout', bytes(h.stdout_bytes)], ['Stderr', bytes(h.stderr_bytes)],
            ], 'metrics'));
            const rows = [['Last pulse', h.at], ['Step last output', state.step_last_activity_at || 'Not yet observed']];
            if (h.at && !recorded) {
                const age = (Date.now() - Date.parse(h.at)) / 1000;
                if (Number.isFinite(age) && age >= 0) rows.push(['Pulse age', seconds(age)]);
            }
            element.append(definition(rows));
            if (h.stdout_bytes === 0 && h.stderr_bytes === 0) element.append(empty('No subprocess output observed.'));
            const counts = Object.entries(h.events || {});
            if (counts.length) element.append(node('h3', 'Observed events'), definition(counts, 'metrics'));
        }
        if (!h) element.append(definition([['Step last output', state.step_last_activity_at || 'Not yet observed']]));
        element.append(empty('Supervisor activity is not provider progress. Event counts are observations, not task completion.'));
    }
    function updateLog(element, text) {
        element.tabIndex = 0;
        if (element.textContent === text) return;
        const oldTop = element.scrollTop;
        const atEnd = element.scrollHeight - element.clientHeight - oldTop <= 32;
        element.textContent = text;
        element.scrollTop = atEnd ? element.scrollHeight : oldTop;
    }
    function stateBlock(label, text, tone) {
        const block = node('section', null, 'state-block');
        block.append(node('strong', label), node('div', text, 'state-value' + (tone ? ' ' + tone : '')));
        return block;
    }
    /**
     * @param {HTMLElement} element
     * @param {AvailabilityView} view
     */
    function availability(element, view) {
        const agent = stateBlock('Agent', view.agent || 'Read-only target');
        const evidence = stateBlock('Evidence', view.evidence ? 'Current' : view.evidence_summary || view.evidence_error || 'Unavailable', view.evidence ? 'good' : 'warning');
        if (!view.evidence && view.evidence_diagnostics?.length) {
            evidence.append(list(view.evidence_diagnostics, (li, item) => {
                li.append(node('span', item.kind, 'record-text'));
                if (item.path != null) li.append(node('code', item.path, 'source-path'));
            }));
        }
        // Suppress only the exact duplicate diagnostic; do not hide other failures.
        const duplicate = !!view.evidence_error && view.proposal_error === 'Stored proposal unavailable: ' + view.evidence_error;
        const proposal = stateBlock('Proposal', view.proposal ? 'Active proposal' : duplicate ? 'Stored proposal unavailable. See evidence diagnostics above.' : view.proposal_error || 'No active proposal', view.proposal ? 'good' : view.proposal_error ? 'warning' : '');
        element.replaceChildren(agent, evidence, proposal);
    }
    function sourceRow(li, source) {
        const digest = source.kind === 'evidence-report' ? source.source_snapshot_sha256 : source.sha256;
        const label = source.kind === 'evidence-report' ? 'Snapshot SHA-256' : 'SHA-256';
        li.append(node('code', source.path, 'source-path'), node('span', digest == null ? 'Source missing in snapshot' : label + ': ' + digest, 'digest'));
        if (source.claims?.length) li.append(list(source.claims, (item, claim) => item.textContent = claim));
    }
    function sources(element, rows) {
        element.replaceChildren(rows.length ? list(rows, sourceRow, true) : empty('No current validated proposal. Available inventory is shown separately.'));
    }
    function findingRow(li, item) {
        const heading = [item.severity, item.code || item.category, item.line != null ? 'Line ' + item.line : null].filter(Boolean).join(' · ');
        if (heading) li.append(node('strong', heading, 'record-text'));
        li.append(node('div', item.detail ?? item.message ?? '', 'record-text'));
        if (item.path) li.append(node('code', item.path, 'source-path'));
        if (item.severity === 'BLOCKER') li.classList.add('finding', 'block');
    }
    function findings(element, rows) {
        element.replaceChildren(rows.length ? list(rows, findingRow, true) : empty('No saved findings.'));
        if (rows.length) element.append(rawJson(rows));
    }
    /**
     * @param {HTMLElement} element
     * @param {DecisionEvent[]} rows
     */
    function events(element, rows) {
        element.replaceChildren(rows.length ? list(rows, (li, item) => {
            li.append(node('strong', item.status || 'Decision'), node('div', item.time, 'muted'), node('div', item.reason, 'record-text'));
            if (item.content_sha256) li.append(node('span', 'Content SHA-256: ' + item.content_sha256, 'digest'));
        }, true) : empty('No recorded decisions.'));
        if (rows.length) element.append(rawJson(rows));
    }
    /**
     * @param {HTMLElement} element
     * @param {EvidenceInventory|null} evidence
     */
    function inventory(element, evidence) {
        element.replaceChildren();
        if (!evidence) { element.append(empty('No current evidence inventory.')); return; }
        const rows = evidence.sources || [];
        element.append(definition([['Profile', evidence.evidence_profile], ['Sources', rows.length], ['Missing sources', rows.filter(s => s.sha256 == null).length], ['Structural findings', evidence.findings?.length || 0]]));
        if (evidence.source_snapshot_sha256) element.append(node('span', 'Snapshot SHA-256: ' + evidence.source_snapshot_sha256, 'digest'));
        const paths = node('details'); paths.append(node('summary', `Available sources (${rows.length})`), list(rows, sourceRow, true));
        element.append(paths);
        if (evidence.findings?.length) element.append(node('h3', 'Evidence findings'), list(evidence.findings, findingRow, true));
        if (evidence.limitations?.length) element.append(node('h3', 'Limitations'), list(evidence.limitations, (li, item) => li.textContent = item));
        element.append(rawJson(evidence));
    }
    /**
     * @param {HTMLElement} element
     * @param {ProposalRecord|null} record
     */
    function proposal(element, record) {
        element.replaceChildren();
        if (!record) { element.append(empty('No current validated proposal.')); return; }
        const claims = record.agent_claims || {}, audit = record.audit || {};
        element.append(definition([['Audit', audit.status], ['Run', record.run_id]]));
        if (claims.reason) element.append(node('h3', 'Agent reason'), node('p', claims.reason, 'record-text'));
        if (claims.metadata) element.append(node('h3', 'Proposal metadata'), definition(Object.entries(claims.metadata)));
        if (audit.findings?.length) element.append(node('h3', 'Independent audit findings'), list(audit.findings, findingRow, true));
        if (audit.limitations?.length) element.append(node('h3', 'Audit limitations'), list(audit.limitations, (li, item) => li.textContent = item));
        element.append(rawJson(record));
    }
    /**
     * @param {HTMLElement} element
     * @param {AgentAttemptRecord|null} attempt
     */
    function agentAttempt(element, attempt) {
        element.replaceChildren();
        if (!attempt) { element.append(empty('No recorded agent attempt in recent Review Manager manifests.')); return; }
        const status = attempt.outcome || attempt.state;
        element.append(definition([['Outcome', status], ['Execution', attempt.state],
            ['Run', attempt.run_id], ['Finished', attempt.finished_at]]));
        if (attempt.reason) element.append(node('p', attempt.reason, 'record-text'));
        if (attempt.outcome === 'NO_CHANGES' && attempt.state === 'SUCCEEDED') {
            element.append(empty('The agent reported that no changes were needed. No new patch was generated.'));
        }
        if (attempt.agent_reason) element.append(node('h3', 'Agent-declared reason'), node('p', attempt.agent_reason, 'record-text'));
        if (attempt.inspected_sources?.length) {
            const details = node('details');
            details.append(node('summary', `Declared inspected sources (${attempt.inspected_sources.length})`),
                list(attempt.inspected_sources, (li, path) => li.textContent = path));
            if (attempt.evidence?.length) details.append(list(attempt.evidence, (li, claim) => {
                li.append(node('code', claim.path, 'source-path'), node('div', claim.detail, 'record-text'));
            }, true));
            element.append(details);
        }
        if (attempt.can_iterate) element.append(empty('Iteration sends the rejection diagnostic to one new model turn. A compatible checkpoint is reused when available; otherwise a fresh session is used.'));
    }
    return {runStatus, heartbeat, updateLog, availability, sources, findings, events, inventory, proposal, agentAttempt};
})();