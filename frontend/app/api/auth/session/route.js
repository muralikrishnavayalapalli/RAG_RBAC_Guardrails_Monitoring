import { NextResponse } from "next/server";
import { clearSession, readSession } from "../../../../lib/session";

export async function GET(request) {
  const session = readSession(request);
  if (!session) return clearSession(NextResponse.json({ authenticated: false }, { status: 401 }));
  return NextResponse.json({ authenticated: true, username: session.username, role: session.role });
}
