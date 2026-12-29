import { useCallback, useState } from "react";
import { inventoryAgingImpairmentApi as invApi } from "../../services/api/inventoryAgingImpairment";

/**
 * 选料后批量匹配呆滞料候选，供 BOM/采购入口复用。
 */
export function useSlowMovingReuseCheck() {
  const [open, setOpen] = useState(false);
  const [candidates, setCandidates] = useState([]);
  const [demandMaterial, setDemandMaterial] = useState(null);
  const [checking, setChecking] = useState(false);

  const checkMaterial = useCallback(async (material, quantity = null) => {
    if (!material?.id && !material?.material_code) return false;
    setChecking(true);
    try {
      const res = await invApi.matchSlowMoving({
        items: [
          {
            material_id: material.id || material.material_id || undefined,
            material_code: material.material_code || undefined,
            keyword: material.material_name || undefined,
            specification: material.specification || undefined,
            category_id: material.category_id || undefined,
            quantity:
              quantity != null
                ? String(quantity)
                : material.quantity != null
                  ? String(material.quantity)
                  : undefined,
          },
        ],
      });
      const hit = res.data?.items?.[0];
      const rows = [
        ...(hit?.exact || []),
        ...(hit?.alternatives || []),
      ];
      if (!rows.length) {
        setCandidates([]);
        setOpen(false);
        return false;
      }
      setDemandMaterial({
        material_id: material.id || material.material_id,
        material_code: material.material_code,
        material_name: material.material_name,
        quantity: quantity ?? material.quantity,
      });
      setCandidates(rows);
      setOpen(true);
      return true;
    } catch (e) {
      console.error("slow-moving match failed", e);
      return false;
    } finally {
      setChecking(false);
    }
  }, []);

  return {
    open,
    setOpen,
    candidates,
    demandMaterial,
    checking,
    checkMaterial,
  };
}
