import { useRouter } from "next/navigation";
import { titleOf } from "../../lib/chat-history.mjs";
import { roleName } from "../../lib/roles.mjs";
import Icon from "../Icon";

const ITEM = "w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-soft";

export default function Sidebar({ session, chats, currentId, open, onNew, onSelect, onDelete, onClose, onLogout }) {
  const router = useRouter();
  const pages = [["/documents", "Documents"], ...(session.role === "admin" ? [["/admin/audit", "Audit"], ["/admin/traces", "Request traces"]] : [])];
  return (
    <>
      {open && <button type="button" aria-label="Close menu" onClick={onClose} className="fixed inset-0 z-40 bg-black/30 md:hidden" />}
      <aside aria-label="Chats and pages" className={`fixed inset-y-0 left-0 z-50 w-64 shrink-0 flex-col border-r border-border bg-sidebar p-3 md:sticky md:top-0 md:flex md:h-screen ${open ? "flex" : "hidden"}`}>
        <div className="flex items-center justify-between py-1 pl-3">
          <p className="text-lg font-bold tracking-tight"><span className="bg-marker px-1">Knowledge</span> Desk</p>
          <button type="button" onClick={onClose} aria-label="Close menu" className="rounded-md p-2 hover:bg-soft md:hidden"><Icon name="close" /></button>
        </div>
        <button type="button" onClick={onNew} className="mt-3 flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-sm font-semibold hover:border-accent"><Icon name="plus" size={16} />New chat</button>

        <nav aria-label="Your chats" className="-mx-1 mt-4 min-h-0 flex-1 overflow-y-auto px-1">
          <ul className="space-y-0.5">
            {chats.filter((chat) => chat.messages.length).map((chat) => (
              <li key={chat.id} className={`group flex items-center rounded-lg ${chat.id === currentId ? "bg-soft" : "hover:bg-soft"}`}>
                <button type="button" onClick={() => onSelect(chat.id)} aria-current={chat.id === currentId} title={titleOf(chat)} className="min-w-0 flex-1 truncate px-3 py-2 text-left text-sm">{titleOf(chat)}</button>
                <button type="button" onClick={() => onDelete(chat.id)} aria-label={`Delete the chat “${titleOf(chat)}”`} className="mr-1 rounded p-1.5 text-muted hover:text-error focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100"><Icon name="close" size={14} /></button>
              </li>
            ))}
          </ul>
          <p className="px-3 pt-3 text-xs leading-5 text-muted">Chats stay in this browser tab only. They are deleted when you sign out.</p>
        </nav>

        <nav aria-label="Pages" className="border-t border-border pt-2">
          {pages.map(([path, name]) => <button key={path} type="button" onClick={() => router.push(path)} className={ITEM}>{name}</button>)}
        </nav>
        <div className="mt-2 flex items-center justify-between border-t border-border pl-3 pt-3">
          <p className="min-w-0 text-sm leading-tight"><span className="block truncate font-semibold">{session.username}</span><span className="text-xs text-muted">{roleName(session.role)}</span></p>
          <button type="button" onClick={onLogout} className="rounded-lg px-3 py-2 text-sm text-muted hover:bg-soft">Sign out</button>
        </div>
      </aside>
    </>
  );
}
