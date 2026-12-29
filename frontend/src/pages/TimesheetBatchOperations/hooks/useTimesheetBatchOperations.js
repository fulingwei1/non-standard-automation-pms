import { useState, useCallback, useEffect } from 'react';
import { timesheetApi } from '../../../services/api';

export function useTimesheetBatchOperations() {
    const [timesheets, setTimesheets] = useState([]);
    const [loading, setLoading] = useState(true);
    const [selectedIds, setSelectedIds] = useState([]);

    const loadTimesheets = useCallback(async () => {
        try {
            setLoading(true);
            const response = await timesheetApi.getPendingApproval();
            setTimesheets(response.data?.items || response.data?.items || response.data || []);
        } catch (err) { console.error(err); }
        finally { setLoading(false); }
    }, []);

    const approveBatch = useCallback(async (ids) => {
        try {
            const selected = (timesheets || []).filter((item) => (ids || []).includes(item.id));
            const taskIds = selected
                .map((item) => item.approval_task_id || item.pending_task_id || item.id)
                .filter((id) => id !== undefined && id !== null);
            await timesheetApi.batchApprove({ task_ids: taskIds, action: 'APPROVE' });
            await loadTimesheets();
            setSelectedIds([]);
            return { success: true };
        }
        catch (err) { return { success: false, error: err.message }; }
    }, [loadTimesheets, timesheets]);

    useEffect(() => { loadTimesheets(); }, [loadTimesheets]);
    return { timesheets, loading, selectedIds, setSelectedIds, loadTimesheets, approveBatch };
}
