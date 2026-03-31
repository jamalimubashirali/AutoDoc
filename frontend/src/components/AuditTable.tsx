import { format } from "date-fns/format";
import { GitPullRequest, ExternalLink, XCircle } from "lucide-react";
import type { AuditEntry } from "../types";

export function AuditTable({ entries }: { entries: AuditEntry[] }) {
  if (entries.length === 0) {
    return (
      <div className="text-center text-slate-500 py-8">
        No audit logs available.
      </div>
    );
  }

  return (
    <div className="bg-slate-800/30 rounded-xl border border-slate-700/50 overflow-hidden">
      <div className="p-6 border-b border-slate-700/50 flex justify-between items-center">
        <h3 className="text-lg font-semibold text-slate-100">
          Recent Documentation Updates
        </h3>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-slate-800/80 text-xs uppercase text-slate-400 font-semibold tracking-wider">
              <th className="p-4 border-b border-slate-700">Time</th>
              <th className="p-4 border-b border-slate-700">Commit</th>
              <th className="p-4 border-b border-slate-700">Updates</th>
              <th className="p-4 border-b border-slate-700">Confidence</th>
              <th className="p-4 border-b border-slate-700">PR Status</th>
            </tr>
          </thead>
          <tbody className="text-sm divide-y divide-slate-800">
            {entries.map((entry, idx) => (
              <tr key={idx} className="hover:bg-slate-800/50 transition-colors">
                <td className="p-4 text-slate-300">
                  {format(new Date(entry.timestamp), "MMM d, HH:mm:ss")}
                </td>
                <td className="p-4 font-mono text-xs text-emerald-400">
                  {entry.sha.substring(0, 7)}
                </td>
                <td className="p-4 text-slate-300">
                  {entry.rewrites_count > 0 ? (
                    <span className="px-2 py-1 bg-blue-500/10 text-blue-400 rounded-md border border-blue-500/20">
                      {entry.rewrites_count} symbols
                    </span>
                  ) : (
                    <span className="text-slate-500">-</span>
                  )}
                </td>
                <td className="p-4">
                  {entry.avg_confidence > 0 ? (
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-2 bg-slate-700 rounded-full overflow-hidden">
                        <div
                          className={`h-full ${entry.avg_confidence >= 0.85 ? "bg-emerald-500" : "bg-amber-500"}`}
                          style={{ width: `${entry.avg_confidence * 100}%` }}
                        />
                      </div>
                      <span className="text-slate-400 text-xs">
                        {(entry.avg_confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                  ) : (
                    <span className="text-slate-500">-</span>
                  )}
                </td>
                <td className="p-4">
                  {entry.error ? (
                    <span className="flex items-center gap-1 text-red-400">
                      <XCircle className="w-4 h-4" /> Failed
                    </span>
                  ) : entry.pr_url ? (
                    <a
                      href={entry.pr_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-md transition-colors border border-slate-700"
                    >
                      <GitPullRequest className="w-3.5 h-3.5" />#
                      {entry.pr_number}
                      <ExternalLink className="w-3 h-3 text-slate-500 ml-1" />
                    </a>
                  ) : entry.doc_impact === false ? (
                    <span className="text-slate-500">No impact</span>
                  ) : (
                    <span className="text-slate-500">Processing...</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
