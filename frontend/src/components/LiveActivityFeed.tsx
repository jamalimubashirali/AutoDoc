import { formatDistanceToNow } from "date-fns/formatDistanceToNow";
import {
  GitCommit,
  GitMerge,
  FileText,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import type { AuditEntry } from "../types";

export function LiveActivityFeed({ events }: { events: AuditEntry[] }) {
  if (events.length === 0) {
    return (
      <div className="p-6 text-center text-slate-500 bg-slate-800/20 rounded-xl border border-slate-800">
        Waiting for GitHub activity...
      </div>
    );
  }

  return (
    <div className="bg-slate-800/30 rounded-xl border border-slate-700/50 p-6 flex flex-col h-[500px]">
      <h3 className="text-lg font-semibold text-slate-100 flex items-center gap-2 mb-6">
        <ActivityIcon /> Live Activity Feed
      </h3>

      <div className="flex-1 overflow-y-auto pr-4 space-y-6 scrollbar-thin scrollbar-thumb-slate-700">
        {events.map((event, i) => (
          <div key={i} className="relative flex gap-4">
            <div className="absolute top-8 left-4 bottom-[-24px] w-px bg-slate-700 last:hidden" />
            <EventIcon event={event} />

            <div className="flex flex-col bg-slate-800/50 rounded-lg p-4 w-full border border-slate-700/50">
              <div className="flex justify-between items-start mb-2">
                <span className="text-sm font-medium text-slate-300">
                  {event.repo}
                </span>
                <span className="text-xs text-slate-500">
                  {formatDistanceToNow(new Date(event.timestamp), {
                    addSuffix: true,
                  })}
                </span>
              </div>

              <p className="text-slate-100 text-sm mb-3">
                {getEventDescription(event)}
              </p>

              {event.pr_url && (
                <div className="mt-2 text-sm bg-slate-900/50 p-2 rounded-md font-mono flex items-center gap-2 text-emerald-400">
                  <CheckCircle2 className="w-4 h-4" />
                  <a
                    href={event.pr_url}
                    target="_blank"
                    rel="noreferrer"
                    className="hover:underline"
                  >
                    PR #{event.pr_number} created
                  </a>
                </div>
              )}

              {event.error && (
                <div className="mt-2 text-sm bg-red-950/30 text-red-400 p-2 rounded-md flex items-start gap-2 border border-red-900/50">
                  <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span className="font-mono">{event.error}</span>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function ActivityIcon() {
  return (
    <span className="relative flex h-3 w-3">
      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
      <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500"></span>
    </span>
  );
}

function EventIcon({ event }: { event: AuditEntry }) {
  if (event.error) {
    return (
      <div className="w-8 h-8 rounded-full bg-red-500/10 flex items-center justify-center border border-red-500/20 z-10 shrink-0">
        <XCircle className="w-4 h-4 text-red-400" />
      </div>
    );
  }
  if (event.pr_url) {
    return (
      <div className="w-8 h-8 rounded-full bg-emerald-500/10 flex items-center justify-center border border-emerald-500/20 z-10 shrink-0">
        <GitMerge className="w-4 h-4 text-emerald-400" />
      </div>
    );
  }
  if (event.rewrites_count > 0) {
    return (
      <div className="w-8 h-8 rounded-full bg-blue-500/10 flex items-center justify-center border border-blue-500/20 z-10 shrink-0">
        <FileText className="w-4 h-4 text-blue-400" />
      </div>
    );
  }
  return (
    <div className="w-8 h-8 rounded-full bg-slate-700 flex items-center justify-center z-10 shrink-0">
      <GitCommit className="w-4 h-4 text-slate-400" />
    </div>
  );
}

function getEventDescription(event: AuditEntry): string {
  if (event.error) return "Pipeline failed to process push event";
  if (event.doc_impact === false)
    return `Indexed push ${event.sha.substring(0, 7)} (No documentation impact)`;
  if (event.rewrites_count > 0) {
    return `Updated ${event.rewrites_count} functions/classes with ${(event.avg_confidence * 100).toFixed(0)}% confidence`;
  }
  return `Processed push ${event.sha.substring(0, 7)} on branch ${event.branch}`;
}
