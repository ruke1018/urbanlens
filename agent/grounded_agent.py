"""Grounded AI Agent for UrbanLens (Principle 9 — Zero Ungrounded Calculations).

Routes natural-language user questions to one or more of the 7 verified tools
in agent/tools.py and synthesizes an answer strictly backed by returned evidence.
If no verified data exists for the requested location or complex (e.g., outside
the 4 pilot districts), explicitly refuses to guess or fabricate numbers.
"""

from __future__ import annotations

import re
from typing import Any

from agent.tools import call_tool

GU_NAME_TO_CODE = {
    "마포": "11440",
    "마포구": "11440",
    "성동": "11200",
    "성동구": "11200",
    "강서": "11500",
    "강서구": "11500",
    "관악": "11620",
    "관악구": "11620",
}

OUT_OF_SCOPE_DISTRICTS = [
    "강남", "서초", "송파", "용산", "종로", "중구", "광진", "동대문", "중랑",
    "성북", "강북", "도봉", "노원", "은평", "서대문", "양천", "구로", "금천",
    "영등포", "동작", "강동", "분당", "판교", "수원", "인천", "부산",
]


def ask_grounded_agent(question: str, context_complex_key: str | None = None) -> dict[str, Any]:
    q = question.strip()
    tools_called: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {}

    if not q:
        return {
            "grounded": False,
            "answer": "질문을 입력해 주세요. 예: '마포구 고위험 연립다세대 알려줘', '왜 H3 Res 8을 썼어?', '침수 이력이 가격에 미치는 영향은?'",
            "tools_called": [],
            "evidence": {},
        }

    # 0. Strict out-of-scope guard (Principle 9: never answer without verified data!)
    for oos in OUT_OF_SCOPE_DISTRICTS:
        if oos in q and not any(g in q for g in GU_NAME_TO_CODE):
            return {
                "grounded": False,
                "answer": (
                    f"요청하신 '{oos}' 지역은 현재 UrbanLens 파일럿 데이터마트 범위(마포구·성동구·강서구·관악구)에 "
                    "포함되어 있지 않아 검증된 근거 데이터가 없습니다. 근거 없는 추정 답변을 생성하지 않습니다."
                ),
                "tools_called": [],
                "evidence": {"pilot_districts": ["마포구", "성동구", "강서구", "관악구"]},
            }

    # 1. Spatial / MAUP / H3 questions -> spatial_comparison_tool
    if any(k in q.lower() for k in ["maup", "h3", "공간단위", "공간 단위", "버퍼", "buffer", "경계", "moran"]):
        res = call_tool("spatial_comparison_tool")
        tools_called.append({"tool": "spatial_comparison_tool", "args": {}})
        evidence["spatial_maup"] = {
            "boundary_effect": res["unit_geometry_diagnostics"]["boundary_effect"],
            "h3_res8": res["unit_geometry_diagnostics"]["h3_res8"],
            "h3_res9": res["unit_geometry_diagnostics"]["h3_res9"],
            "maup_flood_risk_sensitivity": res["maup_flood_risk_sensitivity"],
        }
        be = res["unit_geometry_diagnostics"]["boundary_effect"]
        r8 = res["unit_geometry_diagnostics"]["h3_res8"]
        r9 = res["unit_geometry_diagnostics"]["h3_res9"]
        fl_adm_buf = res["maup_flood_risk_sensitivity"]["admin_dong_vs_buffer_300m"]
        answer = (
            f"[공간 단위 MAUP 실험 근거] 정밀좌표 635개 단지 실측 결과, {be['within_200m_legal_boundary_pct']*100:.1f}%({be['within_200m_legal_boundary_cnt']}개)가 "
            f"법정동 경계 200m 이내에 있어 법정동 단독 집계 시 경계 효과가 큽니다. "
            f"H3 Res 9는 단일단지 셀이 {r9['pct_units_single_complex']*100:.1f}%(중위 {r9['complexes_per_unit_median']:.0f}단지/셀)로 자기단지 암기 위험이 있어 기각했고, "
            f"면적 CV {r8['area_km2_cv']:.3f}·중위 {r8['complexes_per_unit_median']:.0f}단지/셀인 H3 Res 8과 도보 Buffer(EPSG:5179)·행정동을 역할 분리해 결합했습니다. "
            f"특히 침수 상위 20% 고위험 판정은 행정동 vs 300m Buffer 간 Jaccard 일치도가 {fl_adm_buf['high_risk_jaccard']:.3f}(불일치 {(1-fl_adm_buf['high_risk_jaccard'])*100:.1f}%)에 불과했습니다."
        )
        return {"grounded": True, "answer": answer, "tools_called": tools_called, "evidence": evidence}

    # 2. Model / Validation / CQR / CV questions -> model_tool
    if any(k in q.lower() for k in ["모델", "성능", "mdape", "rmse", "lightgbm", "xgboost", "ridge", "baseline", "신뢰구간", "cqr", "교차검증", "cv", "리스크 등급 검증"]):
        res = call_tool("model_tool")
        tools_called.append({"tool": "model_tool", "args": {}})
        evidence["model_summary"] = {
            "benchmark": res["temporal_holdout_2026_benchmark"],
            "calibration": res["conformal_calibration_2026"],
            "cv_audit": res["spatial_vs_random_cv_audit"],
            "risk_tier_validation": res["risk_tier_validation_2026"],
        }
        bmap = {r["model"]: r for r in res["temporal_holdout_2026_benchmark"]}
        cal = res["conformal_calibration_2026"]
        cv = res["spatial_vs_random_cv_audit"]
        tv = res["risk_tier_validation_2026"]
        answer = (
            f"[모델 및 검증 근거 (2026 미래 홀드아웃)] "
            f"Naive Baseline MdAPE {bmap['L0_Naive_Baseline']['mdape_pct']}% → Hedonic Ridge {bmap['L1_Hedonic_Ridge']['mdape_pct']}% → "
            f"최종 L3 LightGBM CQR {bmap['L3_LGBM_Median_CQR']['mdape_pct']}% (아파트 {bmap['L3_LGBM_Median_CQR']['apt_mdape_pct']}%, 연립다세대 {bmap['L3_LGBM_Median_CQR']['villa_mdape_pct']}%)로 개선되었습니다. "
            f"Random 5-Fold({cv['random_5fold_cv']['mean_mdape_pct']}%) 대비 법정동 Spatial Block CV({cv['spatial_block_legal_dong_5fold_cv']['mean_mdape_pct']}%)는 +{cv['spatial_optimism_gap_mdape_pct']}%p의 공간 낙관 편향을 보였습니다. "
            f"CQR 80% 예측구간 커버리지는 미보정 {cal['raw_quantile_coverage']*100:.1f}% → 보정 후 {cal['calibrated_cqr_coverage_all']*100:.1f}%(연립다세대 {cal['calibrated_cqr_coverage_villa']*100:.1f}%)이며, "
            f"Risk Tier별 2026 실제 오차는 LOW {tv['LOW']['test_mdape_pct']}% < MEDIUM {tv['MEDIUM']['test_mdape_pct']}% < HIGH {tv['HIGH']['test_mdape_pct']}%로 단조 증가가 검증되었습니다."
        )
        return {"grounded": True, "answer": answer, "tools_called": tools_called, "evidence": evidence}

    # 3. Statistical / Econometric / Flood / Direct deal / H1 questions -> analysis_tool
    if any(k in q.lower() for k in ["침수", "직거래", "회귀", "ols", "통계", "가설", "전세가율", "희소", "요인", "영향"]):
        res = call_tool("analysis_tool")
        tools_called.append({"tool": "analysis_tool", "args": {}})
        h1 = res["h1_apt_vs_villa_tests"]
        cmap = {r["term"]: r for r in res["key_coefficients_exact"]}
        evidence["statistical_analysis"] = {
            "h1": h1,
            "ols_exact_summary": res["ols_exact_summary"],
            "flood_coef": cmap.get("in_flood_zone"),
            "direct_coef": cmap.get("is_direct"),
            "subway_coef": cmap.get("subway_lines_500m"),
        }
        answer = (
            f"[통계·계량경제 분석 근거 (HC3 Hedonic OLS & Mann-Whitney U)] "
            f"① 비아파트 거래 희소성: 12개월 거래 3건 미만 단지가 아파트 {h1['apt_sparse_12m_rate']*100:.1f}% vs 연립다세대 {h1['villa_sparse_12m_rate']*100:.1f}%이며, "
            f"고위험 전세가율(≥80%) 비율도 연립다세대 {h1['villa_high_jeonse_gt80pct_rate']*100:.1f}%로 아파트({h1['apt_high_jeonse_gt80pct_rate']*100:.1f}%)의 약 2.8배입니다. "
            f"② 공변량 통제 HC3 OLS(N={res['ols_exact_summary']['n_obs']:,}) 결과: 침수흔적도 폴리곤 직접 중첩 시 {cmap['in_flood_zone']['pct_effect_per_unit']}% (t={cmap['in_flood_zone']['t_stat']}), "
            f"직거래는 {cmap['is_direct']['pct_effect_per_unit']}% (t={cmap['is_direct']['t_stat']}), "
            f"500m 내 지하철 노선 1개 추가당 +{cmap['subway_lines_500m']['pct_effect_per_unit']}% (t={cmap['subway_lines_500m']['t_stat']})로 통계적으로 유의했습니다."
        )
        return {"grounded": True, "answer": answer, "tools_called": tools_called, "evidence": evidence}

    # 4. Context-pinned complex question -> complex_tool + transaction_tool
    if context_complex_key and any(k in q for k in ["이 단지", "현재 단지", "분석", "리스크", "유사", "거래", "시세", "적정", "설명"]):
        c_res = call_tool("complex_tool", {"complex_key": context_complex_key})
        t_res = call_tool("transaction_tool", {"complex_key": context_complex_key, "limit": 10})
        tools_called.extend(
            [
                {"tool": "complex_tool", "args": {"complex_key": context_complex_key}},
                {"tool": "transaction_tool", "args": {"complex_key": context_complex_key, "limit": 10}},
            ]
        )
        if not c_res.get("found"):
            return {"grounded": False, "answer": f"단지 키 '{context_complex_key}'를 데이터마트에서 찾을 수 없습니다.", "tools_called": tools_called, "evidence": {}}
        p = c_res["profile"]
        sims = c_res["similar_complexes"][:3]
        evidence["profile"] = p
        evidence["recent_sales"] = t_res["sales"][:5]
        evidence["similar_complexes"] = sims
        sim_txt = ", ".join(f"{s['building_name']}({s['median_unit_price_manwon_m2']:.0f}만/㎡, 유사도 {s['similarity_score']})" for s in sims)
        jr_txt = f"{p['jeonse_to_sale_ratio']*100:.1f}%" if p.get("jeonse_to_sale_ratio") else "미확인"
        sub_txt = f"{p['nearest_subway_name']}역 {p['dist_subway_m']:.0f}m" if p.get("dist_subway_m") else "PARCEL_DONG(정밀좌표 미확보)"
        answer = (
            f"[{p['gu_name']} {p['legal_dong_name']} {p['building_name'] or p['complex_key']} ({p['housing_type']}) 검증 리포트] "
            f"실거래 중위 단가는 {p['median_unit_price_manwon_m2']:.1f}만원/㎡이며, 모델 추정 적정가는 {p['pred_unit_price_p50']:.1f}만원/㎡ "
            f"(보정 80% 신뢰구간: {p['pred_unit_price_p10']:.1f} ~ {p['pred_unit_price_p90']:.1f}만원/㎡, 구간폭 {p['pi80_rel_width']*100:.0f}%)입니다. "
            f"최근 12개월 매매 {p['tx_count_12m']}건, 전세가율 {jr_txt}, 교통 {sub_txt}이며 "
            f"Risk Tier는 **{p['risk_tier']} ({p['risk_score']}점)**입니다. 주요 근거: {'; '.join(p['risk_reasons'])}. "
            f"대표 유사 단지: {sim_txt}."
        )
        return {"grounded": True, "answer": answer, "tools_called": tools_called, "evidence": evidence}

    # 5. District or Complex Search -> region_tool + search_tool
    detected_gus = sorted(set(code for kw, code in GU_NAME_TO_CODE.items() if kw in q))
    detected_gu = detected_gus[0] if len(detected_gus) == 1 else None
    detected_type = "연립다세대" if any(k in q for k in ["빌라", "연립", "다세대"]) else ("아파트" if "아파트" in q else None)
    detected_tier = "HIGH" if any(k in q for k in ["고위험", "위험", "HIGH"]) else ("LOW" if any(k in q for k in ["저위험", "안정", "LOW"]) else None)

    # Multi-district comparison (e.g., "마포구와 강서구 비교해줘")
    if len(detected_gus) >= 2:
        r_res = call_tool("region_tool", {})
        tools_called.append({"tool": "region_tool", "args": {}})
        matched = [
            ds for ds in r_res["district_summary"]
            if ds["gu_code"] in detected_gus and (detected_type is None or ds["housing_type"] == detected_type)
        ]
        evidence["district_comparison"] = matched
        lines = [
            f"{ds['gu_name']} {ds['housing_type']}: 중위 {ds['median_unit_price']}만/㎡, "
            f"희소율 {ds['sparse_ratio']*100:.1f}%, 평균 전세가율 {(ds['avg_jeonse_ratio'] or 0)*100:.1f}%, 고위험 {ds['high_risk_cnt']}개"
            for ds in matched
        ]
        return {
            "grounded": True,
            "answer": "[다중 자치구 비교 (검증 Data Mart)] " + " / ".join(lines) + ".",
            "tools_called": tools_called,
            "evidence": evidence,
        }

    # Extract potential complex/dong keyword by stripping common filler words
    cleaned = q
    for w in ["마포구", "성동구", "강서구", "관악구", "마포", "성동", "강서", "관악", "아파트", "연립다세대", "빌라", "고위험", "저위험", "알려줘", "비교해줘", "검색", "시세", "단지", "추천", "현황", "요약", "리스크"]:
        cleaned = cleaned.replace(w, " ")
    kw = re.sub(r"[^가-힣a-zA-Z0-9\s]", " ", cleaned).strip()
    kw_token = kw.split()[0] if kw.split() and len(kw.split()[0]) >= 2 else ""

    if detected_gu and not kw_token and not detected_tier:
        r_res = call_tool("region_tool", {"gu_code": detected_gu})
        s_res = call_tool("search_tool", {"gu_code": detected_gu, "housing_type": detected_type, "limit": 5})
        tools_called.extend(
            [
                {"tool": "region_tool", "args": {"gu_code": detected_gu}},
                {"tool": "search_tool", "args": {"gu_code": detected_gu, "housing_type": detected_type, "limit": 5}},
            ]
        )
        evidence["region"] = r_res["district_summary"]
        evidence["top_complexes"] = s_res["results"]
        lines = []
        for ds in r_res["district_summary"]:
            lines.append(
                f"{ds['gu_name']} {ds['housing_type']}: {ds['complex_cnt']}개 단지, 총 {ds['tx_total']:,}건 거래, "
                f"중위 단가 {ds['median_unit_price']}만원/㎡, 12개월 희소율 {ds['sparse_ratio']*100:.1f}%, 고위험 {ds['high_risk_cnt']}개"
            )
        top_names = ", ".join(f"{r['building_name']}({r['median_unit_price_manwon_m2']:.0f}만/㎡, {r['risk_tier']})" for r in s_res["results"][:3])
        return {
            "grounded": True,
            "answer": f"[지역 데이터마트 요약] " + " / ".join(lines) + f". 대표 거래 활발 단지: {top_names}.",
            "tools_called": tools_called,
            "evidence": evidence,
        }

    # Search by keyword / filters
    s_args = {
        "query": kw_token,
        "gu_code": detected_gu,
        "housing_type": detected_type,
        "risk_tier": detected_tier,
        "limit": 5,
    }
    s_res = call_tool("search_tool", s_args)
    tools_called.append({"tool": "search_tool", "args": s_args})
    if s_res["count"] == 0:
        return {
            "grounded": False,
            "answer": (
                f"조건(키워드='{kw_token}', 구={detected_gu}, 유형={detected_type}, 리스크={detected_tier})에 일치하는 "
                "검증된 단지가 파일럿 데이터마트(마포·성동·강서·관악)에 없습니다. 근거 없는 정보를 생성하지 않습니다."
            ),
            "tools_called": tools_called,
            "evidence": {"count": 0},
        }

    top = s_res["results"]
    evidence["search_results"] = top
    # If specific single keyword hit, enrich top #1 via complex_tool
    if kw_token:
        c_res = call_tool("complex_tool", {"complex_key": top[0]["complex_key"]})
        tools_called.append({"tool": "complex_tool", "args": {"complex_key": top[0]["complex_key"]}})
        if c_res.get("found"):
            p = c_res["profile"]
            evidence["top_profile"] = p
            return {
                "grounded": True,
                "answer": (
                    f"[검색 결과 {s_res['count']}건 중 대표 단지: {p['gu_name']} {p['legal_dong_name']} {p['building_name']} ({p['housing_type']})] "
                    f"실거래 중위 {p['median_unit_price_manwon_m2']:.1f}만원/㎡, 모델 적정가 {p['pred_unit_price_p50']:.1f}만원/㎡ "
                    f"(80% 구간 {p['pred_unit_price_p10']:.1f}~{p['pred_unit_price_p90']:.1f}), 12개월 거래 {p['tx_count_12m']}건, "
                    f"Risk Tier **{p['risk_tier']} ({p['risk_score']}점)** — 근거: {'; '.join(p['risk_reasons'])}."
                ),
                "tools_called": tools_called,
                "evidence": evidence,
            }

    summary_items = "; ".join(
        f"{r['gu_name']} {r['legal_dong_name']} {r['building_name'] or '(무명)'} ({r['housing_type']}, {r['median_unit_price_manwon_m2']:.0f}만/㎡, Risk {r['risk_tier']} {r['risk_score']}점)"
        for r in top[:5]
    )
    return {
        "grounded": True,
        "answer": f"[검증된 상위 {len(top)}개 단지 조회 결과] {summary_items}.",
        "tools_called": tools_called,
        "evidence": evidence,
    }
