const activityNames = ["Negative", "Low", "Medium", "High"];
const statusElement = document.getElementById("deviceStatus");
const timeFormat = { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" };

const chart = new Chart(document.getElementById("telemetryChart"), {
  type: "line",
  data: {
    labels: [],
    datasets: [
      { label: "Heart rate", data: [], borderColor: "#60a5fa", tension: 0.2, pointRadius: 0, yAxisID: "y" },
      { label: "SpO2", data: [], borderColor: "#34d399", tension: 0.2, pointRadius: 0, yAxisID: "yPercent" },
      { label: "Activity", data: [], borderColor: "#fbbf24", stepped: true, pointRadius: 0, yAxisID: "yActivity" }
    ]
  },
  options: {
    responsive: true,
    interaction: { mode: "index", intersect: false },
    scales: {
      x: { ticks: { color: "#91a3ba" }, grid: { color: "#1a2c40" } },
      y: { position: "left", min: 0, ticks: { color: "#91a3ba" }, grid: { color: "#1a2c40" } },
      yPercent: { position: "right", min: 0, max: 100, ticks: { color: "#91a3ba" }, grid: { drawOnChartArea: false } },
      yActivity: {
        position: "right",
        min: 0,
        max: 3,
        offset: true,
        grid: { drawOnChartArea: false },
        ticks: {
          stepSize: 1,
          color: "#91a3ba",
          callback: value => activityNames[value] ?? value
        }
      }
    },
    plugins: { legend: { labels: { color: "#dce8f7" } } }
  }
});

function formatValue(value, fallback = "--") {
  return value === null || value === undefined ? fallback : value;
}

function updateReading(payload) {
  const reading = payload?.reading;
  const status = payload?.status;
  if (reading) {
    document.getElementById("heartRate").textContent =
      Number.isFinite(reading.heart_rate) ? Math.round(reading.heart_rate) : "--";
    document.getElementById("spo2").textContent = formatValue(reading.spo2);
    document.getElementById("battery").textContent =
      reading.battery_percent === null ? "--" : `${Math.round(reading.battery_percent)}%`;
    document.getElementById("batteryDetails").textContent =
      reading.battery_voltage === null ? "-- V" : `${reading.battery_voltage.toFixed(2)} V`;
    document.getElementById("activity").textContent =
      Number.isInteger(reading.activity) ? activityNames[reading.activity] || "Unknown" : "Unknown";
    document.getElementById("activityLabel").textContent =
      Number.isInteger(reading.activity) ? `Level ${reading.activity}` : "No activity data";
    document.getElementById("lastReading").textContent =
      `Last reading: ${new Date(reading.received_at).toLocaleString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        ...timeFormat
      })}`;
  }

  const connected = status?.ble_connected === true;
  statusElement.textContent = connected ? "Device connected" : "Device offline";
  statusElement.className = `status ${connected ? "status-online" : "status-offline"}`;
}

async function loadHistory() {
  const seconds = Number(document.getElementById("rangeSelect").value);
  const end = new Date();
  const start = new Date(end.getTime() - seconds * 1000);
  const response = await fetch(
    `/api/readings?start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(end.toISOString())}&limit=10000`
  );
  const result = await response.json();
  const items = result.items || [];
  chart.data.labels = items.map(item => new Date(item.received_at).toLocaleTimeString(undefined, timeFormat));
  chart.data.datasets[0].data = items.map(item => item.heart_rate);
  chart.data.datasets[1].data = items.map(item => item.spo2);
  chart.data.datasets[2].data = items.map(item => item.activity);
  chart.update("none");
}

const camera = document.getElementById("camera");
if (camera) {
  const hlsUrl = camera.dataset.hlsUrl;
  if (window.Hls && Hls.isSupported()) {
    const hls = new Hls();
    hls.loadSource(hlsUrl);
    hls.attachMedia(camera);
  } else if (camera.canPlayType("application/vnd.apple.mpegurl")) {
    camera.src = hlsUrl;
  }
}

document.getElementById("rangeSelect").addEventListener("change", loadHistory);

const events = new EventSource("/api/events");
events.onmessage = event => updateReading(JSON.parse(event.data));
events.onerror = () => {
  statusElement.textContent = "Dashboard disconnected";
  statusElement.className = "status status-offline";
};

loadHistory();
setInterval(loadHistory, 30_000);
