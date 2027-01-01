const NAMES = { hr: "HR" };

/** "hr" -> "HR", "finance" -> "Finance" */
export function roleName(role) {
  const name = String(role || "").toLowerCase();
  return NAMES[name] || name.charAt(0).toUpperCase() + name.slice(1);
}

/** The public accounts of the demo company. They exist only if the API runs in demo or development mode. */
export const DEMO_ACCOUNTS = [
  { role: "hr", username: "bob", password: "hr123" },
  { role: "finance", username: "alice", password: "finance123" },
  { role: "engineering", username: "david", password: "engineering123" },
  { role: "marketing", username: "charlie", password: "marketing123" },
  { role: "general", username: "eve", password: "general123" },
  { role: "admin", username: "sagar", password: "admin123" },
];

/** They review the documents of their department. */
export const DEMO_OWNERS = [
  { role: "hr", username: "hana", password: "hrowner123" },
  { role: "finance", username: "farah", password: "financeowner123" },
  { role: "engineering", username: "esha", password: "engineeringowner123" },
  { role: "marketing", username: "mira", password: "marketingowner123" },
  { role: "general", username: "gita", password: "generalowner123" },
];
