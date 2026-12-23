/* UrbanLens Interactive Spatial Data Product Frontend */

const state = {
  selectedKey: null,
  compareKeys: [],
  map: null,
  layers: {},
  rawComplexGeo: null,
  txChart: null,
};

const TIER_COLORS = { LOW: "#10b981", MEDIUM: "#f59e0b", HIGH: "#ef4444" };

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmt(v, digits = 1, suffix = "") {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${Number(v).toLocaleString("ko-KR", { maximumFractionDigits: digits })}${suffix}`;
}

async function fetchJSON(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
  return res.json();
}

// 1. Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "explore" && state.map) {
      setTimeout(() => state.map.invalidateSize(), 100);
    }
    if (btn.dataset.tab === "compare") renderCompare();
    if (btn.dataset.tab === "evidence") loadEvidence();
  });
});

// 2. Map Init & Spatial Layers
function initMap() {
  state.map = L.map("map", { zoomControl: true }).setView([37.535, 126.945], 12);
  L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
    attribution: "&copy; OpenStreetMap &copy; CARTO",
    maxZoom: 18,
  }).addTo(state.map);

  loadComplexesLayer();

  document.getElementById("lyr-complexes").addEventListener("change", (e) => toggleLayer("complexes", e.target.checked));
  document.getElementById("lyr-h3").addEventListener("change", (e) => toggleGeoLayer("h3_res8", e.target.checked));
  document.getElementById("lyr-legal").addEventListener("change", (e) => toggleGeoLayer("legal_dong", e.target.checked));
  document.getElementById("lyr-admin").addEventListener("change", (e) => toggleGeoLayer("admin_dong", e.target.checked));
  document.getElementById("lyr-flood").addEventListener("change", (e) => toggleGeoLayer("flood", e.target.checked));
  document.getElementById("map-color-mode").addEventListener("change", () => renderComplexMarkers());
}

function priceColor(p) {
  if (!p) return "#94a3b8";
  if (p >= 2200) return "#7c3aed";
  if (p >= 1700) return "#2563eb";
  if (p >= 1200) return "#0d9488";
  if (p >= 800) return "#f59e0b";
  return "#64748b";
}

async function loadComplexesLayer() {
  state.rawComplexGeo = await fetchJSON("/api/v1/spatial/geojson/complexes");
  renderComplexMarkers();
}

function renderComplexMarkers() {
  if (state.layers.complexes) state.map.removeLayer(state.layers.complexes);
  if (!state.rawComplexGeo) return;
  const mode = document.getElementById("map-color-mode").value;

  state.layers.complexes = L.geoJSON(state.rawComplexGeo, {
    pointToLayer: (feat, latlng) => {
      const p = feat.properties;
      const color = mode === "risk" ? (TIER_COLORS[p.risk_tier] || "#64748b") : priceColor(p.median_unit_price_manwon_m2);
      return L.circleMarker(latlng, {
        radius: Math.min(9, Math.max(4.5, 4 + Math.log1p(p.tx_count_12m || 0))),
        fillColor: color,
        color: "#ffffff",
        weight: 1,
        opacity: 0.9,
        fillOpacity: 0.85,
      });
    },
    onEachFeature: (feat, layer) => {
      const p = feat.properties;
      layer.bindTooltip(
        `<strong>${p.building_name || p.complex_key}</strong><br/>${p.gu_name} ${p.legal_dong_name} · ${p.housing_type}<br/>단가 ${fmt(p.median_unit_price_manwon_m2, 0)}만/㎡ · Risk ${p.risk_tier} (${p.risk_score}점)`
      );
      layer.on("click", () => selectComplex(p.complex_key));
    },
  });
  if (document.getElementById("lyr-complexes").checked) {
    state.layers.complexes.addTo(state.map);
  }
}

function toggleLayer(key, on) {
  if (!state.layers[key]) return;
  if (on) state.layers[key].addTo(state.map);
  else state.map.removeLayer(state.layers[key]);
}

async function toggleGeoLayer(layerName, on) {
  if (!on) {
    if (state.layers[layerName]) state.map.removeLayer(state.layers[layerName]);
    return;
  }
  if (!state.layers[layerName]) {
    const geo = await fetchJSON(`/api/v1/spatial/geojson/${layerName}`);
    if (layerName === "h3_res8") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: (f) => ({
          fillColor: priceColor(f.properties.median_unit_price),
          weight: 1,
          color: "#0f766e",
          fillOpacity: 0.25,
        }),
        onEachFeature: (f, l) => {
          const p = f.properties;
          l.bindTooltip(`H3 Res 8 (${p.gu_name})<br/>단지 ${p.complex_cnt}개 · 중위 ${fmt(p.median_unit_price, 0)}만/㎡ · 침수율 ${fmt((p.h3_flood_ratio || 0) * 100, 1)}%`);
        },
      });
    } else if (layerName === "flood") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: { color: "#1d4ed8", weight: 1, fillColor: "#2563eb", fillOpacity: 0.35 },
      });
    } else if (layerName === "legal_dong") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: { color: "#475569", weight: 1.5, dashArray: "4 3", fillOpacity: 0.03 },
      });
    } else if (layerName === "admin_dong") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: { color: "#7c3aed", weight: 1.2, fillOpacity: 0.04 },
      });
    }
  }
  state.layers[layerName].addTo(state.map);
}

// 3. Search & Sidebar List
async function runSearch() {
  const params = new URLSearchParams();
  const q = document.getElementById("search-q").value.trim();
  const gu = document.getElementById("filter-gu").value;
  const ht = document.getElementById("filter-type").value;
  const rt = document.getElementById("filter-risk").value;
  const gp = document.getElementById("filter-geo").value;
  if (q) params.set("q", q);
  if (gu) params.set("gu_code", gu);
  if (ht) params.set("housing_type", ht);
  if (rt) params.set("risk_tier", rt);
  if (gp) params.set("geo_precision_tier", gp);
  params.set("limit", "60");

  const data = await fetchJSON(`/api/v1/search?${params.toString()}`);
  document.getElementById("result-meta").textContent = `검색 결과 상위 ${data.count}개 단지 (거래량순 정렬)`;
  const list = document.getElementById("result-list");
  list.innerHTML = "";
  data.items.forEach((item) => {
    const div = document.createElement("div");
    div.className = `result-item ${state.selectedKey === item.complex_key ? "selected" : ""}`;
    div.innerHTML = `
      <div class="ri-top">
        <span class="ri-title">${esc(item.building_name || "(무명 단지)")}</span>
        <span class="badge ${item.risk_tier}">${item.risk_tier} ${item.risk_score}</span>
      </div>
      <div class="ri-sub">${item.gu_name} ${item.legal_dong_name} · ${item.housing_type} · ${item.geo_precision_tier}</div>
      <div class="ri-metrics">
        <span>실거래 <strong>${fmt(item.median_unit_price_manwon_m2, 0)}</strong> / 적정 <strong>${fmt(item.pred_unit_price_p50, 0)}</strong>만/㎡</span>
        <button class="btn-mini" data-add="${item.complex_key}">+비교</button>
      </div>
    `;
    div.addEventListener("click", (e) => {
      if (e.target.dataset.add) {
        addCompare(e.target.dataset.add);
        return;
      }
      selectComplex(item.complex_key);
    });
    list.appendChild(div);
  });
}

// 4. Complex Inspector
async function selectComplex(complexKey) {
  state.selectedKey = complexKey;
  const [prof, txs, sims] = await Promise.all([
    fetchJSON(`/api/v1/complexes/${encodeURIComponent(complexKey)}`),
    fetchJSON(`/api/v1/complexes/${encodeURIComponent(complexKey)}/transactions?limit=80`),
    fetchJSON(`/api/v1/complexes/${encodeURIComponent(complexKey)}/similar?top_k=5`),
  ]);

  if (prof.lon && prof.lat && state.map) {
    state.map.setView([prof.lat, prof.lon], 15);
  }

  const insp = document.getElementById("inspector");
  const tierBadge = `<span class="badge ${prof.risk_tier}">${prof.risk_tier} (${prof.risk_score}점)</span>`;
  const geoBadge = `<span class="badge ${prof.geo_precision_tier === "BUILDING_EXACT" ? "EXACT" : "DONG"}">${prof.geo_precision_tier}</span>`;
  const reasonsHtml = (prof.risk_reasons || []).map((r) => `<li>${r}</li>`).join("");

  insp.innerHTML = `
    <div class="insp-header">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <div>${tierBadge} ${geoBadge}</div>
        <button class="btn-mini" id="btn-insp-compare">+ 비교함 추가</button>
      </div>
      <h2>${esc(prof.building_name || "(무명 단지)")}</h2>
      <div class="small">${prof.gu_name} ${prof.legal_dong_name} (${prof.admin_dong_name || "-"}) · ${prof.housing_type} · 준공 ${prof.build_year || "?"}년 (${prof.building_age_2026 ?? "?"}년차)</div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-box">
        <div class="lbl">실거래 중위 단가</div>
        <div class="val">${fmt(prof.median_unit_price_manwon_m2, 0)} 만/㎡</div>
        <div class="sub">구 평균 대비 ${prof.premium_vs_district_pct != null ? (prof.premium_vs_district_pct > 0 ? "+" : "") + prof.premium_vs_district_pct + "%" : "—"}</div>
      </div>
      <div class="kpi-box">
        <div class="lbl">모델 적정가 (CQR p50)</div>
        <div class="val">${fmt(prof.pred_unit_price_p50, 0)} 만/㎡</div>
        <div class="sub">80% 구간: ${fmt(prof.pred_unit_price_p10, 0)} ~ ${fmt(prof.pred_unit_price_p90, 0)}</div>
      </div>
      <div class="kpi-box">
        <div class="lbl">최근 12개월 유동성</div>
        <div class="val">${prof.tx_count_12m}건 (총 ${prof.tx_count_total}건)</div>
        <div class="sub">${prof.is_sparse_12m ? "⚠️ 거래 희소 단지" : "유동성 양호"}</div>
      </div>
      <div class="kpi-box">
        <div class="lbl">전세가율 / 직거래 비중</div>
        <div class="val">${prof.jeonse_to_sale_ratio ? fmt(prof.jeonse_to_sale_ratio * 100, 1, "%") : "미확인"}</div>
        <div class="sub">직거래 ${fmt((prof.direct_deal_ratio || 0) * 100, 1, "%")} · 구간폭 ${fmt((prof.pi80_rel_width || 0) * 100, 0, "%")}</div>
      </div>
    </div>

    <div class="risk-box ${prof.risk_tier}">
      <strong>Valuation Confidence &amp; Risk 판단 근거</strong>
      <ul>${reasonsHtml}</ul>
    </div>

    <div class="insp-section">
      <h4>입지 · 공간 · 물리 특성</h4>
      <table class="data-tbl">
        <tr><th>최근접 지하철</th><td>${prof.nearest_subway_name ? `${prof.nearest_subway_name}역 (${fmt(prof.dist_subway_m, 0)}m, 500m 노선 ${prof.subway_lines_500m || 0}개)` : "PARCEL_DONG (미시좌표 미확보)"}</td></tr>
        <tr><th>반경 500m POI</th><td>${prof.poi_total_500m != null ? `총 ${prof.poi_total_500m}개 (학교 ${prof.school_cnt_500m}, 공원 ${prof.park_cnt_500m})` : "동 단위 맥락 참조"}</td></tr>
        <tr><th>침수 취약성</th><td>${prof.point_in_flood_zone ? "🔴 침수흔적도 직접 중첩" : `노출비율 ${fmt((prof.flood_exposure_best || 0) * 100, 2, "%")}`}</td></tr>
        <tr><th>개별공시지가</th><td>${fmt(prof.land_price_won_m2, 0)} 원/㎡ (${prof.land_price_ref_year || "-"}년, 시세/지가 배수 ${fmt(prof.price_to_land_ratio, 2)}x)</td></tr>
        <tr><th>생활인구 / 상권</th><td>일평균 ${fmt(prof.context_living_pop, 0)}명 · 2025 매출 ${fmt(prof.context_comm_sales_2025_eok, 0)}억 · 폐업률 ${fmt((prof.context_closure_rate || 0) * 100, 1, "%")}</td></tr>
      </table>
    </div>

    <div class="insp-section">
      <h4>실거래 단가 추이 (만원/㎡)</h4>
      <canvas id="tx-chart" height="150"></canvas>
    </div>

    <div class="insp-section">
      <h4>유사 단지 Top 5 (동일 유형 다차원 매칭)</h4>
      <div id="sim-list">
        ${sims.items.map((s) => `
          <div class="sim-item">
            <div>
              <strong>${s.building_name}</strong> <span class="badge ${s.risk_tier}">${s.risk_tier}</span><br/>
              <span class="small">${s.gu_name} ${s.legal_dong_name} · ${fmt(s.median_unit_price_manwon_m2, 0)}만/㎡ (${s.price_diff_vs_target_pct > 0 ? "+" : ""}${s.price_diff_vs_target_pct}%) · 유사도 ${s.similarity_score}</span>
            </div>
            <div style="display:flex;gap:4px;">
              <button class="btn-mini" onclick="selectComplex('${s.complex_key}')">보기</button>
              <button class="btn-mini" onclick="addCompare('${s.complex_key}')">+비교</button>
            </div>
          </div>
        `).join("")}
      </div>
    </div>
  `;

  document.getElementById("btn-insp-compare").addEventListener("click", () => addCompare(prof.complex_key));
  renderTxChart(txs.sales, prof.pred_unit_price_p50);
}

function renderTxChart(sales, predP50) {
  if (state.txChart) state.txChart.destroy();
  const ordered = [...sales].reverse();
  const labels = ordered.map((s) => s.deal_date);
  const prices = ordered.map((s) => s.unit_price_manwon_m2);
  const ptColors = ordered.map((s) => (s.is_direct_deal ? "#ef4444" : "#0f766e"));

  const ctx = document.getElementById("tx-chart").getContext("2d");
  state.txChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "실거래 단가 (빨강=직거래)",
          data: prices,
          borderColor: "#0f766e",
          backgroundColor: "rgba(15,118,110,0.08)",
          pointBackgroundColor: ptColors,
          pointRadius: 3.5,
          tension: 0.15,
          fill: true,
        },
        {
          label: "모델 적정가 (p50)",
          data: labels.map(() => predP50),
          borderColor: "#2563eb",
          borderDash: [5, 4],
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      plugins: { legend: { labels: { font: { size: 10 } } } },
      scales: { x: { ticks: { maxTicksLimit: 6, font: { size: 9 } } }, y: { ticks: { font: { size: 10 } } } },
    },
  });
}

// 5. Compare Basket
function addCompare(key) {
  if (state.compareKeys.includes(key)) return;
  if (state.compareKeys.length >= 6) {
    alert("최대 6개 단지까지 비교할 수 있습니다.");
    return;
  }
  state.compareKeys.push(key);
  document.getElementById("compare-badge").textContent = String(state.compareKeys.length);
}

async function renderCompare() {
  const el = document.getElementById("compare-container");
  if (!state.compareKeys.length) {
    el.innerHTML = `<p class="small">아직 비교함에 담긴 단지가 없습니다. 지도 탐색 탭에서 <strong>+비교</strong> 버튼으로 2개 이상 단지를 담아보세요.</p>`;
    return;
  }
  const data = await fetchJSON(`/api/v1/compare?keys=${encodeURIComponent(state.compareKeys.join(","))}`);
  const items = data.items;
  const rows = [
    ["위치 / 유형", (p) => `${p.gu_name} ${p.legal_dong_name} (${p.housing_type})`],
    ["좌표 정밀도", (p) => p.geo_precision_tier],
    ["Risk Tier (점수)", (p) => `<span class="badge ${p.risk_tier}">${p.risk_tier} (${p.risk_score})</span>`],
    ["실거래 중위 단가", (p) => `${fmt(p.median_unit_price_manwon_m2, 0)} 만/㎡`],
    ["모델 적정가 (p50)", (p) => `${fmt(p.pred_unit_price_p50, 0)} 만/㎡`],
    ["80% 예측구간 (폭)", (p) => `${fmt(p.pred_unit_price_p10, 0)}~${fmt(p.pred_unit_price_p90, 0)} (${fmt((p.pi80_rel_width || 0) * 100, 0)}%)`],
    ["최근 12개월 거래", (p) => `${p.tx_count_12m}건 (총 ${p.tx_count_total}건)`],
    ["전세가율", (p) => (p.jeonse_to_sale_ratio ? fmt(p.jeonse_to_sale_ratio * 100, 1, "%") : "미확인")],
    ["준공 / 연식", (p) => `${p.build_year || "?"}년 (${p.building_age_2026 ?? "?"}년차)`],
    ["최근접 지하철", (p) => (p.nearest_subway_name ? `${p.nearest_subway_name}역 ${fmt(p.dist_subway_m, 0)}m` : "—")],
    ["침수 노출", (p) => (p.point_in_flood_zone ? "직접 중첩" : fmt((p.flood_exposure_best || 0) * 100, 2, "%"))],
    ["개별공시지가", (p) => `${fmt(p.land_price_won_m2, 0)} 원/㎡`],
    ["주요 리스크 근거", (p) => (p.risk_reasons || []).join(" · ")],
  ];

  el.innerHTML = `
    <table class="data-tbl">
      <thead>
        <tr>
          <th>비교 항목</th>
          ${items.map((p) => `<th>${p.building_name || p.complex_key}</th>`).join("")}
        </tr>
      </thead>
      <tbody>
        ${rows.map(([label, fn]) => `<tr><th>${label}</th>${items.map((p) => `<td>${fn(p)}</td>`).join("")}</tr>`).join("")}
      </tbody>
    </table>
  `;
}

// 6. Evidence Tab (MAUP, HC3 OLS, Model & CV)
let evidenceLoaded = false;
async function loadEvidence() {
  if (evidenceLoaded) return;
  const [model, maup, stats] = await Promise.all([
    fetchJSON("/api/v1/model/summary"),
    fetchJSON("/api/v1/spatial/maup"),
    fetchJSON("/api/v1/analysis/statistics"),
  ]);
  evidenceLoaded = true;

  document.getElementById("tbl-model-bench").innerHTML = `
    <table class="data-tbl">
      <thead><tr><th>모델</th><th>R²</th><th>전체 MdAPE</th><th>아파트</th><th>연립다세대</th><th>잔차 Moran's I</th></tr></thead>
      <tbody>
        ${model.temporal_holdout_2026_benchmark.map((r) => `
          <tr>
            <td><strong>${r.model}</strong></td><td>${r.r2_log}</td><td>${r.mdape_pct}%</td>
            <td>${r.apt_mdape_pct}%</td><td>${r.villa_mdape_pct}%</td><td>${r.resid_morans_i}</td>
          </tr>`).join("")}
      </tbody>
    </table>
  `;
  const cv = model.spatial_vs_random_cv_audit;
  const cal = model.conformal_calibration_2026;
  const tv = model.risk_tier_validation_2026;
  document.getElementById("box-cv-cal").innerHTML = `
    <div class="callout"><strong>Spatial Leakage 감사</strong><br/>Random 5-Fold <b>${cv.random_5fold_cv.mean_mdape_pct}%</b> vs 법정동 Spatial CV <b>${cv.spatial_block_legal_dong_5fold_cv.mean_mdape_pct}%</b> (+${cv.spatial_optimism_gap_mdape_pct}%p 낙관편향)</div>
    <div class="callout"><strong>CQR 80% 구간 &amp; Risk 단조성</strong><br/>커버리지 ${fmt(cal.raw_quantile_coverage * 100, 1)}% → <b>${fmt(cal.calibrated_cqr_coverage_all * 100, 1)}%</b> (빌라 ${fmt(cal.calibrated_cqr_coverage_villa * 100, 1)}%)<br/>LOW ${tv.LOW.test_mdape_pct}% &lt; MED ${tv.MEDIUM.test_mdape_pct}% &lt; HIGH ${tv.HIGH.test_mdape_pct}%</div>
  `;

  document.getElementById("tbl-maup").innerHTML = `
    <table class="data-tbl">
      <thead><tr><th>공간 단위 스펙</th><th>Test R²</th><th>Test MdAPE</th><th>잔차 Moran's I</th><th>미관측 셀</th></tr></thead>
      <tbody>
        ${maup.regression_comparison.map((r) => `
          <tr>
            <td><strong>${r.model_spec}</strong></td><td>${r.test_r2_log}</td><td>${r.test_mdape_pct}%</td>
            <td>${r.resid_morans_i}</td><td>${fmt(r.unseen_unit_rate_test * 100, 2)}%</td>
          </tr>`).join("")}
      </tbody>
    </table>
  `;
  const be = maup.unit_geometry_diagnostics.boundary_effect;
  const fl = maup.maup_flood_risk_sensitivity.admin_dong_vs_buffer_300m;
  document.getElementById("box-maup-notes").innerHTML = `
    <div class="callout"><strong>Boundary Effect &amp; H3 Res 9 기각</strong><br/>경계 200m 이내 <b>${fmt(be.within_200m_legal_boundary_pct * 100, 1)}%</b> · H3 Res 9 단일단지 셀 <b>${fmt(maup.unit_geometry_diagnostics.h3_res9.pct_units_single_complex * 100, 1)}%</b>(자기암기)</div>
    <div class="callout"><strong>침수 고위험 MAUP 뒤집힘</strong><br/>행정동 vs 300m Buffer Jaccard <b>${fl.high_risk_jaccard}</b> (${fmt((1 - fl.high_risk_jaccard) * 100, 1)}% 판정 불일치)</div>
  `;

  const keyTerms = ["log_land_price", "log_households", "building_age_10y", "is_direct", "subway_lines_500m", "log_dist_subway", "flood_buf300_pct", "in_flood_zone"];
  const rowsOls = stats.key_coefficients_exact.filter((r) => keyTerms.includes(r.term));
  document.getElementById("tbl-ols").innerHTML = `
    <table class="data-tbl">
      <thead><tr><th>변수 (BUILDING_EXACT HC3 OLS, N=${stats.ols_exact_summary.n_obs.toLocaleString()})</th><th>계수 (β)</th><th>HC3 t-stat</th><th>p-value</th><th>단위 변화당 가격 영향</th></tr></thead>
      <tbody>
        ${rowsOls.map((r) => `
          <tr>
            <td><code>${r.term}</code></td><td>${r.coef}</td><td>${r.t_stat}</td>
            <td>${r.p_value < 1e-4 ? r.p_value.toExponential(1) : r.p_value.toFixed(4)}</td>
            <td><strong>${r.pct_effect_per_unit > 0 ? "+" : ""}${r.pct_effect_per_unit}%</strong></td>
          </tr>`).join("")}
      </tbody>
    </table>
  `;
}

// 7. Grounded AI Agent
async function askAgent(questionText) {
  const q = (questionText || document.getElementById("agent-input").value).trim();
  if (!q) return;
  document.getElementById("agent-input").value = "";
  const resp = await fetchJSON("/api/v1/agent/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: q, context_complex_key: state.selectedKey }),
  });
  const log = document.getElementById("agent-log");
  const card = document.createElement("div");
  card.className = "agent-msg";
  const toolsHtml = (resp.tools_called || [])
    .map((t) => `<span class="tool-tag">${t.tool}(${JSON.stringify(t.args)})</span>`)
    .join("");
  card.innerHTML = `
    <div class="q">Q. ${esc(q)}</div>
    <div class="tool-tags">
      <span class="badge ${resp.grounded ? "LOW" : "HIGH"}">${resp.grounded ? "GROUNDED" : "REFUSED / OUT OF SCOPE"}</span>
      ${toolsHtml || '<span class="tool-tag">no_tool_called</span>'}
    </div>
    <div class="a">${resp.answer}</div>
    <details>
      <summary class="small" style="cursor:pointer;">호출된 Tool 원본 검증 데이터(JSON) 보기</summary>
      <pre>${JSON.stringify(resp.evidence, null, 2)}</pre>
    </details>
  `;
  log.prepend(card);
}

// Boot
document.getElementById("btn-search").addEventListener("click", runSearch);
document.getElementById("search-q").addEventListener("keydown", (e) => { if (e.key === "Enter") runSearch(); });
document.getElementById("btn-clear-compare").addEventListener("click", () => {
  state.compareKeys = [];
  document.getElementById("compare-badge").textContent = "0";
  renderCompare();
});
document.getElementById("btn-agent-ask").addEventListener("click", () => askAgent());
document.getElementById("agent-input").addEventListener("keydown", (e) => { if (e.key === "Enter") askAgent(); });
document.querySelectorAll(".chip").forEach((c) => c.addEventListener("click", () => askAgent(c.dataset.q)));

initMap();
runSearch();
