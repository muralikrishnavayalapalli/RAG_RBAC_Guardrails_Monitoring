"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { STATUS, audience, readUpload, uploadResult } from "../../lib/documents.mjs";
import { roleName } from "../../lib/roles.mjs";

const BUTTON = "rounded-lg border border-border bg-surface px-3 py-1.5 text-sm hover:bg-soft disabled:opacity-50";
const MAIN_BUTTON = "rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accentHover disabled:opacity-50";
const BADGES = {
  waiting: "bg-amber-50 text-amber-800",
  "not reviewed": "bg-slate-100 text-slate-700",
  verified: "bg-emerald-50 text-emerald-800",
  rejected: "bg-red-50 text-red-800",
};

function Badge({ status }) {
  const [label, help] = STATUS[status] || [status, ""];
  return <span title={help} className={`inline-block whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium ${BADGES[status] || ""}`}>{label}</span>;
}

export default function DocumentsPage() {
  const router = useRouter();
  const [session, setSession] = useState(null);
  const [data, setData] = useState(null);
  const [notice, setNotice] = useState(null); // { error, text }
  const [busy, setBusy] = useState("");
  const [file, setFile] = useState(null);
  const [company, setCompany] = useState(false);
  const [policy, setPolicy] = useState(false);
  const [replaces, setReplaces] = useState(null);
  const [opened, setOpened] = useState(null);
  const fileRef = useRef(null);
  const dialogRef = useRef(null);

  /** Returns the answer, or null after showing the error. */
  const call = useCallback(async (path, options) => {
    try {
      const response = await fetch(`/api/documents${path}`, { cache: "no-store", headers: { "Content-Type": "application/json" }, ...options });
      const body = await response.json().catch(() => ({}));
      if (response.status === 401) router.replace("/login");
      if (response.ok) return body;
      setNotice({ error: true, text: body.detail || "The request failed." });
    } catch {
      setNotice({ error: true, text: "The server cannot be reached. Please check your connection." });
    }
    return null;
  }, [router]);

  const load = useCallback(async () => {
    const body = await call("");
    if (body) setData(body);
  }, [call]);

  useEffect(() => {
    fetch("/api/auth/session", { cache: "no-store" })
      .then((response) => response.json())
      .then((identity) => {
        if (!identity.authenticated) return router.replace("/login");
        setSession(identity);
        return load();
      })
      .catch(() => router.replace("/login"));
  }, [load, router]);

  function resetForm() {
    setFile(null);
    setCompany(false);
    setPolicy(false);
    setReplaces(null);
    if (fileRef.current) fileRef.current.value = "";
  }

  async function upload(event) {
    event.preventDefault();
    setNotice(null);
    setBusy("upload");
    try {
      const content = await readUpload(file, data);
      const result = await call("", { method: "POST", body: JSON.stringify({ name: file.name, ...content, company, policy, replaces: replaces?.id || null }) });
      if (result) {
        setNotice(result.status === "waiting"
          ? { text: `“${result.name}” waits for the department owner. Reason: ${result.reasons.join("; ")}.` }
          : { text: `“${result.name}” is ready. Your team can ask about it in the chat. Open “Read” to see the text that the chat uses.` });
        resetForm();
        await load();
      }
    } catch (error) {
      setNotice({ error: true, text: error.message });
    }
    setBusy("");
  }

  async function change(document, path, options, message) {
    setNotice(null);
    setBusy(document.id);
    if (await call(path, options)) {
      setNotice({ text: message });
      dialogRef.current?.close();
      await load();
    }
    setBusy("");
  }

  const review = (document, approve) => change(
    document, `/${document.id}/review`, { method: "POST", body: JSON.stringify({ approve }) },
    approve ? `“${document.name}” is verified.` : `“${document.name}” is rejected. The chat does not use it.`,
  );

  function remove(document) {
    if (window.confirm(`Delete “${document.name}”? This cannot be undone.`)) {
      change(document, `/${document.id}`, { method: "DELETE" }, `“${document.name}” was deleted.`);
    }
  }

  function removeAllFrom(document) {
    if (window.confirm(`Delete ALL documents that ${document.uploaded_by} uploaded? This cannot be undone.`)) {
      change(document, `/by-user/${encodeURIComponent(document.uploaded_by)}`, { method: "DELETE" }, `All documents from ${document.uploaded_by} were deleted.`);
    }
  }

  async function open(document) {
    setNotice(null);
    const body = await call(`/${document.id}`);
    if (body) {
      setOpened(body);
      dialogRef.current?.showModal();
    }
  }

  if (!session || !data) {
    return <main className="flex min-h-screen items-center justify-center text-sm text-muted">{notice?.text || "Loading documents…"}</main>;
  }

  const toReview = data.documents.filter((item) => item.can_review && item.status === "waiting");

  return (
    <main className="mx-auto min-h-screen max-w-5xl px-4 py-8">
      <button type="button" onClick={() => router.push("/chat")} className={BUTTON}>Back to chat</button>
      <h1 className="mt-5 text-2xl font-semibold">Documents</h1>
      <p className="mt-1 text-sm text-muted">
        {data.is_admin ? "You see all uploads and can delete them. The departments check the content." : `Uploads of the ${roleName(session.role)} team and of the whole company.`}
        {data.deleted_after_minutes && ` This is a demo: uploads are deleted after ${data.deleted_after_minutes} minutes.`}
      </p>

      {notice && (
        <p role={notice.error ? "alert" : "status"} className={`mt-5 rounded-lg border p-3 text-sm ${notice.error ? "border-error text-error" : "border-border bg-soft"}`}>{notice.text}</p>
      )}

      {data.can_upload && (
        <form onSubmit={upload} className="mt-6 rounded-xl border border-border p-4">
          <h2 className="font-semibold">{replaces ? `New version of “${replaces.name}”` : "Add a document"}</h2>
          <label htmlFor="file" className="mt-3 block text-sm">PDF, Word (.docx), .md or .txt, up to {Math.floor(data.max_file_bytes / 1024 / 1024)} MB and {data.max_characters.toLocaleString("en-US")} characters of text</label>
          <input ref={fileRef} id="file" type="file" accept=".pdf,.docx,.md,.txt" required onChange={(event) => setFile(event.target.files?.[0] || null)}
            className="mt-1 block w-full text-sm file:mr-3 file:rounded-lg file:border file:border-solid file:border-border file:bg-surface file:px-3 file:py-1.5" />
          <div className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-sm">
            {session.role !== "general" && (
              <label className="flex items-center gap-2"><input type="checkbox" checked={company} onChange={(event) => setCompany(event.target.checked)} /> Show it to the whole company</label>
            )}
            <label className="flex items-center gap-2"><input type="checkbox" checked={policy} onChange={(event) => setPolicy(event.target.checked)} /> It is an official policy</label>
          </div>
          <p className="mt-3 text-sm text-muted">{uploadResult({ company, policy, general: session.role === "general" })}</p>
          <div className="mt-4 flex gap-2">
            <button type="submit" disabled={!file || Boolean(busy)} className={MAIN_BUTTON}>{busy === "upload" ? "Checking and adding…" : "Upload"}</button>
            {replaces && <button type="button" onClick={resetForm} className={BUTTON}>Cancel</button>}
          </div>
        </form>
      )}

      {toReview.length > 0 && (
        <section className="mt-6 rounded-xl border border-amber-300 p-4">
          <h2 className="font-semibold">Waiting for you ({toReview.length})</h2>
          <ul className="mt-2 divide-y divide-border">
            {toReview.map((item) => (
              <li key={item.id} className="flex flex-wrap items-start justify-between gap-3 py-3 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="break-words font-medium">{item.name}</p>
                  <p className="text-muted">From {item.uploaded_by}, for: {audience(item)}</p>
                  <ul className="mt-1 list-disc pl-5">{item.reasons.map((reason) => <li key={reason} className="break-words">{reason}</li>)}</ul>
                </div>
                <button type="button" onClick={() => open(item)} className={BUTTON}>Read and decide</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mt-6 overflow-x-auto rounded-xl border border-border">
        {data.documents.length ? (
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="bg-sidebar text-xs text-muted">
              <tr>{["Document", "Visible to", "Status", "Uploaded by", "Date", ""].map((name) => <th key={name} scope="col" className="px-4 py-3 font-medium">{name || <span className="sr-only">Actions</span>}</th>)}</tr>
            </thead>
            <tbody>
              {data.documents.map((item) => (
                <tr key={item.id} className="border-t border-border align-top">
                  <td className="max-w-xs break-words px-4 py-3">{item.name}{item.version > 1 && <span className="text-muted"> (version {item.version})</span>}{item.policy && <span className="block text-xs text-muted">Policy</span>}</td>
                  <td className="whitespace-nowrap px-4 py-3">{audience(item)}</td>
                  <td className="px-4 py-3"><Badge status={item.status} /></td>
                  <td className="px-4 py-3">{item.uploaded_by}</td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums">{new Date(item.uploaded_at).toLocaleDateString()}</td>
                  <td className="px-4 py-2">
                    <div className="flex justify-end gap-2">
                      <button type="button" onClick={() => open(item)} className={BUTTON}>Read</button>
                      {item.can_replace && <button type="button" onClick={() => { setReplaces(item); setNotice(null); window.scrollTo(0, 0); }} className={`${BUTTON} whitespace-nowrap`}>New version</button>}
                      {item.can_delete && <button type="button" disabled={Boolean(busy)} onClick={() => remove(item)} className={`${BUTTON} text-error`}>Delete</button>}
                      {item.can_delete && <button type="button" disabled={Boolean(busy)} onClick={() => removeAllFrom(item)} className={`${BUTTON} whitespace-nowrap text-error`}>Delete all from {item.uploaded_by}</button>}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="p-4 text-sm text-muted">No uploads yet.{data.can_upload && " Add the first document above."}</p>}
      </section>

      <dialog ref={dialogRef} onClose={() => setOpened(null)} className="w-full max-w-2xl rounded-xl p-0 backdrop:bg-black/30">
        {opened && (
          <div className="p-5">
            <div className="flex items-start justify-between gap-3">
              <h2 className="break-words font-semibold">{opened.name}</h2>
              <Badge status={opened.status} />
            </div>
            <p className="mt-1 text-sm text-muted">From {opened.uploaded_by}, visible to: {audience(opened)}{opened.reviewed_by && `, reviewed by ${opened.reviewed_by}`}</p>
            {opened.reasons.length > 0 && <p className="mt-2 break-words text-sm">Please check: {opened.reasons.join("; ")}</p>}
            <pre className="mt-3 max-h-[50vh] overflow-auto whitespace-pre-wrap break-words rounded-lg bg-sidebar p-3 font-sans text-sm leading-6">{opened.text}</pre>
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <button type="button" onClick={() => dialogRef.current?.close()} className={BUTTON}>Close</button>
              {opened.can_review && <button type="button" disabled={Boolean(busy)} onClick={() => review(opened, false)} className={`${BUTTON} text-error`}>Reject</button>}
              {opened.can_review && opened.status !== "verified" && <button type="button" disabled={Boolean(busy)} onClick={() => review(opened, true)} className={MAIN_BUTTON}>The facts are right, approve</button>}
            </div>
          </div>
        )}
      </dialog>
    </main>
  );
}
