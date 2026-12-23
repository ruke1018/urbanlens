/* UrbanLens v1.0 — High-Visibility Executive Spatial Data Product */

const state = {
  selectedKey: null,
  compareKeys: [],
  map: null,
  layers: {},
  rawComplexGeo: null,
  txChart: null,
  overviewChartsLoaded: false,
  evidenceLoaded: false,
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

// 1. Tab Switching
function switchTab(tabName) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
  if (tabName === "explore") {
    if (!state.map) initMap();
    else setTimeout(() => state.map.invalidateSize(), 100);
  }
  if (tabName === "compare") renderCompare();
  if (tabName === "evidence") loadEvidence();
}

document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// 2. Tab 1: Executive Overview Charts & Region Scorecard
async function loadOverview() {
  if (state.overviewChartsLoaded) return;
  const [regions, model] = await Promise.all([
    fetchJSON("/api/v1/regions"),
    fetchJSON("/api/v1/model/summary"),
  ]);
  state.overviewChartsLoaded = true;

  // Render Region Scorecard Table
  const rows = regions.district_summary;
  const tbl = document.getElementById("table-overview-regions");
  tbl.innerHTML = `
    <thead>
      <tr>
        <th>자치구</th>
        <th>주택유형</th>
        <th class="num">고유 단지수</th>
        <th class="num">총 매매건수</th>
        <th class="num">중위 단가 (만/㎡)</th>
        <th>12개월 거래 희소율</th>
        <th class="num">평균 전세가율</th>
        <th class="num">고위험(HIGH) 단지</th>
      </tr>
    </thead>
    <tbody>
      ${rows.map((r) => {
        const spPct = Math.round((r.sparse_ratio || 0) * 1000) / 10;
        const barCol = spPct >= 80 ? "#ef4444" : spPct >= 50 ? "#f59e0b" : "#10b981";
        return `
          <tr class="clickable-row" onclick="jumpToDistrict('${r.gu_code}', '${r.housing_type}')">
            <td><strong>${esc(r.gu_name)}</strong> <span class="badge badge-navy">${r.gu_code}</span></td>
            <td><span class="badge ${r.housing_type === "아파트" ? "badge-info" : "badge-cond"}">${esc(r.housing_type)}</span></td>
            <td class="num">${fmt(r.complex_cnt, 0)}개</td>
            <td class="num">${fmt(r.tx_total, 0)}건</td>
            <td class="num"><strong>${fmt(r.median_unit_price, 0)}</strong></td>
            <td style="min-width:150px;">
              <div style="display:flex;justify-content:space-between;font-size:12px;">
                <span>${spPct}%</span>
              </div>
              <div class="bar-track"><div class="bar-fill" style="width:${spPct}%;background:${barCol};"></div></div>
            </td>
            <td class="num">${r.avg_jeonse_ratio ? fmt(r.avg_jeonse_ratio * 100, 1, "%") : "—"}</td>
            <td class="num"><span class="badge badge-fail">${fmt(r.high_risk_cnt, 0)}개</span></td>
          </tr>
        `;
      }).join("")}
    </tbody>
  `;

  // Chart 1: District x Housing Type Median Unit Price
  const gus = ["성동구", "마포구", "강서구", "관악구"];
  const getVal = (gu, ht) => {
    const f = rows.find((r) => r.gu_name === gu && r.housing_type === ht);
    return f ? f.median_unit_price : 0;
  };
  new Chart(document.getElementById("chart-overview-price"), {
    type: "bar",
    data: {
      labels: gus,
      datasets: [
        { label: "아파트 (만원/㎡)", data: gus.map((g) => getVal(g, "아파트")), backgroundColor: "#0284c7", borderRadius: 6 },
        { label: "연립·다세대 (만원/㎡)", data: gus.map((g) => getVal(g, "연립다세대")), backgroundColor: "#f59e0b", borderRadius: 6 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: "top" } },
      scales: { y: { beginAtZero: true, title: { display: true, text: "만원 / ㎡" } } },
    },
  });

  // Chart 2: Model Ladder + Risk Tier Validation
  const bmap = {};
  model.temporal_holdout_2026_benchmark.forEach((r) => { bmap[r.model] = r.mdape_pct; });
  const tv = model.risk_tier_validation_2026;
  new Chart(document.getElementById("chart-overview-ladder"), {
    type: "bar",
    data: {
      labels: ["L0 Naive", "L1 Ridge", "L3 CQR(채택)", "Tier: LOW", "Tier: MED", "Tier: HIGH"],
      datasets: [
        {
          label: "2026 미래 홀드아웃 MdAPE (%)",
          data: [
            bmap["L0_Naive_Baseline"],
            bmap["L1_Hedonic_Ridge"],
            bmap["L3_LGBM_Median_CQR"],
            tv.LOW.test_mdape_pct,
            tv.MEDIUM.test_mdape_pct,
            tv.HIGH.test_mdape_pct,
          ],
          backgroundColor: ["#94a3b8", "#38bdf8", "#0f2942", "#10b981", "#f59e0b", "#ef4444"],
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, title: { display: true, text: "MdAPE (%) — 낮을수록 정확" } } },
    },
  });
}

window.jumpToDistrict = function (guCode, housingType) {
  document.getElementById("filter-gu").value = guCode;
  document.getElementById("filter-type").value = housingType;
  switchTab("explore");
  runSearch();
};

// 3. Map Init & Layers
function initMap() {
  state.map = L.map("map", { zoomControl: true }).setView([37.532, 126.942], 12);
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
  document.getElementById("btn-reset-map").addEventListener("click", () => state.map.setView([37.532, 126.942], 12));
}

function priceColor(p) {
  if (!p) return "#94a3b8";
  if (p >= 2200) return "#6366f1";
  if (p >= 1700) return "#0284c7";
  if (p >= 1200) return "#10b981";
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
        radius: Math.min(10, Math.max(5.5, 4.5 + Math.log1p(p.tx_count_12m || 0))),
        fillColor: color,
        color: "#ffffff",
        weight: 1.5,
        opacity: 0.95,
        fillOpacity: 0.88,
      });
    },
    onEachFeature: (feat, layer) => {
      const p = feat.properties;
      layer.bindTooltip(
        `<div style="font-size:12.5px;"><strong>${esc(p.building_name || p.complex_key)}</strong><br/>` +
        `${esc(p.gu_name)} ${esc(p.legal_dong_name)} · ${esc(p.housing_type)}<br/>` +
        `단가 <b>${fmt(p.median_unit_price_manwon_m2, 0)}만/㎡</b> · Risk <b>${p.risk_tier} (${p.risk_score}점)</b></div>`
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
          weight: 1.4,
          color: "#0284c7",
          fillOpacity: 0.28,
        }),
        onEachFeature: (f, l) => {
          const p = f.properties;
          l.bindTooltip(`H3 Res 8 (${esc(p.gu_name)})<br/>단지 ${p.complex_cnt}개 · 중위 ${fmt(p.median_unit_price, 0)}만/㎡ · 침수율 ${fmt((p.h3_flood_ratio || 0) * 100, 1)}%`);
        },
      });
    } else if (layerName === "flood") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: { color: "#1d4ed8", weight: 1.2, fillColor: "#2563eb", fillOpacity: 0.38 },
      });
    } else if (layerName === "legal_dong") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: { color: "#334155", weight: 1.6, dashArray: "5 4", fillOpacity: 0.03 },
      });
    } else if (layerName === "admin_dong") {
      state.layers[layerName] = L.geoJSON(geo, {
        style: { color: "#6366f1", weight: 1.5, fillOpacity: 0.04 },
      });
    }
  }
  state.layers[layerName].addTo(state.map);
}

// 4. Search & Results List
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
  document.getElementById("result-meta").textContent = `상위 ${data.count}개 단지 표시 (거래량순 · 클릭 시 하단 상세 리포트)`;
  const list = document.getElementById("result-list");
  list.innerHTML = "";
  data.items.forEach((item) => {
    const div = document.createElement("div");
    div.className = `site-list-item ${item.risk_tier} ${state.selectedKey === item.complex_key ? "selected" : ""}`;
    div.innerHTML = `
      <div class="ri-top">
        <span class="ri-title">${esc(item.building_name || "(무명 단지)")}</span>
        <span class="badge ${item.risk_tier}">${item.risk_tier} ${item.risk_score}점</span>
      </div>
      <div class="ri-sub">${esc(item.gu_name)} ${esc(item.legal_dong_name)} · ${esc(item.housing_type)} · <code>${item.geo_precision_tier}</code></div>
      <div class="ri-metrics">
        <span>실거래 <strong>${fmt(item.median_unit_price_manwon_m2, 0)}</strong> · 적정 <strong>${fmt(item.pred_unit_price_p50, 0)}</strong>만/㎡</span>
        <button class="btn btn-sm" data-add="${item.complex_key}">+비교</button>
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

// 5. Full-Width Complex Detail Inspector
window.selectComplex = async function (complexKey) {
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
  const reasonsHtml = (prof.risk_reasons || []).map((r) => `<li>${esc(r)}</li>`).join("");

  insp.innerHTML = `
    <div class="card-header">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
          <span class="badge ${prof.risk_tier}">Risk Tier: ${prof.risk_tier} (${prof.risk_score} / 100점)</span>
          <span class="badge ${prof.geo_precision_tier === "BUILDING_EXACT" ? "EXACT" : "DONG"}">${prof.geo_precision_tier}</span>
          <span class="badge badge-navy">${esc(prof.housing_type)}</span>
        </div>
        <div class="card-title" style="font-size:20px;">${esc(prof.building_name || "(무명 단지)")}</div>
        <div class="card-desc">${esc(prof.gu_name)} ${esc(prof.legal_dong_name)} (행정동: ${esc(prof.admin_dong_name || "-")}) · 준공 ${prof.build_year || "?"}년 (${prof.building_age_2026 ?? "?"}년차) · PNU <code>${prof.pnu_19}</code></div>
      </div>
      <div style="display:flex;gap:8px;">
        <button class="btn btn-primary" id="btn-insp-compare">+ 단지 비교함 추가</button>
        <button class="btn" id="btn-insp-agent">이 단지 Agent 질문하기</button>
      </div>
    </div>

    <div class="kpi-grid-4">
      <div class="kpi-card navy">
        <div class="kpi-label">실거래 중위 단가</div>
        <div class="kpi-value">${fmt(prof.median_unit_price_manwon_m2, 0)} 만/㎡</div>
        <div class="kpi-sub">자치구 동일유형 대비 ${prof.premium_vs_district_pct != null ? (prof.premium_vs_district_pct > 0 ? "+" : "") + prof.premium_vs_district_pct + "%" : "—"}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">모델 적정가 (CQR p50)</div>
        <div class="kpi-value">${fmt(prof.pred_unit_price_p50, 0)} 만/㎡</div>
        <div class="kpi-sub">보정 80% 구간: ${fmt(prof.pred_unit_price_p10, 0)} ~ ${fmt(prof.pred_unit_price_p90, 0)} (폭 ${fmt((prof.pi80_rel_width || 0) * 100, 0)}%)</div>
      </div>
      <div class="kpi-card ${prof.is_sparse_12m ? "warn" : "green"}">
        <div class="kpi-label">최근 12개월 거래 유동성</div>
        <div class="kpi-value">${prof.tx_count_12m}건 <span style="font-size:14px;font-weight:600;color:var(--ink-subtle);">(총 ${prof.tx_count_total}건)</span></div>
        <div class="kpi-sub">${prof.is_sparse_12m ? "거래 희소 단지 (시세 공백 주의)" : "거래 유동성 양호"}</div>
      </div>
      <div class="kpi-card ${prof.jeonse_to_sale_ratio >= 0.8 ? "danger" : "purple"}">
        <div class="kpi-label">전세가율 / 직거래 비중</div>
        <div class="kpi-value">${prof.jeonse_to_sale_ratio ? fmt(prof.jeonse_to_sale_ratio * 100, 1, "%") : "미확인"}</div>
        <div class="kpi-sub">직거래 비중 ${fmt((prof.direct_deal_ratio || 0) * 100, 1, "%")} · 평균면적 ${fmt(prof.median_area_m2, 1)}㎡</div>
      </div>
    </div>

    <div class="gate-banner ${prof.risk_tier}">
      <strong>Valuation Confidence &amp; Risk 판단 근거 (${prof.risk_tier} · ${prof.risk_score}점)</strong>
      <ul>${reasonsHtml}</ul>
    </div>

    <div class="grid-2" style="margin-bottom:0;">
      <div>
        <h4 style="color:var(--navy);margin-bottom:10px;font-size:15px;">실거래 단가 추이 vs 모델 적정가 (만원/㎡)</h4>
        <div class="chart-box" style="height:240px;"><canvas id="tx-chart"></canvas></div>
        <div class="table-wrap" style="margin-top:14px;">
          <table>
            <tr><th>최근접 지하철역</th><td>${prof.nearest_subway_name ? `${esc(prof.nearest_subway_name)}역 (${fmt(prof.dist_subway_m, 0)}m · 500m 노선 ${prof.subway_lines_500m || 0}개)` : "PARCEL_DONG (미시좌표 미확보)"}</td></tr>
            <tr><th>반경 500m 생활 POI</th><td>${prof.poi_total_500m != null ? `총 ${prof.poi_total_500m}개 (학교 ${prof.school_cnt_500m} · 공원 ${prof.park_cnt_500m})` : "동 단위 맥락 참조"}</td></tr>
            <tr><th>침수 취약성</th><td>${prof.point_in_flood_zone ? "<span class='badge badge-fail'>2022–2025 침수흔적도 직접 중첩</span>" : `노출 면적비율 ${fmt((prof.flood_exposure_best || 0) * 100, 2, "%")}`}</td></tr>
            <tr><th>개별공시지가 (PNU)</th><td>${fmt(prof.land_price_won_m2, 0)} 원/㎡ (${prof.land_price_ref_year || "-"}년 · 시세/지가 배수 ${fmt(prof.price_to_land_ratio, 2)}x)</td></tr>
            <tr><th>행정동 생활인구·상권</th><td>일평균 ${fmt(prof.context_living_pop, 0)}명 · 2025 매출 ${fmt(prof.context_comm_sales_2025_eok, 0)}억 · 폐업률 ${fmt((prof.context_closure_rate || 0) * 100, 1, "%")}</td></tr>
          </table>
        </div>
      </div>

      <div>
        <h4 style="color:var(--navy);margin-bottom:10px;font-size:15px;">동일 주택유형 다차원 유사 단지 Top 5</h4>
        ${sims.items.map((s) => `
          <div class="sim-item">
            <div>
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <strong>${esc(s.building_name)}</strong>
                <span class="badge ${s.risk_tier}">${s.risk_tier}</span>
                <span class="badge badge-info">유사도 ${s.similarity_score}</span>
              </div>
              <div style="font-size:12.5px;color:var(--ink-muted);margin-top:3px;">
                ${esc(s.gu_name)} ${esc(s.legal_dong_name)} · 단가 <strong>${fmt(s.median_unit_price_manwon_m2, 0)}만/㎡</strong>
                (${s.price_diff_vs_target_pct > 0 ? "+" : ""}${s.price_diff_vs_target_pct}%) · 12M ${s.tx_count_12m}건
              </div>
            </div>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-sm" onclick="selectComplex('${s.complex_key}')">상세</button>
              <button class="btn btn-sm btn-primary" onclick="addCompare('${s.complex_key}')">+비교</button>
            </div>
          </div>
        `).join("")}
      </div>
    </div>
  `;

  document.getElementById("btn-insp-compare").addEventListener("click", () => addCompare(prof.complex_key));
  document.getElementById("btn-insp-agent").addEventListener("click", () => {
    switchTab("agent");
    askAgent("이 단지의 적정가, 리스크 근거, 유사 단지를 설명해줘");
  });
  renderTxChart(txs.sales, prof.pred_unit_price_p50);
  insp.scrollIntoView({ behavior: "smooth", block: "nearest" });
};

function renderTxChart(sales, predP50) {
  if (state.txChart) state.txChart.destroy();
  const ordered = [...sales].reverse();
  const labels = ordered.map((s) => s.deal_date);
  const prices = ordered.map((s) => s.unit_price_manwon_m2);
  const ptColors = ordered.map((s) => (s.is_direct_deal ? "#ef4444" : "#0284c7"));

  state.txChart = new Chart(document.getElementById("tx-chart"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "실거래 단가 (빨강점=직거래)",
          data: prices,
          borderColor: "#0284c7",
          backgroundColor: "rgba(14,165,233,0.10)",
          pointBackgroundColor: ptColors,
          pointRadius: 4,
          tension: 0.15,
          fill: true,
        },
        {
          label: "모델 적정가 (p50)",
          data: labels.map(() => predP50),
          borderColor: "#0f2942",
          borderDash: [6, 4],
          borderWidth: 2,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: "top" } },
      scales: { x: { ticks: { maxTicksLimit: 7 } }, y: { title: { display: true, text: "만원/㎡" } } },
    },
  });
}

// 6. Compare Basket
window.addCompare = function (key) {
  if (state.compareKeys.includes(key)) return;
  if (state.compareKeys.length >= 6) {
    alert("최대 6개 단지까지 비교할 수 있습니다.");
    return;
  }
  state.compareKeys.push(key);
  document.getElementById("compare-badge").textContent = String(state.compareKeys.length);
};

async function renderCompare() {
  const el = document.getElementById("compare-container");
  if (!state.compareKeys.length) {
    el.innerHTML = `<div class="empty-state"><h3>아직 비교함에 담긴 단지가 없습니다</h3><p>[2. 공간 지도 &amp; 단지 탐색] 탭에서 <strong>+비교</strong> 버튼으로 2개 이상 단지를 담아보세요.</p></div>`;
    return;
  }
  const data = await fetchJSON(`/api/v1/compare?keys=${encodeURIComponent(state.compareKeys.join(","))}`);
  const items = data.items;
  const rows = [
    ["위치 / 유형", (p) => `${esc(p.gu_name)} ${esc(p.legal_dong_name)} (${esc(p.housing_type)})`],
    ["좌표 정밀도", (p) => `<span class="badge ${p.geo_precision_tier === "BUILDING_EXACT" ? "EXACT" : "DONG"}">${p.geo_precision_tier}</span>`],
    ["Risk Tier (점수)", (p) => `<span class="badge ${p.risk_tier}">${p.risk_tier} (${p.risk_score}점)</span>`],
    ["실거래 중위 단가", (p) => `<strong>${fmt(p.median_unit_price_manwon_m2, 0)} 만/㎡</strong>`],
    ["모델 적정가 (p50)", (p) => `${fmt(p.pred_unit_price_p50, 0)} 만/㎡`],
    ["80% 예측구간 (폭)", (p) => `${fmt(p.pred_unit_price_p10, 0)} ~ ${fmt(p.pred_unit_price_p90, 0)} (${fmt((p.pi80_rel_width || 0) * 100, 0)}%)`],
    ["최근 12개월 거래", (p) => `${p.tx_count_12m}건 (총 ${p.tx_count_total}건)`],
    ["전세가율", (p) => (p.jeonse_to_sale_ratio ? fmt(p.jeonse_to_sale_ratio * 100, 1, "%") : "미확인")],
    ["준공 / 연식", (p) => `${p.build_year || "?"}년 (${p.building_age_2026 ?? "?"}년차)`],
    ["최근접 지하철", (p) => (p.nearest_subway_name ? `${esc(p.nearest_subway_name)}역 ${fmt(p.dist_subway_m, 0)}m` : "—")],
    ["침수 노출", (p) => (p.point_in_flood_zone ? "<span class='badge badge-fail'>직접 중첩</span>" : fmt((p.flood_exposure_best || 0) * 100, 2, "%"))],
    ["개별공시지가", (p) => `${fmt(p.land_price_won_m2, 0)} 원/㎡`],
    ["주요 리스크 근거", (p) => (p.risk_reasons || []).map(esc).join(" · ")],
  ];

  el.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>비교 항목</th>
            ${items.map((p) => `<th>${esc(p.building_name || p.complex_key)}</th>`).join("")}
          </tr>
        </thead>
        <tbody>
          ${rows.map(([label, fn]) => `<tr><th>${label}</th>${items.map((p) => `<td>${fn(p)}</td>`).join("")}</tr>`).join("")}
        </tbody>
      </table>
    </div>
  `;
}

// 7. Evidence Tab
async function loadEvidence() {
  if (state.evidenceLoaded) return;
  const [model, maup, stats] = await Promise.all([
    fetchJSON("/api/v1/model/summary"),
    fetchJSON("/api/v1/spatial/maup"),
    fetchJSON("/api/v1/analysis/statistics"),
  ]);
  state.evidenceLoaded = true;

  document.getElementById("tbl-model-bench").innerHTML = `
    <table>
      <thead><tr><th>모델</th><th class="num">R²</th><th class="num">전체 MdAPE</th><th class="num">아파트</th><th class="num">연립다세대</th><th class="num">잔차 Moran's I</th></tr></thead>
      <tbody>
        ${model.temporal_holdout_2026_benchmark.map((r) => `
          <tr>
            <td><strong>${r.model}</strong></td><td class="num">${r.r2_log}</td><td class="num"><strong>${r.mdape_pct}%</strong></td>
            <td class="num">${r.apt_mdape_pct}%</td><td class="num">${r.villa_mdape_pct}%</td><td class="num">${r.resid_morans_i}</td>
          </tr>`).join("")}
      </tbody>
    </table>
  `;
  const cv = model.spatial_vs_random_cv_audit;
  const cal = model.conformal_calibration_2026;
  const tv = model.risk_tier_validation_2026;
  document.getElementById("box-cv-cal").innerHTML = `
    <div class="callout-card"><strong>Spatial Leakage 감사</strong><br/>Random 5-Fold <b>${cv.random_5fold_cv.mean_mdape_pct}%</b> vs 법정동 Spatial CV <b>${cv.spatial_block_legal_dong_5fold_cv.mean_mdape_pct}%</b> (<strong>+${cv.spatial_optimism_gap_mdape_pct}%p</strong> 낙관 편향)</div>
    <div class="callout-card"><strong>CQR 80% 보정 &amp; Zero-Lookahead 단조성</strong><br/>커버리지 ${fmt(cal.raw_quantile_coverage * 100, 1)}% → <b>${fmt(cal.calibrated_cqr_coverage_all * 100, 1)}%</b> (빌라 ${fmt(cal.calibrated_cqr_coverage_villa * 100, 1)}%)<br/>LOW <b>${tv.LOW.test_mdape_pct}%</b> &lt; MED <b>${tv.MEDIUM.test_mdape_pct}%</b> &lt; HIGH <b>${tv.HIGH.test_mdape_pct}%</b></div>
  `;

  document.getElementById("tbl-maup").innerHTML = `
    <table>
      <thead><tr><th>공간 단위 스펙</th><th class="num">Test R²</th><th class="num">Test MdAPE</th><th class="num">잔차 Moran's I</th><th class="num">미관측 셀</th></tr></thead>
      <tbody>
        ${maup.regression_comparison.map((r) => `
          <tr>
            <td><strong>${r.model_spec}</strong></td><td class="num">${r.test_r2_log}</td><td class="num">${r.test_mdape_pct}%</td>
            <td class="num">${r.resid_morans_i}</td><td class="num">${fmt(r.unseen_unit_rate_test * 100, 2)}%</td>
          </tr>`).join("")}
      </tbody>
    </table>
  `;
  const be = maup.unit_geometry_diagnostics.boundary_effect;
  const fl = maup.maup_flood_risk_sensitivity.admin_dong_vs_buffer_300m;
  document.getElementById("box-maup-notes").innerHTML = `
    <div class="callout-card"><strong>Boundary Effect &amp; H3 Res 9 기각</strong><br/>경계 200m 이내 <b>${fmt(be.within_200m_legal_boundary_pct * 100, 1)}%</b> · H3 Res 9 단일단지 셀 <b>${fmt(maup.unit_geometry_diagnostics.h3_res9.pct_units_single_complex * 100, 1)}%</b> (자기암기)</div>
    <div class="callout-card"><strong>침수 고위험 MAUP 뒤집힘</strong><br/>행정동 vs 300m Buffer Jaccard <b>${fl.high_risk_jaccard}</b> (<strong>${fmt((1 - fl.high_risk_jaccard) * 100, 1)}%</strong> 판정 불일치)</div>
  `;

  const keyTerms = ["log_land_price", "log_households", "building_age_10y", "is_direct", "subway_lines_500m", "log_dist_subway", "flood_buf300_pct", "in_flood_zone"];
  const rowsOls = stats.key_coefficients_exact.filter((r) => keyTerms.includes(r.term));
  document.getElementById("tbl-ols").innerHTML = `
    <table>
      <thead><tr><th>변수 (BUILDING_EXACT HC3 OLS, N=${stats.ols_exact_summary.n_obs.toLocaleString()})</th><th class="num">회귀계수 (β)</th><th class="num">HC3 t-stat</th><th class="num">p-value</th><th class="num">단위 변화당 가격 영향</th></tr></thead>
      <tbody>
        ${rowsOls.map((r) => `
          <tr>
            <td><code>${r.term}</code></td><td class="num">${r.coef}</td><td class="num">${r.t_stat}</td>
            <td class="num">${r.p_value < 1e-4 ? r.p_value.toExponential(1) : r.p_value.toFixed(4)}</td>
            <td class="num"><span class="badge ${r.pct_effect_per_unit >= 0 ? "badge-pass" : "badge-fail"}">${r.pct_effect_per_unit > 0 ? "+" : ""}${r.pct_effect_per_unit}%</span></td>
          </tr>`).join("")}
      </tbody>
    </table>
  `;
}

// 8. Grounded AI Agent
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
    .map((t) => `<span class="tool-tag">${esc(t.tool)}(${esc(JSON.stringify(t.args))})</span>`)
    .join("");
  card.innerHTML = `
    <div class="q">Q. ${esc(q)}</div>
    <div class="tool-tags">
      <span class="badge ${resp.grounded ? "badge-pass" : "badge-fail"}">${resp.grounded ? "GROUNDED (검증 근거 기반)" : "REFUSED (범위 외 거절)"}</span>
      ${toolsHtml || '<span class="tool-tag">no_tool_called</span>'}
    </div>
    <div class="a">${esc(resp.answer)}</div>
    <details>
      <summary style="cursor:pointer;font-size:12.5px;color:var(--ink-subtle);">호출된 Tool 원본 검증 데이터(JSON) 보기</summary>
      <pre>${esc(JSON.stringify(resp.evidence, null, 2))}</pre>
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

loadOverview();
runSearch();
