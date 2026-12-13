import { useEffect, useState } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

interface SystemStats {
  healthy: boolean;
  platform?: string;
  cpu?: {
    usage_percent: number;
    frequency_mhz: number;
    cores_physical?: number;
    cores_logical?: number;
  };
  memory?: {
    used_gb: number;
    total_gb: number;
    usage_percent: number;
  };
  disk?: {
    used_gb: number;
    total_gb: number;
    usage_percent: number;
  };
  gpu?: {
    name: string;
    load: number;
    memory_used: number;
    memory_total: number;
    temperature: number;
  };
  error?: string;
}

export default function SystemStatus() {
  const [systemStats, setSystemStats] = useState<SystemStats | null>(null);
  const api = useZeusApi();

  useEffect(() => {
    let mounted = true;
    let interval: ReturnType<typeof setInterval>;

    async function fetchStats() {
      try {
        const data = await api.getSystemStats();
        if (!mounted) return;
        setSystemStats(data);
      } catch (err) {
        if (!mounted) return;
        console.error(err);
      }
    }

    fetchStats();
    interval = setInterval(fetchStats, 3000);

    return () => {
      mounted = false;
      if (interval) clearInterval(interval);
    };
  }, [api]);

  return (
    <div className="system-status">
      <div className="system-status-header">
        <h3>System status</h3>
        <span className={`health-indicator ${systemStats?.healthy ? 'healthy' : 'unhealthy'}`}>
          {systemStats?.healthy ? '● HEALTHY' : '● DEGRADED'}
        </span>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon cpu">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="4" y="4" width="16" height="16" rx="2" />
              <path d="M9 9h6v6H9z" />
              <path d="M9 15h6" />
            </svg>
          </div>
          <div className="stat-info">
            <span className="stat-label">PROCESSOR</span>
            <span className="stat-value">
              {systemStats?.cpu ? `${systemStats.cpu.usage_percent.toFixed(1)}%` : '—'}
            </span>
          </div>
          <div className="stat-detail">
            {systemStats?.cpu && systemStats.cpu.frequency_mhz > 0 && (
              <span>{systemStats.cpu.frequency_mhz.toFixed(0)} MHz</span>
            )}
            {systemStats?.cpu && systemStats.cpu.cores_logical && (
              <span>{systemStats.cpu.cores_logical} cores</span>
            )}
          </div>
          <div className="stat-bar">
            <div
              className="stat-bar-fill"
              style={{ width: `${systemStats?.cpu?.usage_percent || 0}%` }}
            />
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon memory">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83" />
            </svg>
          </div>
          <div className="stat-info">
            <span className="stat-label">MEMORY</span>
            <span className="stat-value">
              {systemStats?.memory ? `${systemStats.memory.usage_percent.toFixed(1)}%` : '—'}
            </span>
          </div>
          <div className="stat-detail">
            {systemStats?.memory && (
              <>
                <span>{systemStats.memory.used_gb.toFixed(1)} / {systemStats.memory.total_gb.toFixed(1)} GB</span>
              </>
            )}
          </div>
          <div className="stat-bar">
            <div
              className="stat-bar-fill"
              style={{ width: `${systemStats?.memory?.usage_percent || 0}%` }}
            />
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon disk">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="22" y1="12" x2="2" y2="12" />
              <path d="M5.45 5.11L2 12l3.45 6.89M22 12l-3.45 6.89M2 12h20" />
            </svg>
          </div>
          <div className="stat-info">
            <span className="stat-label">STORAGE</span>
            <span className="stat-value">
              {systemStats?.disk ? `${systemStats.disk.usage_percent.toFixed(1)}%` : '—'}
            </span>
          </div>
          <div className="stat-detail">
            {systemStats?.disk && (
              <span>{systemStats.disk.used_gb.toFixed(1)} / {systemStats.disk.total_gb.toFixed(1)} GB</span>
            )}
          </div>
          <div className="stat-bar">
            <div
              className="stat-bar-fill"
              style={{ width: `${systemStats?.disk?.usage_percent || 0}%` }}
            />
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon gpu">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="2" y="3" width="20" height="14" rx="2" />
              <path d="M6 17h12M12 11v6" />
            </svg>
          </div>
          <div className="stat-info">
            <span className="stat-label">GPU</span>
            <span className="stat-value">
              {systemStats?.gpu && systemStats.gpu.load !== undefined ? `${systemStats.gpu.load.toFixed(1)}%` : 'N/A'}
            </span>
          </div>
          <div className="stat-detail">
            {systemStats?.gpu && systemStats.gpu.load !== undefined && (
              <>
                <span>{systemStats.gpu.name}</span>
                <span>{systemStats.gpu.memory_used} / {systemStats.gpu.memory_total} MB</span>
                {systemStats.gpu.temperature && <span>{systemStats.gpu.temperature}°C</span>}
              </>
            )}
          </div>
          <div className="stat-bar">
            <div
              className="stat-bar-fill"
              style={{ width: `${systemStats?.gpu?.load || 0}%` }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
