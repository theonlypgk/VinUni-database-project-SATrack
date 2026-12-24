// Confirm before a destructive form is sent
document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !window.confirm(question)) event.preventDefault();
});

const COLORS = ["#1f6f78", "#d98e04", "#7a5195", "#c8553d", "#5b8c5a"];
const node = document.getElementById("chart-data");
const data = node ? JSON.parse(node.textContent) : {};

function draw(id, type, labels, datasets, options = {}) {
  const canvas = document.getElementById(id);
  if (canvas) new Chart(canvas, { type, data: { labels, datasets }, options: { maintainAspectRatio: false, animation: false, ...options } });
}

if (data.inquiries) {
  draw("chart-inquiries", "bar", data.inquiries.labels,
    data.inquiries.series.map((s, i) => ({ ...s, backgroundColor: COLORS[i % COLORS.length] })),
    { scales: { x: { stacked: true }, y: { stacked: true, title: { display: true, text: "Inquiries" } } } });
  draw("chart-conversion", "bar", data.conversion.labels,
    [{ label: "Enrolled (%)", data: data.conversion.values, backgroundColor: COLORS[0] }],
    { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { min: 0, title: { display: true, text: "Inquiries that enrolled (%)" } } } });
  draw("chart-growth", "line", data.growth.labels,
    [{ label: "All students so far", data: data.growth.total, borderColor: COLORS[0], pointRadius: 0 }],
    { plugins: { legend: { display: false } }, scales: { y: { min: 0, title: { display: true, text: "Students" } } } });
}
if (data.progress) {
  draw("chart-progress", "line", data.progress.labels,
    [{ label: "Error rate (%)", data: data.progress.values, borderColor: COLORS[0], backgroundColor: COLORS[0] }],
    { plugins: { legend: { display: false } }, scales: { y: { min: 0, max: 100, title: { display: true, text: "Error rate (%)" } } } });
}
