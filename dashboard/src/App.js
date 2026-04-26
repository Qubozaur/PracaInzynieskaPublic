import { useEffect, useState } from "react";
import axios from "axios";
import { Bar } from "react-chartjs-2";
import { Chart, CategoryScale, LinearScale, BarElement, Tooltip } from "chart.js";
Chart.register(CategoryScale, LinearScale, BarElement, Tooltip);

export default function App() {
  const [data, setData] = useState(null);
  const [repos, setRepos] = useState([]);
  const [selectedRepo, setSelectedRepo] = useState("all");
  const [lastUpdated, setLastUpdated] = useState(null);

  useEffect(() => {
    axios.get("/api/dashboard/repos").then(r => setRepos(r.data.repos));
  }, []);

  useEffect(() => {
    const fetchData = () => {
      const url = selectedRepo === "all"
        ? "/api/dashboard/today"
        : `/api/dashboard/today?repo=${selectedRepo}`;
      axios.get(url).then(r => {
        setData(r.data);
        setLastUpdated(new Date().toLocaleTimeString("pl-PL"));
      });
    };
    fetchData();
    const interval = setInterval(fetchData, 30_000);
    return () => clearInterval(interval);
  }, [selectedRepo]);

  if (!data) return <p style={{ padding: 24 }}>Ładowanie...</p>;

  const hourlyChart = {
    labels: data.hourly.map(h => `${h.hour}:00`),
    datasets: [{
      label: "Pushe",
      data: data.hourly.map(h => h.count),
      backgroundColor: "#378ADD",
      borderRadius: 4,
    }]
  };

  return (
    <div style={{ fontFamily: "sans-serif", padding: 24, maxWidth: 900, margin: "0 auto" }}>

      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
        <h1 style={{ fontSize: 22, fontWeight: 500, margin: 0 }}>Code review dashboard</h1>
        <select
          value={selectedRepo}
          onChange={e => setSelectedRepo(e.target.value)}
          style={{ fontSize: 13, padding: "4px 10px", borderRadius: 8, border: "1px solid #ddd" }}
        >
          <option value="all">Wszystkie repo</option>
          {repos.map(r => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>
      </div>
      {lastUpdated && (
        <p style={{ fontSize: 12, color: "#888", marginBottom: 24 }}>
          Ostatnia aktualizacja: {lastUpdated}
        </p>
      )}

      {/* Metryki */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12, marginBottom: 24 }}>
        {[
          { label: "Pushe dziś",      value: data.summary.pushes },
          { label: "Issues",          value: data.summary.issues },
          { label: "Pull requesty",   value: data.summary.pull_requests },
          { label: "Pliki zmienione", value: data.summary.files_changed },
        ].map(m => (
          <div key={m.label} style={{ background: "#f5f5f5", borderRadius: 8, padding: 16 }}>
            <div style={{ fontSize: 12, color: "#888", marginBottom: 6 }}>{m.label}</div>
            <div style={{ fontSize: 24, fontWeight: 500 }}>{m.value}</div>
          </div>
        ))}
      </div>

      {/* Wykres */}
      <div style={{ background: "#fff", border: "1px solid #eee", borderRadius: 12, padding: 20, marginBottom: 16 }}>
        <div style={{ fontSize: 12, color: "#888", marginBottom: 16 }}>AKTYWNOŚĆ W CIĄGU DNIA</div>
        <div style={{ height: 200 }}>
          <Bar data={hourlyChart} options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }} />
        </div>
      </div>

      {/* Autorzy */}
      <div style={{ background: "#fff", border: "1px solid #eee", borderRadius: 12, padding: 20 }}>
        <div style={{ fontSize: 12, color: "#888", marginBottom: 16 }}>AKTYWNOŚĆ AUTORÓW</div>
        {data.authors.length === 0 && (
          <p style={{ fontSize: 13, color: "#888" }}>Brak danych</p>
        )}
        {data.authors.map(a => (
          <div key={a.author} style={{ display: "flex", justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid #f0f0f0", fontSize: 14 }}>
            <span style={{ fontWeight: 500 }}>{a.author}</span>
            <span style={{ color: "#888" }}>{a.pushes} pushów · {a.files_changed} plików</span>
          </div>
        ))}
      </div>

    </div>
  );
}