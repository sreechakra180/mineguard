/**
 * MineGuard Dashboard — Live JavaScript
 * WebSocket client, Chart.js timeseries, D3 heatmap, alert system
 */

const GATEWAY_IP = 'localhost';
const host = (typeof location !== 'undefined' && location.hostname && location.hostname.length > 0 && location.hostname !== '127.0.0.1') ? location.hostname : GATEWAY_IP;
const WS_URL = `ws://${host}:8080/ws/dashboard`;
const API_BASE = `http://${host}:8080/api`;

// ── State ─────────────────────────────────────────────────────────────────────
const state = {
  ws: null,
  connected: false,
  nodes: {},               // node_id → node data
  chartData: {},           // node_id → { timestamps, metrics }
  activeMetric: 'anomaly_score',
  alertCount: 0,
  heatmapData: null,
  pingInterval: null,
  statsInterval: null,
  evalInterval: null,
  demoInterval: null,
  gatewayLat: null,
  gatewayLng: null,
  geoWatchId: null,
};

// ── DOM refs ──────────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);
const els = {
  serverStatus: $('server-status'),
  statusLabel:  $('status-label'),
  statusDot:    $('server-status') ? $('server-status').querySelector('.status-dot') : null,
  nodeCount:    $('node-count'),
  serverTime:   $('server-time'),
  nodeGrid:     $('node-grid'),
  activeNodes:  $('active-nodes-badge'),
  alertList:    $('alert-list'),
  alertCount:   $('alert-count'),
  nlpContent:   $('nlp-content'),
  nlpInput:     $('nlp-input'),
  nlpSubmit:    $('nlp-submit'),
  globalRisk:   $('global-risk-badge'),
  evalContent:  $('eval-content'),
  reloadEval:   $('reload-eval'),
  statsWindows: $('stat-windows'),
  statsAlerts:  $('stat-alerts'),
  statsAnom:    $('stat-anomalous'),
  toast:        $('alert-toast'),
  toastTitle:   $('toast-title'),
  toastMsg:     $('toast-msg'),
  toastClose:   $('toast-close'),
};

// ── Chart.js setup ────────────────────────────────────────────────────────────
const CHART_COLORS = ['#00d4ff', '#7c3aed', '#10b981', '#f59e0b', '#f43f5e', '#64ffda'];
let timeseriesChart = null;

function initChart() {
  const ctx = document.getElementById('timeseries-chart').getContext('2d');
  timeseriesChart = new Chart(ctx, {
    type: 'line',
    data: { labels: [], datasets: [] },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 300 },
      scales: {
        x: {
          ticks: { color: '#4a6080', font: { family: 'JetBrains Mono', size: 10 }, maxTicksLimit: 8 },
          grid: { color: 'rgba(0,212,255,0.05)' },
        },
        y: {
          ticks: { color: '#4a6080', font: { family: 'JetBrains Mono', size: 10 } },
          grid: { color: 'rgba(0,212,255,0.05)' },
          beginAtZero: true,
        },
      },
      plugins: {
        legend: {
          labels: { color: '#8fa8c8', font: { family: 'Inter', size: 11 }, boxWidth: 12 },
        },
        tooltip: {
          backgroundColor: 'rgba(8,14,26,0.95)',
          borderColor: 'rgba(0,212,255,0.3)',
          borderWidth: 1,
          titleColor: '#00d4ff',
          bodyColor: '#8fa8c8',
        },
      },
    },
  });
}

function updateChart() {
  if (!timeseriesChart) return;
  const metric = state.activeMetric;
  const datasets = [];
  let labels = [];

  Object.entries(state.chartData).forEach(([nodeId, data], i) => {
    const hist = data[metric] || [];
    if (hist.length === 0) return;
    labels = data.timestamps.slice(-30).map(ts => new Date(ts).toLocaleTimeString('en', { hour12: false }));
    datasets.push({
      label: nodeId,
      data: hist.slice(-30),
      borderColor: CHART_COLORS[i % CHART_COLORS.length],
      backgroundColor: 'transparent',
      borderWidth: 2,
      pointRadius: 2,
      tension: 0.4,
    });
  });

  timeseriesChart.data.labels = labels;
  timeseriesChart.data.datasets = datasets;
  timeseriesChart.update('active');
}

// Chart tab switching
document.querySelectorAll('.tab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    state.activeMetric = tab.dataset.metric;
    updateChart();
  });
});

// ── D3 Heatmap ────────────────────────────────────────────────────────────────
function renderHeatmap(heatmapPayload, nodesPayload) {
  const container = document.getElementById('heatmap-container');
  const svg = d3.select('#heatmap-svg');
  svg.selectAll('*').remove();

  if (!heatmapPayload || !heatmapPayload.grid || heatmapPayload.grid.length === 0) {
    svg.append('text')
      .attr('x', '50%').attr('y', '50%')
      .attr('text-anchor', 'middle').attr('dominant-baseline', 'middle')
      .attr('fill', '#4a6080').attr('font-size', '12px')
      .text('Waiting for sensor data…');
    return;
  }

  const W = container.clientWidth - 32;
  const H = container.clientHeight - 32;
  svg.attr('viewBox', `0 0 ${W} ${H}`);

  const grid = heatmapPayload.grid;
  const rows = grid.length;
  const cols = grid[0].length;
  const cellW = W / cols;
  const cellH = H / rows;

  // Color scale: green → amber → red
  const colorScale = d3.scaleLinear()
    .domain([0, 0.25, 0.5, 0.75, 1.0])
    .range(['#10b981', '#10b981', '#f59e0b', '#f97316', '#f43f5e'])
    .clamp(true);

  grid.forEach((row, j) => {
    row.forEach((val, i) => {
      svg.append('rect')
        .attr('x', i * cellW).attr('y', j * cellH)
        .attr('width', cellW).attr('height', cellH)
        .attr('fill', colorScale(val))
        .attr('opacity', 0.7);
    });
  });

  // Node markers
  if (nodesPayload) {
    const xLabels = heatmapPayload.x_labels;
    const yLabels = heatmapPayload.y_labels;
    const xMin = xLabels[0], xMax = xLabels[xLabels.length - 1];
    const yMin = yLabels[0], yMax = yLabels[yLabels.length - 1];

    Object.entries(nodesPayload).forEach(([nid, n]) => {
      const px = ((n.x - xMin) / (xMax - xMin + 0.001)) * W;
      const py = ((n.y - yMin) / (yMax - yMin + 0.001)) * H;
      const riskColor = { NORMAL: '#10b981', WATCH: '#f59e0b', ELEVATED: '#f97316', HIGH: '#f43f5e' }[n.risk] || '#10b981';

      svg.append('circle')
        .attr('cx', px).attr('cy', py).attr('r', 12)
        .attr('fill', 'rgba(4,8,16,0.85)')
        .attr('stroke', riskColor).attr('stroke-width', 2);

      svg.append('text')
        .attr('x', px).attr('y', py + 1)
        .attr('text-anchor', 'middle').attr('dominant-baseline', 'middle')
        .attr('fill', riskColor).attr('font-size', '8px').attr('font-weight', '700')
        .attr('font-family', 'JetBrains Mono')
        .text(nid.replace('MG-', ''));
    });
  }
}

// ── Node Card rendering ───────────────────────────────────────────────────────────────
function renderNodeGrid() {
  const nodes = Object.values(state.nodes);

  // Update connected-count badge
  const badge = document.getElementById('connected-count');
  if (badge) {
    const liveCount = nodes.filter(n => n.status === 'active').length;
    badge.textContent = `${liveCount} connected`;
    badge.style.color = liveCount > 0 ? '#00d4ff' : 'var(--text-muted)';
  }

  if (nodes.length === 0) {
    if (els.nodeGrid) els.nodeGrid.innerHTML = '<div class="node-empty" style="text-align:center;padding:20px 10px;color:var(--text-muted);font-size:0.65rem;">No field units connected yet.<br/>Scan the QR code above to deploy sensor nodes.</div>';
    if (els.activeNodes) els.activeNodes.textContent = '0 active';
    if (els.nodeCount) els.nodeCount.textContent = '0 nodes';
    return;
  }

  const activeCount = nodes.filter(n => n.status === 'active').length;
  els.activeNodes.textContent = `${activeCount} active`;
  els.nodeCount.textContent = `${nodes.length} node${nodes.length !== 1 ? 's' : ''}`;

  els.nodeGrid.innerHTML = nodes.map(n => {
    const risk = n.risk_level || 'NORMAL';
    const score = (n.anomaly_score || 0) * 100;
    const fillColor = { NORMAL: 'linear-gradient(90deg,#10b981,#00d4ff)', WATCH: 'linear-gradient(90deg,#f59e0b,#f97316)', ELEVATED: 'linear-gradient(90deg,#f97316,#f43f5e)', HIGH: 'linear-gradient(90deg,#f43f5e,#be123c)' }[risk] || '';
    const statusIcon = n.status === 'active' ? '🟢' : '🔴';
    const battIcon = n.battery > 50 ? '🔋' : n.battery > 20 ? '🪫' : '⚡';

    return `
    <div class="node-card risk-${risk.toLowerCase()}" onclick="selectNode('${n.node_id}')" id="card-${n.node_id}">
      <div class="node-card-header">
        <span class="node-id">${n.node_id}</span>
        <span class="node-risk-chip chip-${risk}">${risk}</span>
      </div>
      <div class="node-metrics">
        <div class="node-metric">
          <span class="metric-label">Status</span>
          <span class="metric-value">${statusIcon} ${n.platform || '?'}</span>
        </div>
        <div class="node-metric">
          <span class="metric-label">Battery</span>
          <span class="metric-value">${battIcon} ${Math.round(n.battery || 0)}%</span>
        </div>
        <div class="node-metric">
          <span class="metric-label">Zone</span>
          <span class="metric-value">${n.zone || '?'}</span>
        </div>
        <div class="node-metric">
          <span class="metric-label">Score</span>
          <span class="metric-value">${(n.anomaly_score || 0).toFixed(3)}</span>
        </div>
      </div>
      <div class="node-anomaly-bar">
        <div class="node-anomaly-fill" style="width:${score}%;background:${fillColor}"></div>
      </div>
    </div>`;
  }).join('');
}

function selectNode(nodeId) {
  // Highlight selection and filter chart
  document.querySelectorAll('.node-card').forEach(c => c.style.outline = '');
  const card = document.getElementById(`card-${nodeId}`);
  if (card) card.style.outline = '2px solid rgba(0,212,255,0.5)';
}

// ── Alert rendering ────────────────────────────────────────────────────────────
function addAlert(alert) {
  state.alertCount++;
  els.alertCount.textContent = state.alertCount;

  // Remove empty state
  const empty = els.alertList.querySelector('.alert-empty');
  if (empty) empty.remove();

  const time = new Date(alert.timestamp || Date.now()).toLocaleTimeString('en', { hour12: false });
  const level = alert.risk_level || 'WATCH';
  const isProximity = alert.event_type === 'PROXIMITY_CONTACT';
  const isSubsidence = alert.event_type === 'PROGRESSIVE' && alert.forced;
  const div = document.createElement('div');
  if (isProximity) {
    div.innerHTML = `
      <div class="alert-header">
        <span class="alert-level-tag" style="color:#a855f7">📡 PROXIMITY</span>
        <span style="font-size:0.7rem;color:var(--text-muted)">${alert.source_node} ↔ ${alert.contact_node || '?'}</span>
        <span class="alert-time">${time}</span>
      </div>
      <div class="alert-text">${alert.explanation || 'Proximity contact detected'} (${alert.distance_m ?? '?'} m)</div>
    `;
  } else if (isSubsidence) {
    div.innerHTML = `
      <div class="alert-header">
        <span class="alert-level-tag" style="color:#f43f5e">🌊 SUBSIDENCE</span>
        <span style="font-size:0.7rem;color:var(--text-muted)">${alert.source_node || '?'}</span>
        <span class="alert-time">${time}</span>
      </div>
      <div class="alert-text">FORCED CRITICAL — Progressive ground subsidence detected. Immediate evacuation protocol.</div>
    `;
  } else {
    div.innerHTML = `
      <div class="alert-header">
        <span class="alert-level-tag" style="color:var(--risk-${level.toLowerCase()})">${level}</span>
        <span style="font-size:0.7rem;color:var(--text-muted)">${alert.source_node || '?'}</span>
        <span class="alert-time">${time}</span>
      </div>
      <div class="alert-text">${alert.explanation || alert.event_type || 'Anomaly detected'}</div>
    `;
  }
  els.alertList.prepend(div);

  // Keep max 20 items
  while (els.alertList.children.length > 20) {
    els.alertList.lastElementChild.remove();
  }
}


function showToast(alert) {
  const level = alert.risk_level || 'WATCH';
  const isProximity = alert.event_type === 'PROXIMITY_CONTACT';
  // Show proximity alerts at WATCH level, otherwise filter out NORMAL
  if (level === 'NORMAL' && !isProximity) return;
  if (isProximity) {
    els.toastTitle.textContent = `📡 PROXIMITY CONTACT — ${alert.source_node} ↔ ${alert.contact_node || '?'}`;
    els.toastMsg.textContent = `Distance: ${alert.distance_m ?? '?'} m — Maintain safe working distance.`;
  } else {
    els.toastTitle.textContent = `${level} RISK — ${alert.source_node}`;
    els.toastMsg.textContent = (alert.explanation || '').substring(0, 120) + '…';
  }
  els.toast.className = 'alert-toast visible';
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => { els.toast.className = 'alert-toast'; }, 8000);
}

els.toastClose.addEventListener('click', () => { els.toast.className = 'alert-toast'; });

// ── NLP Panel ─────────────────────────────────────────────────────────────────
function updateNlpPanel(explanation, riskLevel) {
  if (!explanation) return;
  els.nlpContent.innerHTML = `<p class="nlp-text fadeIn">${explanation}</p>`;

  const badge = els.globalRisk;
  badge.textContent = riskLevel || 'NORMAL';
  badge.className = `risk-badge ${riskLevel || 'NORMAL'}`;
}

els.nlpSubmit.addEventListener('click', async () => {
  const q = els.nlpInput.value.trim();
  if (!q) return;
  els.nlpContent.innerHTML = '<p class="nlp-placeholder">Thinking…</p>';
  try {
    const res = await fetch(`${API_BASE}/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q }),
    });
    const data = await res.json();
    els.nlpContent.innerHTML = `<p class="nlp-text fadeIn">${data.answer}</p>`;
  } catch (e) {
    els.nlpContent.innerHTML = `<p class="nlp-placeholder">Could not reach server.</p>`;
  }
});

els.nlpInput.addEventListener('keydown', e => { if (e.key === 'Enter') els.nlpSubmit.click(); });

// ── Evaluation panel ───────────────────────────────────────────────────────────
async function loadEvaluation() {
  try {
    const res = await fetch(`${API_BASE}/evaluation/latest`);
    const data = await res.json();
    if (data.message) {
      els.evalContent.innerHTML = `<div class="eval-empty">${data.message}</div>`;
      return;
    }
    const s = data.summary || {};
    const gt = data.ground_truth || {};
    els.evalContent.innerHTML = `
      <div class="eval-row">
        <span class="eval-label">GT Event</span>
        <span class="eval-value">${s.ground_truth_event || '?'}</span>
      </div>
      <div class="eval-row">
        <span class="eval-label">AI Event</span>
        <span class="eval-value ${s.event_match ? 'eval-match' : 'eval-miss'}">${s.ai_predicted_event || '?'} ${s.event_match ? '✓' : '✗'}</span>
      </div>
      <div class="eval-row">
        <span class="eval-label">GT Severity</span>
        <span class="eval-value">${s.ground_truth_severity || '?'}</span>
      </div>
      <div class="eval-row">
        <span class="eval-label">AI Severity</span>
        <span class="eval-value ${s.severity_match ? 'eval-match' : 'eval-miss'}">${s.ai_predicted_severity || '?'} ${s.severity_match ? '✓' : '✗'}</span>
      </div>
      <div class="eval-row">
        <span class="eval-label">Peak Score</span>
        <span class="eval-value">${s.peak_anomaly_score ?? '—'}</span>
      </div>
      <div class="eval-row">
        <span class="eval-label">Predictions</span>
        <span class="eval-value">${s.prediction_count ?? 0}</span>
      </div>
    `;
  } catch { /* server not ready yet */ }
}

els.reloadEval.addEventListener('click', loadEvaluation);

// ── Stats ─────────────────────────────────────────────────────────────────────
async function loadStats() {
  try {
    const res = await fetch(`${API_BASE}/stats`);
    const d = await res.json();
    els.statsWindows.textContent = d.total_windows_received ?? '—';
    els.statsAlerts.textContent  = d.total_alerts_fired ?? '—';
    els.statsAnom.textContent    = d.anomalous_windows ?? '—';
  } catch { /* server not ready */ }
}

// ── Clock ─────────────────────────────────────────────────────────────────────
function startClock() {
  setInterval(() => {
    els.serverTime.textContent = new Date().toLocaleTimeString('en', { hour12: false });
  }, 1000);
}

// ── WebSocket ─────────────────────────────────────────────────────────────────
function connect() {
  try {
    const ws = new WebSocket(WS_URL);
    state.ws = ws;

    ws.onopen = () => {
      state.connected = true;
      if (els.statusDot) els.statusDot.className = 'status-dot connected';
      if (els.statusLabel) els.statusLabel.textContent = 'Connected (8080)';
      console.log('[MineGuard] WebSocket connected to', WS_URL);

      // Stop demo mode if running
      if (state.demoInterval) {
        clearInterval(state.demoInterval);
        state.demoInterval = null;
      }

      // Ping every 15s
      state.pingInterval = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'ping' }));
          if (state.gatewayLat != null) {
            ws.send(JSON.stringify({ type: 'gateway_location', lat: state.gatewayLat, lng: state.gatewayLng }));
          }
        }
      }, 15000);
    };

    ws.onmessage = ({ data }) => {
      try {
        const msg = JSON.parse(data);
        handleMessage(msg);
      } catch (e) {
        console.warn('[WS] parse error', e);
      }
    };

    ws.onclose = () => {
      state.connected = false;
      if (els.statusDot) els.statusDot.className = 'status-dot connecting';
      if (els.statusLabel) els.statusLabel.textContent = 'Standalone / Reconnecting…';
      clearInterval(state.pingInterval);
      ensureDemoTelemetry();
      setTimeout(connect, 4000);
    };

    ws.onerror = (e) => {
      console.warn('[WS] connection error on port 8080:', e);
      ensureDemoTelemetry();
    };
  } catch (err) {
    console.warn('[WS] constructor error:', err);
    ensureDemoTelemetry();
    setTimeout(connect, 5000);
  }
}

function ensureDemoTelemetry() {
  // Demo mode is DISABLED — show a real waiting state instead.
  // The dashboard only populates when real phones connect via WebSocket.
  if (state.connected) return;
  if (Object.keys(state.nodes).length === 0) {
    renderNodeGrid(); // will show the "no nodes" empty state
  }
}

function handleMessage(msg) {
  switch (msg.type) {

    case 'node_state_snapshot':
      msg.nodes.forEach(n => { state.nodes[n.node_id] = n; });
      renderNodeGrid();
      break;

    case 'node_connected':
    case 'node_update': {
      const n = msg.node || {};
      if (n.node_id) state.nodes[n.node_id] = n;

      // Flash red on forced subsidence
      if (msg.forced_subsidence) {
        const card = document.getElementById(`card-${n.node_id}`);
        if (card) {
          card.style.outline = '3px solid #f43f5e';
          card.style.boxShadow = '0 0 20px rgba(244,63,94,0.6)';
          setTimeout(() => { if (card) { card.style.outline = ''; card.style.boxShadow = ''; } }, 5000);
        }
      }

      // Update chart data
      if (msg.packet_summary && n.node_id) {
        const ts = msg.timestamp || new Date().toISOString();
        if (!state.chartData[n.node_id]) {
          state.chartData[n.node_id] = { timestamps: [], anomaly_score: [], acc_rms: [], gyro_rms: [], roll_mean: [] };
        }
        const cd = state.chartData[n.node_id];
        cd.timestamps.push(ts);
        cd.anomaly_score.push((msg.prediction || {}).anomaly_score || 0);
        cd.acc_rms.push(msg.packet_summary.acc_rms || 0);
        cd.gyro_rms.push(msg.packet_summary.gyro_rms || 0);
        cd.roll_mean.push(msg.packet_summary.roll_mean || 0);
        // Keep last 60 points
        Object.keys(cd).forEach(k => { if (cd[k].length > 60) cd[k].shift(); });

        // Update live precision values for the dashboard header
        if (window.currentLiveAcc !== undefined) {
          window.currentLiveAcc = msg.packet_summary.acc_rms || window.currentLiveAcc;
          window.currentLiveGyro = msg.packet_summary.gyro_rms || window.currentLiveGyro;
          window.currentLiveConv = msg.packet_summary.roll_mean || window.currentLiveConv;
          window.currentLiveAnom = (msg.prediction || {}).anomaly_score || window.currentLiveAnom;

          const tAcc = document.getElementById('disp-val-accel');
          const tGyro = document.getElementById('disp-val-gyro');
          const tConv = document.getElementById('val-conv');
          const tAnom = document.getElementById('disp-val-anom');
          
          if (tAcc) tAcc.innerText = window.currentLiveAcc.toFixed(4);
          if (tGyro) tGyro.innerText = window.currentLiveGyro.toFixed(4);
          if (tConv) tConv.innerText = window.currentLiveConv.toFixed(4);
          if (tAnom) tAnom.innerText = window.currentLiveAnom.toFixed(4);
        }
      }

      renderNodeGrid();
      updateChart();
      break;
    }

    case 'node_disconnected':
      if (msg.node_id && state.nodes[msg.node_id]) {
        state.nodes[msg.node_id].status = 'lost';
      }
      renderNodeGrid();
      break;

    case 'alert': {
      const alert = msg.alert || {};
      addAlert(alert);
      showToast(alert);
      updateNlpPanel(alert.explanation, alert.risk_level);

      // Update heatmap with alert spatial data
      if (msg.heatmap) {
        renderHeatmap(msg.heatmap, msg.heatmap.nodes);
      }
      break;
    }

    case 'pong':
      break; // keepalive

    default:
      break;
  }
}

// ── Heatmap refresh ───────────────────────────────────────────────────────────
async function refreshHeatmap() {
  try {
    const res = await fetch(`${API_BASE}/heatmap`);
    const data = await res.json();
    renderHeatmap(data.heatmap, data.nodes);
  } catch { /* server not ready */ }
}

// ── Bootstrap ─────────────────────────────────────────────────────────────────
window.addEventListener('DOMContentLoaded', () => {
  initChart();
  startClock();
  connect();
  
  const savedTab = sessionStorage.getItem('targetTab');
  if (savedTab) {
    window.switchTab(savedTab);
  }

  // ── QR Code + Mobile Link ──────────────────────────────────────────────────
  async function updateGatewayConnections() {
    let hostIP = location.hostname || 'localhost';
    
    // If loopback, fetch the actual network IP from the gateway server
    if (hostIP === 'localhost' || hostIP === '127.0.0.1' || hostIP === '::1') {
      try {
        const res = await fetch(`${API_BASE}/gateway/info`);
        const info = await res.json();
        if (info && info.primary_ip && info.primary_ip !== '127.0.0.1') {
          hostIP = info.primary_ip;
        }
      } catch (err) {
        console.warn('[MineGuard] Could not fetch gateway info, using loopback hostname:', err);
      }
    }

    const port = location.port || 8080;
    const mobileUrl = `http://${hostIP}:${port}/mobile.html`;
    
    const linkEls = document.querySelectorAll('#mobile-link, .mobile-link');
    linkEls.forEach(linkEl => {
      if (linkEl.href !== mobileUrl) {
        linkEl.href = mobileUrl;
        linkEl.textContent = mobileUrl;
      }
    });

    const qrCanvases = document.querySelectorAll('#qr-canvas, .qr-canvas');
    if (typeof QRCode !== 'undefined') {
      qrCanvases.forEach(canvas => {
        // Redraw only if URL has changed or it's the first render
        const currentUrl = canvas.getAttribute('data-qr-url');
        if (currentUrl !== mobileUrl) {
          const widthAttr = parseInt(canvas.getAttribute('width')) || 80;
          QRCode.toCanvas(canvas, mobileUrl, { width: widthAttr, margin: 1, color: { dark: '#000000', light: '#ffffff' } }, err => {
            if (err) {
              console.warn('QR generation error:', err);
            } else {
              canvas.setAttribute('data-qr-url', mobileUrl);
            }
          });
        }
      });
    }
  }

  // Initial update and periodic refresh
  updateGatewayConnections();
  setInterval(updateGatewayConnections, 10000);

  // Periodic refreshes
  state.statsInterval = setInterval(loadStats, 10000);
  state.evalInterval  = setInterval(loadEvaluation, 30000);
  setInterval(refreshHeatmap, 10000);

  // Initial loads
  loadStats();
  loadEvaluation();

  // Watch Gateway Location
  if ('geolocation' in navigator) {
    state.geoWatchId = navigator.geolocation.watchPosition(
      pos => {
        state.gatewayLat = pos.coords.latitude;
        state.gatewayLng = pos.coords.longitude;
        if (state.connected && state.ws && state.ws.readyState === WebSocket.OPEN) {
          state.ws.send(JSON.stringify({ type: 'gateway_location', lat: state.gatewayLat, lng: state.gatewayLng }));
        }
      },
      err => console.warn('[Geolocation] error:', err),
      { enableHighAccuracy: true }
    );
  }
});

// ── Tab Switching Logic ───────────────────────────────────────────────────────
window.switchTab = function(tabId) {
  // Hide all tab views
  document.querySelectorAll('.tab-view').forEach(t => t.classList.remove('active'));
  // Deactivate all nav buttons
  document.querySelectorAll('.tab-nav-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(b => {
    if(b.id && b.id.startsWith('side-nav')) b.classList.remove('active');
  });

  // Activate the selected tab view
  const target = document.getElementById('tab-' + tabId);
  if (target) target.classList.add('active');

  // Activate the top nav button
  const topBtn = document.getElementById('tabnav-' + tabId);
  if (topBtn) topBtn.classList.add('active');

  // Activate the sidebar nav item
  const sideBtn = document.getElementById('side-nav-' + tabId);
  if (sideBtn) sideBtn.classList.add('active');
  
  // Save state
  sessionStorage.setItem('targetTab', tabId);
};

