# -*- coding: utf-8 -*-
"""历史 BOM Top20 冷启动挖掘 → 候选池（不覆盖已发布版本）。"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Set

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.standard_module import AiModuleCandidate
from app.services.standard_module.category import normalize_category


class ModuleExtractService:
    """从终验通过 / 出货靠前项目的已发布 BOM 聚类生成候选。"""

    DEFAULT_YEARS = 5
    DEFAULT_TOP_N = 20

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def extract(
        self,
        *,
        actor_id: Optional[int] = None,
        project_ids: Optional[Sequence[int]] = None,
        top_n: int = DEFAULT_TOP_N,
        years: int = DEFAULT_YEARS,
        job_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        selected = list(project_ids) if project_ids else self._select_top_projects(top_n, years)
        if not selected:
            return {
                "modules": 0,
                "candidates": 0,
                "project_ids": [],
                "message": "暂无可挖掘的终验/出货项目 BOM",
            }

        bom_rows = self._load_released_bom_items(selected)
        if not bom_rows:
            return {
                "modules": 0,
                "candidates": 0,
                "project_ids": selected,
                "message": "选定项目暂无已发布 BOM 明细",
            }

        clusters = self._cluster_rows(bom_rows)
        job = job_id or f"extract-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        created = 0
        for cluster in clusters:
            cand = AiModuleCandidate(
                tenant_id=self.tenant_id,
                job_id=job,
                candidate_json=cluster["candidate"],
                source_projects_json=cluster["source_projects"],
                source_bom_items_json=cluster["source_bom_items"],
                support_count=cluster["support_count"],
                similarity=Decimal(str(cluster["similarity"])),
                status="PENDING",
                target_module_id=None,
                reviewed_by=None,
            )
            self.db.add(cand)
            created += 1

        # 兼容旧接口：仍可同步 upsert 模块摘要（不触碰已发布版本内容）
        synced = self._upsert_module_summaries(clusters, actor_id)
        self.db.commit()
        return {
            "modules": synced,
            "candidates": created,
            "project_ids": selected,
            "job_id": job,
            "message": f"挖掘产生 {created} 个候选，同步模块摘要 {synced} 条",
        }

    def _select_top_projects(self, top_n: int, years: int) -> List[int]:
        since = (date.today() - timedelta(days=365 * max(years, 1))).isoformat()
        # 终验通过项目优先，其次按出货/交付日期靠前
        sql = text(
            """
            SELECT DISTINCT p.id AS project_id
            FROM projects p
            LEFT JOIN acceptance_orders ao
              ON ao.project_id = p.id
             AND ao.acceptance_type = 'FINAL'
             AND ao.overall_result = 'PASSED'
             AND (ao.tenant_id = :tenant_id OR ao.tenant_id IS NULL)
            WHERE (p.tenant_id = :tenant_id OR p.tenant_id IS NULL)
              AND (
                    ao.id IS NOT NULL
                 OR COALESCE(p.actual_end_date, p.planned_end_date) IS NOT NULL
                 OR p.stage IN ('S8', 'S9', 'CLOSED')
              )
              AND COALESCE(p.actual_end_date, p.planned_end_date, ao.updated_at, p.updated_at)
                  >= :since
            ORDER BY
              CASE WHEN ao.id IS NOT NULL THEN 0 ELSE 1 END,
              COALESCE(p.actual_end_date, p.planned_end_date, date(ao.updated_at), date(p.updated_at)) DESC
            LIMIT :top_n
            """
        )
        try:
            rows = self.db.execute(
                sql, {"tenant_id": self.tenant_id, "since": since, "top_n": top_n}
            ).all()
            return [int(r[0]) for r in rows]
        except Exception:  # noqa: BLE001 - 兼容缺列的测试库
            fallback = text(
                """
                SELECT id FROM projects
                WHERE (tenant_id = :tenant_id OR tenant_id IS NULL)
                ORDER BY id DESC LIMIT :top_n
                """
            )
            rows = self.db.execute(
                fallback, {"tenant_id": self.tenant_id, "top_n": top_n}
            ).all()
            return [int(r[0]) for r in rows]

    def _load_released_bom_items(self, project_ids: Sequence[int]) -> List[Dict[str, Any]]:
        if not project_ids:
            return []
        placeholders = ",".join(f":p{i}" for i in range(len(project_ids)))
        params: Dict[str, Any] = {
            "tenant_id": self.tenant_id,
            **{f"p{i}": pid for i, pid in enumerate(project_ids)},
        }
        sql = text(
            f"""
            SELECT bi.id, bi.material_code, bi.material_name, bi.specification,
                   bi.source_type, bi.unit_price, bi.quantity, bi.item_no,
                   bi.parent_item_id, bh.project_id, bh.status AS bom_status
            FROM bom_items bi
            JOIN bom_headers bh ON bh.id = bi.bom_id
            WHERE bh.project_id IN ({placeholders})
              AND UPPER(COALESCE(bh.status, '')) IN ('RELEASED', 'APPROVED', 'ACTIVE', 'PUBLISHED')
              AND (bh.tenant_id = :tenant_id OR bh.tenant_id IS NULL)
              AND (bi.tenant_id = :tenant_id OR bi.tenant_id IS NULL)
              AND bi.material_name IS NOT NULL AND bi.material_name != ''
            ORDER BY bh.project_id, bi.item_no
            """
        )
        try:
            rows = self.db.execute(sql, params).mappings().all()
        except Exception:  # noqa: BLE001
            # 测试库可能无 status 枚举，退化为任意 BOM
            sql2 = text(
                f"""
                SELECT bi.id, bi.material_code, bi.material_name, bi.specification,
                       bi.source_type, bi.unit_price, bi.quantity, bi.item_no,
                       bi.parent_item_id, bh.project_id, bh.status AS bom_status
                FROM bom_items bi
                JOIN bom_headers bh ON bh.id = bi.bom_id
                WHERE bh.project_id IN ({placeholders})
                  AND (bh.tenant_id = :tenant_id OR bh.tenant_id IS NULL)
                  AND bi.material_name IS NOT NULL AND bi.material_name != ''
                ORDER BY bh.project_id, bi.item_no
                LIMIT 2000
                """
            )
            rows = self.db.execute(sql2, params).mappings().all()
        return [dict(r) for r in rows]

    def _cluster_rows(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        buckets: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            key = self._cluster_key(row)
            if not key:
                continue
            bucket = buckets.get(key)
            if not bucket:
                bucket = {
                    "key": key,
                    "names": set(),
                    "codes": set(),
                    "projects": set(),
                    "bom_ids": [],
                    "prices": [],
                    "samples": [],
                }
                buckets[key] = bucket
            bucket["names"].add(str(row.get("material_name") or ""))
            if row.get("material_code"):
                bucket["codes"].add(str(row["material_code"]))
            if row.get("project_id"):
                bucket["projects"].add(int(row["project_id"]))
            bucket["bom_ids"].append(int(row["id"]))
            if row.get("unit_price") is not None:
                try:
                    bucket["prices"].append(float(row["unit_price"] or 0))
                except (TypeError, ValueError):
                    pass
            if len(bucket["samples"]) < 8:
                bucket["samples"].append(
                    {
                        "material_name": row.get("material_name"),
                        "material_code": row.get("material_code"),
                        "qty": float(row.get("quantity") or 0),
                        "unit_price": float(row.get("unit_price") or 0),
                    }
                )

        clusters: List[Dict[str, Any]] = []
        for bucket in buckets.values():
            support = len(bucket["projects"]) or 1
            name = self._pick_name(bucket["names"])
            category = self._guess_category(name, bucket["names"])
            avg_price = (
                sum(bucket["prices"]) / len(bucket["prices"]) if bucket["prices"] else 0.0
            )
            similarity = min(1.0, 0.4 + 0.1 * support)
            candidate = {
                "module_name": name[:100],
                "category": category,
                "description": f"由 {support} 个历史项目 BOM 聚类得到的候选模块",
                "typical_components": bucket["samples"],
                "ref_cost": round(avg_price, 2),
                "function_tokens": self._tokens(name),
            }
            clusters.append(
                {
                    "candidate": candidate,
                    "source_projects": sorted(bucket["projects"]),
                    "source_bom_items": bucket["bom_ids"][:200],
                    "support_count": support,
                    "similarity": round(similarity, 4),
                }
            )
        clusters.sort(key=lambda c: (-c["support_count"], -c["similarity"]))
        return clusters[:40]

    def _upsert_module_summaries(
        self, clusters: List[Dict[str, Any]], actor_id: Optional[int]
    ) -> int:
        from app.models.standard_module import AiStandardModule

        saved = 0
        now = datetime.now()
        for cluster in clusters:
            cand = cluster["candidate"]
            name = cand["module_name"]
            exists = (
                self.db.query(AiStandardModule)
                .filter(
                    AiStandardModule.tenant_id == self.tenant_id,
                    AiStandardModule.module_name == name,
                )
                .first()
            )
            comps = json.dumps(cand.get("typical_components") or [], ensure_ascii=False)
            if exists:
                # 仅更新摘要统计，不改 current_version / 已发布内容
                exists.category = normalize_category(cand.get("category")) or exists.category
                exists.description = cand.get("description") or exists.description
                exists.typical_components = comps
                try:
                    exists.ref_cost = Decimal(str(cand.get("ref_cost") or exists.ref_cost or 0))
                except Exception:  # noqa: BLE001
                    pass
                exists.source_count = (exists.source_count or 0) + 1
                exists.updated_at = now
            else:
                mod = AiStandardModule(
                    tenant_id=self.tenant_id,
                    module_name=name[:100],
                    module_code=None,
                    category=normalize_category(cand.get("category")),
                    description=cand.get("description") or "",
                    typical_components=comps,
                    ref_cost=Decimal(str(cand.get("ref_cost") or 0)),
                    source_count=1,
                    usage_count=0,
                    created_by=actor_id,
                )
                self.db.add(mod)
            saved += 1
        return saved

    @staticmethod
    def _cluster_key(row: Dict[str, Any]) -> str:
        code = (row.get("material_code") or "").strip().upper()
        if code:
            # 物料编码前缀（去末段序号）作层级聚类键
            parts = re.split(r"[-_/]", code)
            prefix = "-".join(parts[:2]) if len(parts) >= 2 else code[:12]
            return f"CODE:{prefix}"
        name = str(row.get("material_name") or "").strip()
        tokens = ModuleExtractService._tokens(name)
        if not tokens:
            return ""
        return "FN:" + "|".join(tokens[:3])

    @staticmethod
    def _tokens(text_value: str) -> List[str]:
        raw = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", text_value or "")
        stop = {"组件", "模块", "总成", "组件包", "零件", "配件", "标准", "通用"}
        out = []
        for t in raw:
            if len(t) < 2 or t in stop:
                continue
            out.append(t.lower() if t.isascii() else t)
        return out

    @staticmethod
    def _pick_name(names: Set[str]) -> str:
        cleaned = [n for n in names if n]
        if not cleaned:
            return "未命名模块"
        # 取最短且含功能词的名称
        cleaned.sort(key=lambda n: (len(n), n))
        return cleaned[0][:100]

    @staticmethod
    def _guess_category(name: str, names: Set[str]) -> str:
        blob = " ".join([name, *names])
        rules = [
            ("视觉", ("视觉", "相机", "镜头", "AOI", "CCD")),
            ("电气", ("电气", "电控", "变频器", "伺服", "电源")),
            ("PLC", ("PLC", "西门子", "三菱", "欧姆龙")),
            ("上位机", ("上位机", "软件", "工控机", "HMI", "SCADA")),
            ("测试", ("测试", "ICT", "FCT", "EOL", "老化", "烧录")),
            ("机械", ("机械", "机架", "夹具", "气缸", "导轨", "结构")),
        ]
        for cat, keys in rules:
            if any(k.lower() in blob.lower() for k in keys):
                return cat
        return "机械"
