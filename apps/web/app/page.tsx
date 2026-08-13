"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";

type Task = { id: string; feature: string; phase: string; task: string; owner: string | null; estimate: number; actual: number; status: string; note: string | null };
type Finding = { code: string; severity: string; message: string; task_ids: string[]; suggestion?: string | null; line?: number | null; column?: string | null };
type WbsData = { project: { id: string; name: string }; config: { phases: string[]; statuses: string[] }; markdown: string; tasks: Task[]; lint: { valid: boolean; findings: Finding[]; task_count: number }; summary: { task_count: number; estimate_total: number; actual_total: number; remaining_total: number; completion_rate: number; by_feature: Record<string, number>; by_phase: Record<string, number>; by_owner: Record<string, number>; by_status: Record<string, number>; feature_phase_matrix: Record<string, Record<string, number>> }; git: { is_git_repo: boolean; status: string[]; diff: string; recent_commits: { hash: string; date: string; author: string; subject: string }[] } };
type Proposal = { id: string; summary: string; operations: { op: string; task?: Task; task_id?: string; changes?: Record<string, unknown> }[]; provider: string; model: string; request_id?: string | null };
type DryRun = { before_markdown: string; after_markdown: string; impact: { added: number; updated: number; deleted: number; estimate_delta: number; after_lint: { valid: boolean; findings: Finding[] } } };
type DiffLine = { kind: "context" | "add" | "remove"; text: string };

function formatNumber(value: number) { return Number.isInteger(value) ? String(value) : value.toFixed(1); }

function nextTaskId(tasks: Task[]) {
  const maxId = Math.max(0, ...tasks.map((task) => {
    const match = task.id.match(/^T-(\d+)$/);
    return match ? Number(match[1]) : 0;
  }));
  return `T-${String(maxId + 1).padStart(3, "0")}`;
}

function diffLines(before: string, after: string): DiffLine[] {
  const left = before.split("\n");
  const right = after.split("\n");
  let prefixLength = 0;
  while (prefixLength < left.length && prefixLength < right.length && left[prefixLength] === right[prefixLength]) prefixLength += 1;

  let leftEnd = left.length;
  let rightEnd = right.length;
  while (leftEnd > prefixLength && rightEnd > prefixLength && left[leftEnd - 1] === right[rightEnd - 1]) {
    leftEnd -= 1;
    rightEnd -= 1;
  }

  const result: DiffLine[] = [];
  result.push(...left.slice(0, prefixLength).map((text) => ({ kind: "context" as const, text: `  ${text}` })));

  const changed = [
    ...left.slice(prefixLength, leftEnd).map((text) => ({ kind: "remove" as const, text: `- ${text}` })),
    ...right.slice(prefixLength, rightEnd).map((text) => ({ kind: "add" as const, text: `+ ${text}` })),
  ];
  const maxChangedLines = 400;
  if (changed.length > maxChangedLines) {
    result.push(...changed.slice(0, maxChangedLines / 2));
    result.push({ kind: "context", text: `  … ${changed.length - maxChangedLines} changed lines omitted …` });
    result.push(...changed.slice(-(maxChangedLines / 2)));
  } else {
    result.push(...changed);
  }

  result.push(...left.slice(leftEnd).map((text) => ({ kind: "context" as const, text: `  ${text}` })));
  return result;
}

function isWbsTableHeader(line: string, separator: string | undefined) {
  if (!separator) return false;
  const headers = line.split("|").map((cell) => cell.trim().toLowerCase()).filter(Boolean);
  const separators = separator.split("|").map((cell) => cell.trim()).filter(Boolean);
  return headers.includes("id") && separators.length === headers.length && separators.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function serialize(markdown: string, tasks: Task[]) {
  const fields = ["id", "feature", "phase", "task", "owner", "estimate", "actual", "status", "note"] as const;
  const escape = (value: unknown) => String(value ?? "").replaceAll("\\", "\\\\").replaceAll("|", "\\|").replaceAll("\n", " ");
  const table = [
    `| ${fields.join(" | ")} |`,
    `| ${fields.map((field) => field === "estimate" || field === "actual" ? "---:" : "---").join(" | ")} |`,
    ...tasks.map((task) => `| ${fields.map((field) => escape(task[field])).join(" | ")} |`),
  ];
  const lines = markdown.split(/\r?\n/);
  const tableStart = lines.findIndex((line, index) => isWbsTableHeader(line, lines[index + 1]));
  if (tableStart === -1) return `${markdown}${markdown.endsWith("\n") ? "\n" : "\n\n"}${table.join("\n")}\n`;

  let tableEnd = tableStart + 2;
  while (tableEnd < lines.length && lines[tableEnd].trim() && lines[tableEnd].includes("|")) tableEnd += 1;
  const serialized = [...lines.slice(0, tableStart), ...table, ...lines.slice(tableEnd)].join("\n");
  return serialized.endsWith("\n") ? serialized : `${serialized}\n`;
}

export default function Home() {
  const [projects, setProjects] = useState<{ id: string; name: string }[]>([]);
  const [projectId, setProjectId] = useState("");
  const [data, setData] = useState<WbsData | null>(null);
  const [draft, setDraft] = useState<Task[]>([]);
  const [instruction, setInstruction] = useState("");
  const [prompt, setPrompt] = useState("Add password reset flow");
  const [review, setReview] = useState<{ findings: { type: string; severity: string; message: string; suggestion?: string | null; task_ids: string[] }[]; provider: string; model: string } | null>(null);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [dryRun, setDryRun] = useState<DryRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const request = useCallback(async (path: string, options?: RequestInit) => {
    const response = await fetch(`${API}${path}`, { headers: { "Content-Type": "application/json", ...(options?.headers || {}) }, ...options });
    if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body?.error?.message || body?.detail?.message || body?.detail || `Request failed (${response.status})`); }
    return response;
  }, []);

  const loadProjects = useCallback(async () => {
    const response = await request("/projects");
    const items = await response.json();
    setProjects(items);
    if (!projectId && items[0]) setProjectId(items[0].id);
  }, [projectId, request]);

  const loadWbs = useCallback(async (id: string) => {
    if (!id) return;
    setBusy(true); setError("");
    try { const response = await request(`/projects/${id}/wbs`); const body = await response.json(); setData(body); setDraft(body.tasks); setReview(null); setProposal(null); setDryRun(null); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to load project"); }
    finally { setBusy(false); }
  }, [request]);

  useEffect(() => { loadProjects().catch((cause) => setError(cause instanceof Error ? cause.message : "Unable to load projects")); }, [loadProjects]);
  useEffect(() => { if (projectId) loadWbs(projectId); }, [projectId, loadWbs]);

  const updateTask = (index: number, field: keyof Task, value: string | number) => setDraft((current) => current.map((task, i) => i === index ? { ...task, [field]: value } : task));
  const addTask = () => setDraft((current) => [...current, { id: nextTaskId(current), feature: "New feature", phase: data?.config.phases[0] || "requirement", task: "New task", owner: null, estimate: 1, actual: 0, status: "todo", note: null }]);
  const removeTask = (index: number) => setDraft((current) => current.filter((_, i) => i !== index));

  const save = async () => {
    if (!projectId) return;
    setBusy(true); setError(""); setMessage("");
    try { const response = await request(`/projects/${projectId}/wbs`, { method: "PUT", body: JSON.stringify({ markdown: serialize(data?.markdown ?? "", draft) }) }); const body = await response.json(); setData(body); setDraft(body.tasks); setMessage("WBS saved and revalidated"); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to save WBS"); }
    finally { setBusy(false); }
  };

  const runReview = async () => {
    if (!projectId) return;
    if (isDirty) { setError("Save or discard unsaved WBS changes before running an AI review"); return; }
    setBusy(true); setError("");
    try { const response = await request(`/projects/${projectId}/ai/review`, { method: "POST", body: JSON.stringify({ instruction: instruction || null }) }); setReview(await response.json()); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "AI review failed"); }
    finally { setBusy(false); }
  };

  const createProposal = async () => {
    if (!projectId || !prompt.trim()) return;
    if (isDirty) { setError("Save or discard unsaved WBS changes before generating a proposal"); return; }
    setBusy(true); setError(""); setDryRun(null);
    try { const response = await request(`/projects/${projectId}/ai/proposals`, { method: "POST", body: JSON.stringify({ prompt }) }); const body = await response.json(); setProposal(body); const dry = await request(`/projects/${projectId}/ai/proposals/${body.id}/dry-run`, { method: "POST" }); setDryRun(await dry.json()); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Proposal generation failed"); }
    finally { setBusy(false); }
  };

  const acceptProposal = async () => {
    if (!proposal || !projectId) return;
    if (isDirty) { setError("Save or discard unsaved WBS changes before accepting a proposal"); return; }
    setBusy(true); setError("");
    try { const response = await request(`/projects/${projectId}/ai/proposals/${proposal.id}/accept`, { method: "POST" }); const body = await response.json(); setData(body); setDraft(body.tasks); setMessage("Proposal accepted and WBS updated"); setProposal(null); setDryRun(null); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to accept proposal"); }
    finally { setBusy(false); }
  };

  const rejectProposal = async () => {
    if (!proposal || !projectId) return;
    setBusy(true); setError("");
    try {
      await request(`/projects/${projectId}/ai/proposals/${proposal.id}/reject`, { method: "POST" });
      setProposal(null); setDryRun(null); setMessage("Proposal rejected; WBS was not changed");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to reject proposal");
    } finally {
      setBusy(false);
    }
  };

  const phaseMax = useMemo(() => Math.max(...Object.values(data?.summary.by_phase || { none: 1 }), 1), [data]);
  const isDirty = useMemo(
    () => JSON.stringify(draft) !== JSON.stringify(data?.tasks ?? []),
    [data?.tasks, draft],
  );
  const confirmDiscardDraft = () => !isDirty || window.confirm("Unsaved WBS changes will be discarded. Continue?");

  if (!data) return <main className="shell"><header className="topbar"><div className="brand"><span className="brand-mark">W</span> AI-Native WBS Studio</div></header><div className="content"><p className="subtitle">{busy ? "Loading project…" : error || "No project found. Start the API and add a project."}</p></div></main>;

  return <main className="shell">
    <header className="topbar"><div className="brand"><span className="brand-mark">W</span> AI-Native WBS Studio</div><div className="topbar-actions"><a className="button" href={`${API}/projects/${projectId}/export?format=csv`}>Export CSV</a><a className="button" href={`${API}/projects/${projectId}/export?format=xlsx`}>Export XLSX</a></div></header>
    <div className="layout">
      <aside className="sidebar"><div className="side-label">Projects</div>{projects.map((project) => <button key={project.id} className={`project-link ${project.id === projectId ? "active" : ""}`} onClick={() => { if (project.id === projectId || confirmDiscardDraft()) setProjectId(project.id); }}><span className="project-dot" />{project.name}</button>)}</aside>
      <section className="content">
        <div className="page-heading"><div><h1>{data.project.name}</h1><p className="subtitle">AI proposes · humans approve · code validates</p></div><div className="actions"><button className="button" onClick={() => { if (confirmDiscardDraft()) loadWbs(projectId); }} disabled={busy}>Refresh</button><button className="button primary" onClick={save} disabled={busy}>Save WBS</button></div></div>
        {error && <div className="error-box">{error}</div>}{message && <p className="success">✓ {message}</p>}
        <div className="cards"><div className="card"><div className="card-label">Tasks</div><div className="card-value">{data.summary.task_count}</div><div className="card-note">one row, one task</div></div><div className="card"><div className="card-label">Estimate</div><div className="card-value">{formatNumber(data.summary.estimate_total)}h</div><div className="card-note">{formatNumber(data.summary.remaining_total)}h remaining</div></div><div className="card"><div className="card-label">Actual</div><div className="card-value">{formatNumber(data.summary.actual_total)}h</div><div className="card-note">derived from wbs.md</div></div><div className="card"><div className="card-label">Completion</div><div className="card-value">{Math.round(data.summary.completion_rate * 100)}%</div><div className="card-note">done estimate / total</div></div></div>
        <div className="panel"><div className="panel-header"><h2>WBS Editor</h2><div className="actions">{isDirty && <span className="subtitle">Unsaved changes</span>}<span className={data.lint.valid ? "success" : "error-box"} style={{ margin: 0, padding: "6px 9px" }}>{data.lint.valid ? "Lint passed" : `${data.lint.findings.filter((f) => f.severity === "error").length} errors`}</span><button className="button" onClick={addTask}>+ Add task</button></div></div><div className="table-wrap"><table><thead><tr>{["ID", "Feature", "Phase", "Task", "Owner", "Estimate", "Actual", "Status", "Note", ""].map((head) => <th key={head}>{head}</th>)}</tr></thead><tbody>{draft.map((task, index) => <tr key={`${task.id}-${index}`}><td><input value={task.id} onChange={(event) => updateTask(index, "id", event.target.value)} /></td><td><input value={task.feature} className="wide" onChange={(event) => updateTask(index, "feature", event.target.value)} /></td><td><select value={task.phase} onChange={(event) => updateTask(index, "phase", event.target.value)}>{data.config.phases.map((phase) => <option key={phase}>{phase}</option>)}</select></td><td><input value={task.task} className="wide" onChange={(event) => updateTask(index, "task", event.target.value)} /></td><td><input value={task.owner || ""} onChange={(event) => updateTask(index, "owner", event.target.value)} /></td><td><input type="number" min="0" step=".5" value={task.estimate} onChange={(event) => updateTask(index, "estimate", Number(event.target.value))} /></td><td><input type="number" min="0" step=".5" value={task.actual} onChange={(event) => updateTask(index, "actual", Number(event.target.value))} /></td><td><select value={task.status} onChange={(event) => updateTask(index, "status", event.target.value)}>{data.config.statuses.map((status) => <option key={status}>{status}</option>)}</select></td><td><input value={task.note || ""} className="wide" onChange={(event) => updateTask(index, "note", event.target.value)} /></td><td><button className="button ghost danger" onClick={() => removeTask(index)} aria-label={`Delete ${task.id}`}>×</button></td></tr>)}</tbody></table></div></div>
        <div className="split"><div><div className="panel"><div className="panel-header"><h2>Workload by Phase</h2></div><div className="mini-list">{Object.entries(data.summary.by_phase).map(([phase, hours]) => <div className="bar-row" key={phase}><span>{phase}</span><div className="bar-track"><div className="bar-fill" style={{ width: `${Math.max(3, hours / phaseMax * 100)}%` }} /></div><strong>{formatNumber(hours)}h</strong></div>)}</div></div><div className="panel matrix"><div className="panel-header"><h2>Feature × Phase</h2></div><table><thead><tr><th>Feature</th>{data.config.phases.map((phase) => <th key={phase}>{phase.slice(0, 5)}</th>)}</tr></thead><tbody>{Object.entries(data.summary.feature_phase_matrix).map(([feature, phases]) => <tr key={feature}><th>{feature}</th>{data.config.phases.map((phase) => <td key={phase}>{phases[phase] || 0}</td>)}</tr>)}</tbody></table></div></div>
        <div><div className="panel"><div className="panel-header"><h2>Deterministic Lint</h2><span className="subtitle">{data.lint.findings.length} findings</span></div>{data.lint.findings.length === 0 ? <div className="empty">No findings. The WBS is structurally clean.</div> : data.lint.findings.map((finding, index) => <div className="finding" key={`${finding.code}-${index}`}><span className={`finding-badge ${finding.severity}`} /><div><strong>{finding.code}</strong><p>{finding.message}{finding.line ? ` · line ${finding.line}` : ""}{finding.column ? ` · ${finding.column}` : ""}</p>{finding.suggestion && <p className="finding-suggestion">{finding.suggestion}</p>}</div></div>)}</div><div className="panel review"><div className="panel-header"><h2>AI Review</h2><span className="subtitle">{review ? `${review.provider} / ${review.model}` : "optional, non-blocking"}</span></div><textarea value={instruction} onChange={(event) => setInstruction(event.target.value)} placeholder="Optional review instruction, e.g. focus on release readiness" /><div className="actions" style={{ marginTop: 10 }}><button className="button primary" onClick={runReview} disabled={busy}>Run AI review</button></div>{review && <div>{review.findings.length === 0 ? <div className="empty">No additional AI findings.</div> : review.findings.map((finding, index) => <div className="finding" key={`${finding.type}-${index}`}><span className={`finding-badge ${finding.severity}`} /><div><strong>{finding.type}{finding.task_ids.length ? ` · ${finding.task_ids.join(", ")}` : ""}</strong><p>{finding.message}{finding.suggestion ? ` — ${finding.suggestion}` : ""}</p></div></div>)}</div>}</div></div></div>
        <div className="panel"><div className="panel-header"><h2>AI Patch Proposal</h2><span className="subtitle">Changes are never auto-saved</span></div><div className="actions"><input style={{ flex: 1, minWidth: 260, border: "1px solid var(--line)", borderRadius: 8, padding: "9px 11px" }} value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="e.g. Add password reset flow" /><button className="button primary" onClick={createProposal} disabled={busy || isDirty || !prompt.trim()}>Generate proposal</button></div>{proposal && <div className="proposal"><h3>{proposal.summary}</h3><p className="subtitle">{proposal.provider} / {proposal.model} · {proposal.operations.length} operations{proposal.request_id ? ` · ${proposal.request_id}` : ""}</p><ul className="proposal-list">{proposal.operations.map((operation, index) => <li key={index}><strong>{operation.op}</strong> {operation.task ? `${operation.task.id} · ${operation.task.phase} · ${operation.task.task}` : operation.task_id}{operation.changes && ` · ${Object.keys(operation.changes).join(", ")}`}</li>)}</ul>{dryRun && <><p className="subtitle" style={{ marginTop: 12 }}>Impact: +{dryRun.impact.added} added · ~{dryRun.impact.updated} updated · −{dryRun.impact.deleted} deleted · estimate {dryRun.impact.estimate_delta >= 0 ? "+" : ""}{dryRun.impact.estimate_delta}h · {dryRun.impact.after_lint.valid ? "Lint passes" : "Lint has blocking errors"}</p><div className="diff">{diffLines(dryRun.before_markdown, dryRun.after_markdown).map((line, index) => <div key={index} className={line.kind === "add" ? "diff-add" : line.kind === "remove" ? "diff-remove" : ""}>{line.text}</div>)}</div><div className="actions" style={{ marginTop: 12 }}><button className="button primary" onClick={acceptProposal} disabled={busy || isDirty || !dryRun.impact.after_lint.valid}>Accept & apply</button><button className="button" onClick={rejectProposal} disabled={busy}>Reject</button></div></>}</div>}</div>
        <div className="panel"><div className="panel-header"><h2>Git History</h2><span className="subtitle">{data.git.is_git_repo ? "working tree" : "not a Git repository"}</span></div>{data.git.diff ? <pre className="diff">{data.git.diff}</pre> : <div className="empty">No uncommitted WBS or project configuration diff.</div>}</div>
      </section>
    </div>
  </main>;
}
