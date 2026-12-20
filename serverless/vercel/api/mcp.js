// Vercel Edge Function — wraps the same handler as the Cloudflare Worker.
// Deploy: cd serverless/vercel && npx vercel --prod   (무료 Hobby 플랜, 로그인 필요)
import { handleRequest } from '../../../mcp/worker/worker.js';

export const config = { runtime: 'edge' };

export default function handler(request) {
  return handleRequest(request, process.env);
}
