import { Routes, Route, Navigate } from "react-router-dom";
import {
  DashboardRoutes,
  RoleWorkbenchRoutes,
  ProjectRoutes,
  SalesRoutes,
  ProcurementRoutes,
  ProductionRoutes,
  FinanceRoutes,
  HRRoutes,
  PresalesRoutes,
  PMORoutes,
  SystemRoutes,
  StrategyRoutes,
  WarehouseRoutes,
  QualityRoutes,
  OTDRoutes,
  RdTaxLedgerRoutes,
  ContractSealGuardRoutes,
  ShippedGoodsAuditRoutes,
} from "./modules";
import AfterSalesCenter from '../pages/AfterSales/AfterSalesCenter';
import ProjectOverviewDashboard from '../pages/ProjectOverviewDashboard';
import ProjectDeliveryScheduleList from "../pages/ProjectDeliverySchedule/ScheduleList";
import ProjectDeliveryScheduleGantt from "../pages/ProjectDeliverySchedule/ScheduleGantt";
import ProjectDeliveryScheduleCreate from "../pages/ProjectDeliverySchedule/ScheduleCreate";
import ProjectDeliveryScheduleTaskFill from "../pages/ProjectDeliverySchedule/TaskFill";
import HomeRedirect from "./HomeRedirect";
import { lazyLoad } from "./lazyLoad";
const SalesFunnel = lazyLoad(() => import("../pages/SalesFunnel"));

export function AppRoutes() {
  return (
    <Routes>
      {/* 根路径：按登录人角色/权限自动分流到主工作台 */}
      <Route path="/" element={<HomeRedirect />} />
      {/* 销售漏斗：显式声明确保优先匹配 */}
      <Route path="/sales/funnel" element={<SalesFunnel />} />
      {DashboardRoutes()}
      {RoleWorkbenchRoutes()}
      {ProjectRoutes()}
      {SalesRoutes()}
      {ProcurementRoutes()}
      {ProductionRoutes()}
      {FinanceRoutes()}
      {HRRoutes()}
      {PresalesRoutes()}
      {PMORoutes()}
      {SystemRoutes()}
      {StrategyRoutes()}
      {WarehouseRoutes()}
      {QualityRoutes()}
      {OTDRoutes()}
      {RdTaxLedgerRoutes()}
      {ContractSealGuardRoutes()}
      {ShippedGoodsAuditRoutes()}
      {/* 项目总览 */}
      <Route path="/projects/:projectId/overview-dashboard" element={<ProjectOverviewDashboard />} />
      {/* 售后服务 */}
      <Route path="/projects/:projectId/after-sales" element={<AfterSalesCenter />} />
      {/* 项目交付排产计划 */}
      <Route path="/project-delivery-schedule" element={<ProjectDeliveryScheduleList />} />
      <Route path="/project-delivery-schedule/new" element={<ProjectDeliveryScheduleCreate />} />
      <Route path="/project-delivery-schedule/:scheduleId" element={<ProjectDeliveryScheduleGantt />} />
      <Route path="/project-delivery-schedule/:scheduleId/task-fill/:department" element={<ProjectDeliveryScheduleTaskFill />} />
      {/* 项目交付排产 - 项目子模块 */}
      <Route path="/projects/:projectId/delivery" element={<ProjectDeliveryScheduleGantt />} />
      <Route path="/projects/:projectId/delivery/create" element={<ProjectDeliveryScheduleCreate />} />
      <Route path="/projects/:projectId/delivery/task-fill/:department" element={<ProjectDeliveryScheduleTaskFill />} />
      {/* Catch-all route for unmatched paths */}
      <Route path="*" element={<Navigate to="/workstation/management" replace />} />
    </Routes>
  );
}
