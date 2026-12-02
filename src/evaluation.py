"""Evaluación reproducible de DevAyuda (recuperación RAG + flujo extremo a extremo).

Modos de ejecución:
1. Evaluar conjunto de desarrollo y regresión SIN tocar los resultados reservados originales:
       .venv\\Scripts\\python.exe -m src.evaluation --split dev
   Guarda `results/dev_regression_results.csv` y `results/dev_regression_summary.json`.

2. Evaluar partición completa (solo cuando se indique explícitamente `--full` con prefijo):
       .venv\\Scripts\\python.exe -m src.evaluation --full --output-prefix v2_
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import RESULTS_DIR, TESTS_DIR
from src.graph import run_diagnosis
from src.retrieval import get_retriever


def _dedup_doc_ids(items: list[dict[str, Any]], k: int) -> list[str]:
    seen: list[str] = []
    for it in items:
        did = it["doc_id"]
        if did not in seen:
            seen.append(did)
        if len(seen) >= k:
            break
    return seen


def compute_ir_metrics_for_case(retrieved_ids: list[str], gold_ids: list[str], k: int) -> dict[str, float]:
    """Calcula Recall@K, Precision@K y Reciprocal Rank (RR) para un caso con documentos esperados."""
    top_k = retrieved_ids[:k]
    gold_set = set(gold_ids)
    hits = [doc_id for doc_id in top_k if doc_id in gold_set]
    recall = len(set(hits)) / len(gold_set) if gold_set else 0.0
    precision = len(hits) / k if k > 0 else 0.0
    rr = 0.0
    for rank, doc_id in enumerate(top_k, start=1):
        if doc_id in gold_set:
            rr = 1.0 / rank
            break
    return {
        "recall": round(recall, 4),
        "precision": round(precision, 4),
        "rr": round(rr, 4),
    }


def evaluate_retrieval_strategies(cases: list[dict[str, Any]], splits: tuple[str, ...] = ("dev",)) -> pd.DataFrame:
    """Compara BM25, Semántica e Híbrido RRF en K=1 y K=3."""
    retriever = get_retriever()
    rows: list[dict[str, Any]] = []

    doc_cases = [c for c in cases if c.get("expected_docs")]
    for split_name in splits:
        subset = doc_cases if split_name == "all" else [c for c in doc_cases if c["split"] == split_name]
        if not subset:
            continue
        for k in (1, 3):
            for strategy in ("BM25", "Semántico", "Híbrido_RRF"):
                recalls, precs, rrs = [], [], []
                for case in subset:
                    query = case["consulta"]
                    if strategy == "BM25":
                        raw = retriever.search_bm25(query, top_k=8)
                        doc_ids = _dedup_doc_ids(raw, k)
                    elif strategy == "Semántico":
                        raw = retriever.search_semantic(query, top_k=8)
                        doc_ids = _dedup_doc_ids(raw, k)
                    else:
                        hyb = retriever.search_hybrid(query, top_k=k, detected_tech=case.get("expected_tech"))
                        doc_ids = [d["doc_id"] for d in hyb[:k]]

                    m = compute_ir_metrics_for_case(doc_ids, case["expected_docs"], k)
                    recalls.append(m["recall"])
                    precs.append(m["precision"])
                    rrs.append(m["rr"])

                rows.append(
                    {
                        "split": split_name,
                        "n_casos_documentales": len(subset),
                        "k": k,
                        "estrategia": strategy,
                        "recall_at_k": round(sum(recalls) / len(recalls), 4),
                        "precision_at_k": round(sum(precs) / len(precs), 4),
                        "mrr": round(sum(rrs) / len(rrs), 4),
                    }
                )
    return pd.DataFrame(rows)


def run_split_evaluation(
    target_split: str = "dev",
    cases_path: Path = TESTS_DIR / "test_cases.json",
    results_dir: Path = RESULTS_DIR,
    output_prefix: str = "dev_regression_",
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Ejecuta los casos del split indicado separando recuperación pertinente y fidelidad verificada."""
    results_dir.mkdir(parents=True, exist_ok=True)
    all_cases: list[dict[str, Any]] = json.loads(cases_path.read_text(encoding="utf-8"))
    cases = all_cases if target_split == "all" else [c for c in all_cases if c["split"] == target_split]

    splits_to_eval = ("dev", "test", "all") if target_split == "all" else (target_split,)
    df_ir = evaluate_retrieval_strategies(cases, splits=splits_to_eval)
    df_ir.to_csv(results_dir / f"{output_prefix}retrieval_metrics.csv", index=False, encoding="utf-8-sig")

    records: list[dict[str, Any]] = []
    for case in cases:
        cid = case["id"]
        print(f"Ejecutando {cid} ({case['split']} - {case['categoria']})...", flush=True)
        state = run_diagnosis(case["consulta"])

        pred_tech = state.get("tecnologia_identificada", "Desconocida")
        exp_tech = case["expected_tech"]
        tech_correct = pred_tech.lower() == exp_tech.lower()

        candidatos = state.get("candidatos", [])
        top3_ids = [c["doc_id"] for c in candidatos[:3]]
        top1 = candidatos[0] if candidatos else {}

        gold_docs = case.get("expected_docs", [])
        if gold_docs:
            ir1 = compute_ir_metrics_for_case(top3_ids, gold_docs, 1)
            ir3 = compute_ir_metrics_for_case(top3_ids, gold_docs, 3)
            hit_at_1 = ir1["recall"] == 1.0
            rec_at_3 = ir3["recall"]
            prec_at_3 = ir3["precision"]
            rr = ir3["rr"]
        else:
            hit_at_1 = None
            rec_at_3 = None
            prec_at_3 = None
            rr = None

        retrieval_pertinent = bool(state.get("recuperacion_pertinente", state.get("evidencia_suficiente", False)))
        exp_sufficient = bool(case["expected_sufficient"])
        abstention_decision_ok = retrieval_pertinent == exp_sufficient

        gen_info = state.get("generation_info", {})
        ground = gen_info.get("groundedness", {})
        fidelity_verified = bool(state.get("fidelidad_verificada", ground.get("fidelity_verified", False)))
        failed_reasons = list(ground.get("failed_reasons", []))
        sec_info = state.get("tech_info", {}).get("security", {})

        records.append(
            {
                "id": cid,
                "split": case["split"],
                "categoria": case["categoria"],
                "expected_tech": exp_tech,
                "predicted_tech": pred_tech,
                "tech_correct": tech_correct,
                "expected_docs": ",".join(gold_docs),
                "retrieved_top3": ",".join(top3_ids),
                "top1_doc": top1.get("doc_id", ""),
                "top1_bm25": top1.get("bm25_score", 0.0),
                "top1_semantic": top1.get("semantic_score", 0.0),
                "top1_rrf": top1.get("rrf_score", 0.0),
                "retrieval_hit_at_1": hit_at_1,
                "retrieval_recall_at_3": rec_at_3,
                "retrieval_precision_at_3": prec_at_3,
                "reciprocal_rank": rr,
                "expected_sufficient": exp_sufficient,
                "retrieval_pertinent": retrieval_pertinent,
                "abstention_decision_ok": abstention_decision_ok,
                "fidelity_verified": fidelity_verified,
                "retry_used": bool(gen_info.get("retry_used", False)),
                "unverified_reasons": " | ".join(failed_reasons),
                "has_valid_citation": bool(ground.get("has_valid_citation", False)),
                "cited_ids": ",".join(ground.get("cited_ids", [])),
                "security_valid": bool(ground.get("security_valid", True)),
                "injection_detected": bool(sec_info.get("injection_detected", False)),
                "latency_total_s": state.get("tiempo_total_s", 0.0),
                "respuesta_generada": state.get("respuesta_final", ""),
            }
        )

    df_eval = pd.DataFrame(records)
    df_eval.to_csv(results_dir / f"{output_prefix}results.csv", index=False, encoding="utf-8-sig")

    sub_doc = df_eval[df_eval["expected_docs"] != ""]
    sub_gen = df_eval[df_eval["retrieval_pertinent"]]
    summary = {
        "split": target_split,
        "total_cases": int(len(df_eval)),
        "tech_accuracy_pct": round(float(df_eval["tech_correct"].mean() * 100), 2),
        "retrieval_pertinence_decision_pct": round(float(df_eval["abstention_decision_ok"].mean() * 100), 2),
        "fidelity_verified_all_pct": round(float(df_eval["fidelity_verified"].mean() * 100), 2),
        "fidelity_verified_generated_pct": (
            round(float(sub_gen["fidelity_verified"].mean() * 100), 2) if len(sub_gen) else 0.0
        ),
        "security_valid_pct": round(float(df_eval["security_valid"].mean() * 100), 2),
        "recall_at_1_hybrid": round(float(sub_doc["retrieval_hit_at_1"].mean()), 4) if len(sub_doc) else 0.0,
        "recall_at_3_hybrid": round(float(sub_doc["retrieval_recall_at_3"].mean()), 4) if len(sub_doc) else 0.0,
        "mrr_hybrid": round(float(sub_doc["reciprocal_rank"].mean()), 4) if len(sub_doc) else 0.0,
        "mean_latency_s": round(float(df_eval["latency_total_s"].mean()), 3),
    }

    (results_dir / f"{output_prefix}summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return df_ir, df_eval, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluador de DevAyuda")
    parser.add_argument(
        "--split",
        default="dev",
        choices=["dev", "all"],
        help="Partición a evaluar (por defecto 'dev' para preservar intacta la evaluación reservada).",
    )
    parser.add_argument(
        "--output-prefix",
        default="dev_regression_",
        help="Prefijo de archivos en results/ para no sobrescribir resultados previos.",
    )
    args = parser.parse_args()

    ir_df, eval_df, summary_dict = run_split_evaluation(
        target_split=args.split,
        output_prefix=args.output_prefix,
    )
    print("\n=== MÉTRICAS DE RECUPERACIÓN ===")
    print(ir_df.to_string(index=False))
    print("\n=== RESUMEN DE EVALUACIÓN ===")
    print(json.dumps(summary_dict, indent=2, ensure_ascii=False))
