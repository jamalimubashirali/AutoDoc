import {
  Activity,
  CheckCircle,
  GitPullRequest,
  ShieldAlert,
} from "lucide-react";
import type { StatsData } from "../types";

export function StatsOverview({ stats }: { stats: StatsData | null }) {
  if (!stats)
    return <div className="animate-pulse h-24 bg-slate-800 rounded-xl" />;

  const items = [
    {
      title: "Agent Health",
      value: `${stats.health_score}%`,
      icon: <CheckCircle className="w-5 h-5 text-emerald-400" />,
      color: "border-emerald-500/20 bg-emerald-500/10",
    },
    {
      title: "Total PRs",
      value: stats.total_prs,
      icon: <GitPullRequest className="w-5 h-5 text-blue-400" />,
      color: "border-blue-500/20 bg-blue-500/10",
    },
    {
      title: "Confidence",
      value: `${(stats.avg_confidence * 100).toFixed(1)}%`,
      icon: <Activity className="w-5 h-5 text-purple-400" />,
      color: "border-purple-500/20 bg-purple-500/10",
    },
    {
      title: "Auto-Merge",
      value: `${stats.auto_merge_rate.toFixed(1)}%`,
      icon: <ShieldAlert className="w-5 h-5 text-amber-400" />,
      color: "border-amber-500/20 bg-amber-500/10",
    },
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
      {items.map((it, i) => (
        <div
          key={i}
          className="p-6 rounded-xl border border-slate-800 bg-slate-800/50 flex items-center justify-between"
        >
          <div>
            <p className="text-sm font-medium text-slate-400">{it.title}</p>
            <p className="text-3xl font-bold text-slate-100 mt-1">{it.value}</p>
          </div>
          <div className={`p-3 rounded-lg border ${it.color}`}>{it.icon}</div>
        </div>
      ))}
    </div>
  );
}
