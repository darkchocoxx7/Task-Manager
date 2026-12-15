"use client";

import { Button } from "@/components/button";
import { Modal } from "@/components/modal";
import { useWorkspace } from "../workspace-context";
import { useAuth } from "@/features/auth/auth-context";
import { useState } from "react";

function formatBytes(bytes: number): string {
  return `${bytes.toLocaleString()} bytes`;
}

function stateLabel(state: string): string {
  if (state === "conflict") return "Database conflict";
  if (state === "ambiguous") return "Verification required";
  if (state === "oversized") return "Import limit reached";
  if (state === "invalid") return "Legacy data needs attention";
  return "Legacy workspace detected";
}

function issueList(issues: { code: string; field?: string; message: string }[]) {
  if (issues.length === 0) return null;
  return <ul className="mt-4 space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">{issues.map((issue, index) => <li key={`${issue.code}-${issue.field ?? "workspace"}-${index}`}>{issue.field ? <strong>{issue.field}: </strong> : null}{issue.message}</li>)}</ul>;
}

export function WorkspaceMigrationPrompt() {
  const { migration } = useWorkspace();
  const { user } = useAuth();
  const { state, inspection, isPanelOpen, message, markerWarning, importResult } = migration;
  const [confirmed, setConfirmed] = useState(false);
  const hasBanner = !isPanelOpen && ["ready", "empty", "invalid", "oversized", "failed", "conflict", "ambiguous"].includes(state);
  const isBusy = state === "importing" || state === "verifying";
  const canImport = state === "ready" && Boolean(inspection?.payload) && confirmed;

  return <>
    {hasBanner && (
      <div className="mx-auto mb-6 flex max-w-7xl flex-col gap-4 rounded-2xl border border-brand-200 bg-brand-50 px-4 py-4 text-sm text-brand-950 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="font-semibold">{stateLabel(state)}</p>
          <p className="mt-1 leading-5">{state === "empty" ? "An empty V2 browser workspace is available, but there is nothing to import." : state === "ready" ? `${inspection?.projectCount ?? 0} projects and ${inspection?.taskCount ?? 0} tasks are ready for explicit import.` : message}</p>
        </div>
        <div className="flex shrink-0 gap-2">
          <Button type="button" variant="secondary" onClick={migration.open}>Review migration</Button>
          <Button type="button" variant="ghost" onClick={migration.dismiss}>Dismiss</Button>
        </div>
      </div>
    )}

    {isPanelOpen && inspection && (
      <Modal title="Migrate V2 workspace" description="Review the browser backup before sending anything to PostgreSQL." onClose={isBusy ? () => undefined : migration.dismiss}>
        <div className="space-y-4 text-sm leading-6 text-slate-600">
          {state === "verified" ? (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-900">
              <p className="font-semibold">Migration verified</p>
              <p className="mt-1">{message}</p>
              {importResult && <p className="mt-2 text-xs">Database result: {importResult.result}; {importResult.project_count} projects, {importResult.task_count} tasks.</p>}
              {markerWarning && <p className="mt-2 text-xs text-amber-800">{markerWarning}</p>}
            </div>
          ) : (
            <>
              <p>{inspection.kind === "unavailable" ? "The browser did not allow access to LocalStorage. The original data was not changed." : inspection.kind === "empty" ? "An empty V2 workspace was found. No import request is necessary." : `The existing V2 browser workspace contains ${inspection.projectCount} projects and ${inspection.taskCount} tasks.`}</p>
              <p className="rounded-xl border border-slate-200 bg-slate-50 p-4"><span className="font-semibold text-slate-800">Destination account:</span> {user?.email ?? "the authenticated account"}. This browser backup may belong to another person who used this browser. Review it before confirming.</p>
              {inspection.payload && <p className="text-xs text-slate-500">Serialized payload size: {formatBytes(inspection.serializedBytes)}. The original LocalStorage value will be retained as a backup.</p>}
              {issueList(migration.issues)}
              {state === "ready" && <><p className="rounded-xl border border-slate-200 bg-slate-50 p-4">Import is atomic and the backend remains authoritative. Legacy identifiers are source references only; the server creates new project and task IDs. After the response, the complete database workspace will be read back and checked before migration is marked verified.</p><label className="flex items-start gap-3 rounded-xl border border-brand-200 bg-brand-50 p-4 text-sm text-brand-950"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} className="mt-1 h-4 w-4 rounded border-brand-300 text-brand-700 focus:ring-brand-600" /> <span>I reviewed this backup and confirm that it may be imported into the authenticated account shown above.</span></label></>}
              {(state === "importing" || state === "verifying") && <p className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-blue-900" role="status" aria-live="polite">{message}</p>}
              {(state === "failed" || state === "conflict" || state === "ambiguous" || state === "oversized") && <p className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-900" role="alert">{message}</p>}
            </>
          )}

          <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:justify-end">
            {state === "ready" && <Button type="button" onClick={() => void migration.importWorkspace()} loading={isBusy} loadingLabel="Importing..." disabled={!canImport}>Import workspace</Button>}
            {(state === "failed" || state === "conflict") && <Button type="button" variant="secondary" onClick={() => { setConfirmed(false); migration.open(); }}>Review and retry</Button>}
            {state === "ambiguous" && <Button type="button" variant="secondary" onClick={() => void migration.verifyImport()} loading={isBusy}>Check current workspace</Button>}
            <Button type="button" variant="ghost" onClick={migration.dismiss} disabled={isBusy}>{state === "verified" ? "Done" : "Keep original data"}</Button>
          </div>
        </div>
      </Modal>
    )}
  </>;
}
