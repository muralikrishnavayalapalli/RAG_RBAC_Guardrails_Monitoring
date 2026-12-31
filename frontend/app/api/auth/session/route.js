import { NextResponse } from "next/server";

export async function GET(request) {
  const raw = request.cookies.get("rag_session")?.value;

  if (!raw) {
    return NextResponse.json({ authenticated: false }, { status: 401 });
  }

  try {
    const session = JSON.parse(raw);
    if (!session.access_token || !session.username || !session.role) {
      throw new Error("Invalid session payload");
    }

    return NextResponse.json({
      authenticated: true,
      username: session.username,
      role: session.role,
    });
  } catch {
    const response = NextResponse.json({ authenticated: false }, { status: 401 });
    response.cookies.set("rag_session", "", { path: "/", maxAge: 0, httpOnly: true, sameSite: "lax" });
    return response;
  }
}
