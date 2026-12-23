import React, { useState } from 'react';
import { Check, Copy, Play, Terminal } from 'lucide-react';
import { api, getApiBase, getStoredToken } from '../services/api';

const REQUIRED_TOOLS = [
  { name: 'search_restaurants', desc: 'Search & filter restaurants by cuisine, city, price, spice, rating, ETA & user safety profile.' },
  { name: 'get_menu', desc: 'Fetch a restaurant menu (e.g., R001) annotated with per-user safety eligibility and ETA.' },
  { name: 'add_to_cart', desc: 'Add a dish (e.g., D0001) to cart with backend diet, allergen & open-restaurant checks.' },
  { name: 'view_cart', desc: 'Inspect authenticated user cart, totals, deterministic ETA & safety warnings.' },
  { name: 'preview_order', desc: 'Validate constraints and issue a single-use snapshot-bound confirmation_id.' },
  { name: 'place_order', desc: 'Atomically consume confirmation_id and place order (requires extra flag if > ₹2,000).' },
  { name: 'track_order', desc: 'Track order lifecycle status, events, and remaining ETA.' },
  { name: 'cancel_order', desc: 'Cancel an eligible order belonging to the authenticated user.' },
];

export const McpInspectorView: React.FC = () => {
  const token = getStoredToken() || '';
  const mcpUrl = `${getApiBase()}/mcp`;

  const [copied, setCopied] = useState<string | null>(null);
  const [selectedTool, setSelectedTool] = useState('get_menu');
  const [argsJson, setArgsJson] = useState('{"restaurant_id": "R001"}');
  const [output, setOutput] = useState<string>('');
  const [running, setRunning] = useState(false);

  const copyText = (key: string, value: string) => {
    navigator.clipboard.writeText(value);
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };

  const runTool = async () => {
    setRunning(true);
    try {
      const parsed = argsJson.trim() ? JSON.parse(argsJson) : {};
      const res = await api.callMcpRaw('tools/call', {
        name: selectedTool,
        arguments: parsed,
      });
      setOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      setOutput(err instanceof Error ? err.message : 'Invalid JSON or call failed');
    } finally {
      setRunning(false);
    }
  };

  const listTools = async () => {
    setRunning(true);
    try {
      const res = await api.callMcpRaw('tools/list', {});
      setOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      setOutput(err instanceof Error ? err.message : 'Failed');
    } finally {
      setRunning(false);
    }
  };

  const clientConfig = JSON.stringify(
    {
      mcpServers: {
        'twiggy-genie': {
          url: mcpUrl,
          transport: 'streamable-http',
          headers: {
            Authorization: `Bearer ${token.slice(0, 24)}...`,
          },
        },
      },
    },
    null,
    2
  );

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-5xl mx-auto space-y-5">
        <div className="rounded-2xl bg-[#14151A] text-white p-6">
          <div className="flex items-center gap-2 text-[#FF8A5C] text-xs font-semibold uppercase tracking-wider">
            <Terminal className="h-4 w-4" />
            Authenticated Remote MCP Server · Streamable HTTP
          </div>
          <h2 className="font-display text-2xl font-bold mt-1.5">Connect any MCP-compatible assistant</h2>
          <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="rounded-xl bg-white/10 p-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="text-[10px] text-white/60 uppercase">MCP Endpoint</div>
                <code className="text-xs text-white truncate block">{mcpUrl}</code>
              </div>
              <button
                type="button"
                onClick={() => copyText('url', mcpUrl)}
                className="p-2 rounded-lg bg-white/10 hover:bg-white/20 cursor-pointer shrink-0"
              >
                {copied === 'url' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              </button>
            </div>

            <div className="rounded-xl bg-white/10 p-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="text-[10px] text-white/60 uppercase">Your Bearer Token</div>
                <code className="text-xs text-white truncate block">{token}</code>
              </div>
              <button
                type="button"
                onClick={() => copyText('tok', token)}
                className="p-2 rounded-lg bg-white/10 hover:bg-white/20 cursor-pointer shrink-0"
              >
                {copied === 'tok' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* 8 tools list */}
          <div className="lg:col-span-5 rounded-2xl bg-white border border-[#E7E9EE] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-sm">8 Registered MCP Tools</h3>
              <button
                type="button"
                onClick={listTools}
                className="text-[11px] font-semibold text-[#FF5A1F] hover:underline cursor-pointer"
              >
                Run tools/list
              </button>
            </div>
            <div className="space-y-2">
              {REQUIRED_TOOLS.map((t) => (
                <button
                  key={t.name}
                  type="button"
                  onClick={() => {
                    setSelectedTool(t.name);
                    if (t.name === 'get_menu') setArgsJson('{"restaurant_id": "R001"}');
                    else if (t.name === 'search_restaurants') setArgsJson('{"max_price": 300, "limit": 5}');
                    else if (t.name === 'add_to_cart') setArgsJson('{"dish_id": "D0001", "quantity": 1}');
                    else if (t.name === 'view_cart') setArgsJson('{}');
                    else if (t.name === 'preview_order') setArgsJson('{}');
                    else if (t.name === 'place_order') setArgsJson('{"confirmation_id": "cfm_..."}');
                    else if (t.name === 'track_order') setArgsJson('{"order_id": "ORD-..."}');
                    else if (t.name === 'cancel_order') setArgsJson('{"order_id": "ORD-...", "reason": "Test"}');
                  }}
                  className={`w-full text-left rounded-xl border p-2.5 transition cursor-pointer ${
                    selectedTool === t.name
                      ? 'border-[#FF5A1F] bg-[#FFF2EC]/50'
                      : 'border-[#ECEEF2] hover:border-[#D0D5DF]'
                  }`}
                >
                  <code className="text-xs font-bold text-[#14151A]">{t.name}</code>
                  <p className="text-[11px] text-[#646978] mt-0.5">{t.desc}</p>
                </button>
              ))}
            </div>
          </div>

          {/* Live caller */}
          <div className="lg:col-span-7 space-y-5">
            <div className="rounded-2xl bg-white border border-[#E7E9EE] p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-display font-bold text-sm">Live JSON-RPC Tool Call</h3>
                <code className="text-xs text-[#E04610] bg-[#FFF2EC] px-2 py-0.5 rounded">{selectedTool}</code>
              </div>
              <textarea
                value={argsJson}
                onChange={(e) => setArgsJson(e.target.value)}
                rows={4}
                className="w-full rounded-xl border border-[#DCE0E8] font-mono text-xs p-3 outline-none focus:border-[#FF5A1F]"
              />
              <button
                type="button"
                onClick={runTool}
                disabled={running}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#FF5A1F] hover:bg-[#E04610] text-white px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-60"
              >
                <Play className="h-3.5 w-3.5" />
                {running ? 'Executing...' : 'Send POST /mcp'}
              </button>
              {output && (
                <pre className="rounded-xl bg-[#14151A] text-emerald-300 text-[11px] p-4 overflow-x-auto max-h-[300px]">
                  {output}
                </pre>
              )}
            </div>

            <div className="rounded-2xl bg-white border border-[#E7E9EE] p-5">
              <div className="text-xs font-bold text-[#14151A] mb-2">MCP Client Config Snippet</div>
              <pre className="rounded-xl bg-[#F5F7FA] border border-[#E7E9EE] text-[11px] p-3 overflow-x-auto text-[#374151]">
                {clientConfig}
              </pre>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
