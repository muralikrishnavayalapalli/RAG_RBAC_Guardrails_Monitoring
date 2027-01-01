import { passJson } from "../../../../lib/session";

export const GET = (request) => passJson(request, "/api/v1/audit/summary");
