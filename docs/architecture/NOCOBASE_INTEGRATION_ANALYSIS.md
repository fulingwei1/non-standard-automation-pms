# 非标自动化 PMS 与 NocoBase 3 融合评估

**建议先用 API 做项目经理交付简报，再按业务域扩展。** 首批按项目经理本人的权限显示项目、当前阶段和下一里程碑。风险列表通过逐项目授权与数据源健康验收后，再加入同一张简报。阶段推进、ECN（工程变更通知）、验收签发、工时审批和成本核算继续由 PMS 处理。等两边能看到相同记录、解释相同数字，并能在撤销权限后同时停止展示，再让新工作台发起业务动作。[PMS 阶段入口][advance] · [验收完成流程][accept-flow] · [NocoBase 对接既有系统的说明][nb-existing]

审计日期 **2026-12-10**（香港）。PMS 为 `main` 提交 `0f781b37b094b94e438b16a3e5ea93a93ace2655`。NocoBase 已核对的最新 V3 发布标签为 `nocobase-v3-beta/2026-12-09.1`（`2e4623f`，预发布），审阅的 `v3` 分支提交为 `83ea715`，V2 主对照为发布标签 `v2.2.58`（`6df35a32`），另查历史 `2.0` 分支的 `ce5882b6` 以核对许可证变更。下文的“现有”取自代码、契约或本地结构，“建议”与路线图是待实施设计。[官方发布记录][nb-releases] · [V3 固定提交][nb-src] · [V2 固定提交][nb-v2src]

[系统审计](#pms) · [V3 架构](#v3) · [21 个模块与九域映射](#mapping) · [目标架构](#architecture) · [试点验收](#pilot) · [证据索引](#source-index) · [目录、Schema 与 API 附录](#inventory)

## 一、选型依据

| 决策 | 影响该决策的证据 | 对实施的要求 |
|---|---|---|
| 先接只读 API | 本地装配有 2,457 条 OpenAPI 路径、2,973 个操作。项目、里程碑和风险的响应结构与权限检查各有差异。 | 冻结项目与里程碑的读契约、调用身份及字段。风险契约独立验收。每条简报都能回到 PMS 查原记录。[路由聚合][routes] · [项目列表][projects-api] · [里程碑][milestone-api] · [风险列表][risk-api] |
| 保留工业领域的写入权 | 按当前阶段门，设备 SAT（现场验收）通过后，仍可能缺终验、回款或其他机台的交付。验收完成会有条件地调用开票、进度、质保及售后服务。 | 保留“为什么不能结项”和“哪些下游动作完成”的原始依据。每个动作只有一个系统负责落账。[质保结项门槛][gate8] · [验收编排][accept-flow] |
| 分别核对业务口径和权限 | 本地库有 563 张用户定义表、14 个视图。物理表与装配 ORM 有 542 张同名表，其中 49 张的列名集合不同。审计提交的项目 OWN 范围存在成员口径差异，工作树补测结果见 [2.3 节](#permission-check)。 | 先冻结字段定义与角色样本。数据映射通过核对后再构建跨域报表。[数据模型][db-base] · [项目数据范围][scope] · 附录 B |
| 分开核算平台与行业能力 | V3 可提供用户、授权、消息、工作流库和 Agent 工具入口。高级审批、企业 SSO 和完整审计有版本及授权条件。 | 首期开发预算投入读接口、权限和项目简报。只有明确依赖具体商业能力时，才将它列入采购预算。[V2/V3 对照][nb-compare] · [版本矩阵][nb-price] · [审计插件][nb-audit] |

**对管理层最重要的验收场景**是问“这台设备已经做完 SAT，为什么项目还在 S8？”工作台应给出 PMS 的阶段、终验记录和适用的缺项，并回链至获授权查看的原单。阶段门在有收款计划及正计费基数时校验回款率至少 80%，并检查相关机台的交付状态。这个例子也说明了把“现场验收通过”直接映射为“项目结项”会带来什么后果。首期简报显示事实，完整的阶段门解释在获授权接入对应查询后提供。[G8 实现][gate8] · [阶段门定义][gates]

<a id="pms"></a>

## 二、现有系统审计

### 2.1 目录、技术栈与调用边界

本次枚举全部 **8,618** 个 Git 跟踪文件及 **1,100** 个非根目录，并从生产源码、注册的路由、物理 Schema、测试和部署入口交叉核对。目录数字按固定提交计算，未跟踪的本地数据库单独取证。附录 A 可展开完整目录。关键业务沿“浏览器操作 → API → 服务与模型 → 业务副作用”抽查，运行验证的范围见 2.5。

| 层 | 当前实现 | 进入融合的边界 |
|---|---|---|
| 浏览器 | React 19、React Router 7、Vite 7、Ant Design 6、Axios。还声明了 TanStack Query 与 Zustand。`main.jsx → App.jsx → routeConfig.jsx` 组织页面，API 客户端独立。 | 第一版保留既有页面深链接。甘特时间轴可评估复用，但其数据 Hook、登录上下文、路由和主题须分别适配。[前端清单][fe-pkg] · [路由][fe-routes] · [HTTP 客户端][fe-client] · [甘特组件][gantt-ui] |
| API 与服务 | FastAPI 0.115.0、SQLAlchemy 2.0.36、Pydantic 2.9.2、Uvicorn 0.32.0。`app/api`、`services`、`models`、`schemas`、`modules` 分别有 801、744、240、191、193 个生产树 Python 文件，含包初始化文件。 | 主应用经中间件、依赖和服务进入数据库。部分业务编排仍在端点中，复用状态机时要对照实际注册的处理器。[依赖][py-req] · [应用入口][main] · [路由表][routes] · [验收入口][accept-flow] |
| 模块和扩展 | 模块注册表声明 6 个平台模块、15 个可按租户开通的业务模块。`app/modules` 已有售前、ECN 两个业务目录。`app/plugins` 另有 Python 扩展机制。`ADAPTER_REGISTRY` 实际注册 11 类业务适配器。`core/state_machine` 中可定位 7 个直接继承 `StateMachine` 的业务类，此外还有状态辅助代码和其他域内实现。 | 以域注册表识别依赖，以真实路由和服务确定写入方。Python 插件与 NocoBase npm 插件通过 API 或事件互通。[模块注册][mod-reg] · [审批适配器][approval-adapters] · [状态机][state-dir] · [Python 插件][pms-plugins] |
| 数据与部署 | `data/app.db` 是本机 SQLite 快照。`migrations` 内有 SQL 与 Python 迁移，`alembic/versions` 另有版本文件。Docker 配置声明 MySQL 8、Redis、Nginx。还有 Vercel 入口。 | 目标生产库的方言、迁移版本、驱动、文件卷与调度拓扑须另行确认。SQLite 核查结果适用于这个文件。[数据库入口][db-base] · [SQL 迁移][migrations] · [生产 Compose][compose] · [Vercel 配置][vercel] |
| 通知、分析与运营 | 警报有条件计算、生成和升级。通知有站内及外部渠道。报表、仪表盘有服务和适配器。审计中间件采集请求上下文，售前域也有单独的证据材料包。 | 可复用领域指标和来源记录。每次关键审批的业务结果、失败补偿和附件版本需另外关联。[警报引擎][alert] · [通知][notify] · [报表][reports] · [审计上下文][pms-audit] · [售前材料包][auditpack] |

### 2.2 物理 Schema、ORM 与业务关系

本地快照共 **10,812 个表列、1,901 个外键约束**，552/563 张表含 `tenant_id`。只读外键一致性检查返回 0 行。静态源码有 **558** 个不同的字面量 `__tablename__`，隔离装配时 SQLAlchemy 登记 **544** 张表。共有表之外，本地库独有 21 张，装配元数据独有 2 张。这些计数分别描述源码声明、运行时导入和物理对象。列名比较尚未涵盖所有类型、默认值、索引和约束等价性。[基础模型][db-base] · [模型导入][model-init] · 附录 B

```mermaid
erDiagram
    PROJECTS ||--o{ MACHINES : contains
    PROJECTS ||--o{ PROJECT_MEMBERS : assigns
    USERS ||--o{ PROJECT_MEMBERS : joins
    PROJECTS o|--o{ PROJECT_MILESTONES : tracks
    PROJECTS ||--o{ ACCEPTANCE_ORDERS : requires
    MACHINES o|--o{ ACCEPTANCE_ORDERS : identifies
    ACCEPTANCE_ORDERS ||--o{ ACCEPTANCE_ORDER_ITEMS : contains
```

图取项目、机台、人员和验收的主要外键。验收单可仅关联项目。业务编码与内部 ID 分别保留，机台在项目内以 `project_id + machine_code` 定位。[项目和机台][project-model] · [成员][project-team] · [验收模型][accept-model]

| 业务能力 | 真实对象、规则与接口 | 融合决定 |
|---|---|---|
| 项目生命周期与健康度 | `projects.stage/status/health` 分开保存。当前阶段门顺序为 S1 需求进入、S2 需求澄清、S3 立项评审、S4 方案设计、S5 采购制造、S6 装配联调、S7 出厂验收、S8 现场交付、S9 质保结项。另有模板、阶段与节点实例、状态日志。详细交付模板还有 `S21`、`S22` 收尾节点，应连同模板标识解释历史编码。[收尾模板](../../app/services/preset_stage_templates/templates/closure_stages.py) | 展示原编码、名称、模板版本和进展。根目录指南与当前阶段门对 S2、S6 等的名称有差异，历史记录按当时模板解释。[项目模型][project-model] · [阶段门][gates] · [模板实例][stage-inst] · [健康度服务][health] |
| WBS（工作分解结构）、甘特与交付排程 | `wbs_templates/wbs_template_tasks` 为模板，`task_unified.parent_task_id` 形成任务树。`task_dependencies` 的两端都指向统一任务表。甘特支持 FS/SS/FF/SF、滞后、环检测、联动排期和关键路径。交付排程还有独立版本、任务与变更日志。 | 将“父子任务”“前后置依赖”“计划版本”建为不同关系。保留 Python 排程。甘特读取会进入补表逻辑，且含 SQLite 特有语句，首期只读简报绕开该读取入口。[任务和基线][progress-model] · [统一任务][task-model] · [甘特后端][gantt] · [交付排程][delivery] |
| 成本、毛利及预算 | 项目列表的可选成本摘要取主档 `projects.actual_cost`。批量服务的分类明细合并 `project_costs` 的 ACTUAL 行（兼容历史 NULL）与 `financial_project_costs`。项目 `costs/summary` 则经 `CostStatisticsService` 汇总 `ProjectCost`。 | 财务先签定一个指标对应的来源、是否含计划、分摊、币种、期间和版本。历史样本对齐后再上成本和毛利看板，禁止用相同金额判重。[列表入口][projects-api] · [批量聚合][cost-agg] · [实际成本定义][cost-basis] · [成本统计][cost-stats] |
| 工时与人工成本 | `timesheet` 可关联客户项目或研发项目。工时提交进入统一审批实例和审批任务，人工成本路径读取已审批工时并按用户、工作日期取费率。 | 分开授权小时、个人费率、项目汇总及研发费用。撤回、驳回、跨期补单和历史费率都需纳入对账。[工时模型][time-model] · [工时审批][time-work] · [人工成本][labor] |
| 风险与预警 | `project_risks` 保存类别、概率、影响、责任人和状态，评分用概率乘影响。服务在底表不可用时可返回空清单。里程碑汇总的逾期数还有固定值路径。 | 报告“零风险”前确认数据源健康及完整分页。下一个里程碑取授权时间线和原状态。逾期指标另定义。模型预测和已登记风险分开展示。[风险模型][risk-model] · [风险查询][risk-svc] · [里程碑实现][milestone-api] |
| ECN | `ecn` 主单关联项目/机台，另有评估、物料影响、成本、任务及审批。实际提交处理可进入 `EVALUATING`，后续审批、执行和关闭各有处理器。 | 保留变更版本、评估意见和执行凭据。将“审批通过”与“实施完成”分别登记，新工作台回链取原单。[ECN 提交][ecn-core] · [审批][ecn-approval] · [模型][ecn-model] |
| FAT（出厂验收）、SAT 和终验 | `acceptance_orders` 与检查项、问题、签字和报告分表。现行完成处理记录 `status=COMPLETED`，另存 `overall_result`。状态机还定义 `PASSED/FAILED`。完成入口按条件调用开票、阶段、进度、质保、售后、奖金处理。 | 保留状态、结果和验收类型三个维度。签字附件、条件通过及阻塞问题单独核对，自动动作须能查到处理回执。[验收模型][accept-model] · [完成端点][accept-flow] · [验收状态机][accept-sm] |

<a id="permission-check"></a>

### 2.3 身份、组织与数据权限

`users`、角色、API/菜单权限、租户模块开通，与员工、组织树、任职、岗位角色和项目/机台成员同时存在。项目经理、部门负责人、财务审核人与系统管理员具有不同的授权来源。权限核对应包含谁登录、可执行什么操作、能看哪些项目及字段、当时是否有权。项目列表会按调用者与租户维度分缓存。[用户和角色][user-model] · [权限模型][perm-model] · [组织模型][org] · [租户模块][tenant-module] · [项目列表][projects-api]

**固定提交 `0f781b37` 的 OWN 数据范围有两种口径。** `get_accessible_project_ids` 的 OWN 分支把参与项目计入，`filter_projects_by_scope` 对 OWN 的列表条件取创建人或项目经理。里程碑时间线显式检查项目访问。风险列表入口检查操作权限，服务按项目查询，接入前须验证同一套项目授权是否覆盖这条链路。另有 ORM 租户过滤、特例及原生 SQL 路径。试点需在 PMS 侧统一这三条读契约的对象授权，比较同一人对同一项目的列表、详情、风险和简报，并确认调岗、离项后的撤权。不能以对象含租户字段推定已经实现记录级或字段级授权。[项目范围实现][scope] · [ORM 租户过滤][tenant-scope] · [风险入口][risk-api]

**工作树补测（单独取样）。** 交付复核时，`project_filter.py` 的工作树版本（SHA-256 前 12 位 `a8fb89ac9e90`）已经把有效成员参与的项目并入 OWN、DEPT 和 SUBORDINATE 的列表查询。把这份文件及对应测试（`d9677a980e35`）叠加到同一提交的归档副本中，运行 `TestScopeMemberVisibility`，**10/10 通过**。九个服务层用例覆盖三种范围下的成员可见、成员身份不单独赋予写入权、停用成员关系失效。第十个通过 FastAPI TestClient 登录并读取项目列表，显式排序避开列表缓存。使用进程内 SQLite 合成数据，隔离器仅允许 `:memory:` 连接并阻断外部网络。部署版本、缓存命中、风险详情及跨租户端到端结果仍须分别验收。[项目范围实现][scope] · [成员查询][member-scope] · [工作树回归用例][member-tests]

**组织和角色。** `PM`、`PMC`、`ME`、`EE`、`CFO` 等角色映射到不同工作台。服务端依据角色/API 权限、部门任职、项目成员和租户裁剪数据，机台级分工由 `project_members` 保存。将员工调离项目时，还要核对工作台缓存、深链接、导出与 Agent 检索的失效结果。[前端角色映射][dashboard-roles] · [组织模型][org] · [项目成员][project-team]

### 2.4 API 契约和已有 AI

严格装配、关闭 stub 后，OpenAPI 收录 GET 1,560、POST 940、PUT 344、DELETE 126、PATCH 3。仓库已有基线收录 1,394 条路径、1,750 次操作。按原样的“方法＋路径”比对，当前独有 1,791 个，基线独有 568 个。别名、路径格式和旧版本都会影响数量。首批对接按下表单独冻结方法、路径、字段、分页、权限和失败语义。[路由聚合][routes] · [已有 OpenAPI 基线][api-base]

| 用途 | 已装配的方法和路径（共同前缀 `/api/v1`） | 接口使用约定 |
|---|---|---|
| 选择项目、查看阶段 | `GET /projects/` | 以本人身份分页。工作台显式允许项目编码、名称、阶段、状态、健康度，服务端裁剪其余字段。[项目列表][projects-api] |
| 下一个里程碑 | `GET /projects/{project_id}/milestones/timeline` | 返回 `timeline`，按计划日期排列。展示未完成项和原日期，区分日期缺失、无待办及查询失败。[时间线][milestone-api] |
| 未关闭风险 | `GET /projects/{project_id}/risks` | 接口返回 `data.items/total`。候选读契约。先验证对象授权、完整分页、`CLOSED` 关闭口径以及底表健康。`MITIGATED`（已缓解）单列，由 PMO 签认展示方式。[风险端点][risk-api] · [服务][risk-svc] |
| WBS / 关键路径 | `GET /progress/wbs-templates`、`GET /gantt/{project_id}/critical-path` | 计划模板与执行网络分别处理。验证目标方言和首次读取的副作用后接入。[兼容接口][wbs-api] · [甘特][gantt] |
| 成本与工时 | `GET /projects/{project_id}/costs/summary`、`POST /timesheet/workflow/submit` | 成本有独立操作权限及项目范围。工时提交保留既有审批及业务结果。[成本接口][cost-api] · [审批接口][time-work] |
| 阶段、ECN、验收 | `POST /projects/{project_id}/stage-advance`、`PUT /ecns/{ecn_id}/submit`、`PUT /acceptance-orders/{order_id}/complete` | 阶段门未通过时，处理器可返回 HTTP 200 且响应体 `code=400`、`gate_passed=false`。适配器应解读业务结果，只有 PMS 确认成功才发布成功事件。[阶段入口][advance] · [ECN][ecn-core] · [验收][accept-flow] |
| 售前 AI 作业 | `POST /ai-jobs/presale-agent`、`GET /ai-jobs/{job_id}` | 售前已注册异步作业、工具目录及使用工具的风险分析步骤。工作日志、人员匹配和 WBS 建议也有代码。模型客户端部分失败路径可回退到 mock，业务输出应带来源和降级标识。[AI 作业][ai-jobs] · [售前编排][ai-presale] · [工具注册][ai-tools] · [模型客户端][ai-client] · [WBS 建议][ai-wbs] · [工作日志][worklogs] · [人员匹配][staff] |

### 2.5 测试、部署与技术债

| 优先级 | 证据 | 如何判断可以接入 |
|---|---|---|
| 首期 · 权限与误报 | 固定提交上项目范围存在两种 OWN 取法。工作树中成员读取的补测见 [2.3 节](#permission-check)。风险缺表可能显示零。里程碑时间线与摘要的数据来源不同。 | 在合成及脱敏项目中比较用户可见集合。数据源失效，展示“数据不可用”。部分字段受限时，仅显示允许内容。[项目范围][scope] · [风险服务][risk-svc] · [里程碑][milestone-api] |
| 首期 · 只读和方言 | 本地 `v_bom_ready_rate` 无法解析 `bi.ready_status`。甘特首次读取会进入 `_ensure_table`。普通 ORM 查询和历史 SQL 的行为需要分开核对。 | 新工作台的首批读操作以只读业务权限运行，记录 SQL 类型。出现业务表 DML/DDL 即移出试点。第一个简报不依赖该 BOM 视图。[甘特实现][gantt] · [数据库初始化][db-base] · 附录 B |
| 写入前 · 状态与副作用 | 验收有多个条件性下游，部分服务捕获异常。PMS 请求中间件记录 IP 和 User-Agent。风险端点的本地审计辅助函数也有占位实现。 | 审批、验收和财务的成功、拒绝、失败、外部回执分别留痕。重放时按同一业务键核对单据数。[验收完成服务][accept-svc] · [审计上下文][pms-audit] · [风险 API][risk-api] |
| 部署前 · 运行环境 | 普通/生产 Compose 使用 `mysql+pymysql`，镜像安装的 `api/requirements.txt` 显式列 PostgreSQL 驱动，未显式列 PyMySQL。Dockerfile 使用多个 Uvicorn worker，启动流程含调度和 AI 作业恢复。 | 在目标方言构建干净镜像，验证驱动、健康检查、重启、文件恢复和多进程下的重复执行。V3 独立部署并锁定包版本。[镜像][dockerfile] · [生产 Compose][compose] · [依赖][py-req] · [启动入口][main] |
| 决策前 · 回归证据 | `tests/` 内有 1,963 个 `test_*.py`，其中 unit 1,444、API 192、integration 102。`app/tests` 另有 57 个。前端 src 有 359 个 test/spec 文件，Playwright 有 7 个 spec。主 CI 的 E2E 步骤被注释。 | 固定提交抽测 **54 通过、1 失败、2 跳过**。阶段服务在该样本中覆盖 31/94 条可执行语句。工作树另测 10 个成员权限用例，结果见 [2.3 节](#permission-check)。仓库维护记录的整组集成结果为 826 通过、60 失败、12 跳过、19 预期失败，属于历史记录。全库行、分支及生产覆盖率本次未测。[CI][ci] · [维护记录][notes] |

固定提交的 57 个后端样本在阻断外部网络及数据库连接的副本中执行。一次失败发生在 `mock.patch` 寻找兼容层导出的 `get_permission_cache_service` 时，该用例的业务断言尚未执行。另用 Node 验证了甘特工具的响应解包、分页解包、无效日期和坐标计算，4 条纯函数断言通过。[权限兼容层][perm-facade] · [甘特工具][gantt-utils]

| 样本与证据 | 通过 | 失败 | 跳过 | 覆盖内容 |
|---|---:|---:|---:|---|
| [阶段服务][stage-tests] | 18 | 0 | 0 | 目标阶段、顺序和状态映射 |
| [验收完成服务][accept-tests] | 19 | 0 | 0 | 用模拟依赖核对检查项、结果与条件性联动 |
| [项目风险服务][risk-tests] | 13 | 0 | 0 | 风险评分与服务逻辑。风险列表的数据源和授权另验 |
| [权限归一化][perm-tests] | 4 | 1 | 0 | 权限编码与映射，包括上述 mock 失败 |
| [项目过滤][scope-tests] | 0 | 0 | 2 | 两个样本按仓库已有标记跳过 |

<a id="v3"></a>

## 三、NocoBase V3 架构及与 V2 的差异

**NocoBase App Foundation** 在此次选型中涉及两个具体对象。**NocoBase Core** 提供运行时、库和插件，业务应用以独立源码维护。**`@nocobase/app-plugin-foundation`** 是管理端的能力检查插件，可以查看注册、配置与使用证据。看到该页面后，仍需对业务 API、授权与真实交付逐项验收。[Core 文档][nb-core] · [Foundation 插件说明][nb-found]

| 维度 | V2 | V3 与本项目的联系 |
|---|---|---|
| 应用构建和页面 | 可视化配置页面、Collection、权限和工作流，插件通过 FlowEngine 扩展客户端。`v2.2.58` 服务端声明 `koa ^3.2.0`，数据包声明 `sequelize ^6.26.0`。 | 应用拥有 TypeScript 服务和 React 页面，Node/Hono 提供服务端运行时。分支、评审、测试、发布作用于应用源码。已有 PMS 页面可独立运行，局部 React 组件需做集成验证。[官方对照][nb-compare] · [V2 FlowEngine][nb-flow2] · [V2 服务端][nb-v2server] · [V2 ORM][nb-v2db] · [V3 服务端][nb-server] |
| 插件机制 | 微内核处理依赖和生命周期，插件可扩展服务端与客户端。 | 默认模板在 `server/plugins.ts`、`client/plugins.ts` 及 `cli/plugins.ts` 分别装配所需入口。包可贡献服务、页面、API 或迁移。当前模板服务端注册了认证、授权、三类数据访问规则、文件、消息、定时任务、Agents、Foundation 等。连接 PMS 宜做成独立插件，核心规则用 HTTP 接回 Python。[V2 插件][nb-plugins2] · [V3 默认模板][nb-template] · [V3 插件管理][nb-plugins] |
| 数据模型和事务 | 以数据源、集合、字段、关联、Repository 暴露数据操作。 | `@nocobase/db` 提供连接、Schema Builder、元数据、查询、事务和迁移，包依赖 Knex。可连接外部库。`schemaManagement: 'external'` 约束结构管理，真实只读还需要数据库权限。一个本地事务不能覆盖远端 PMS HTTP 调用。[数据库库源码][nb-db] · [外部库用法][nb-extdb] · [既有系统集成][nb-existing] |
| 用户、组织和权限 | 平台配置角色、资源、动作与数据范围。 | 认证插件使用 Better Auth，授权与默认范围、共享、限制规则有独立插件。应用仍须声明业务动作、限制查询行及返回字段。同一身份登录两个系统后，项目任职、成本费率与客户资料的访问规则仍由业务服务复核。[模板注册][nb-ts-plugins] · [权限说明][nb-authz] |
| 工作流与审批 | 可视化流程和节点可配置，部分能力取决于插件。 | `@nocobase/lifecycle` 以代码定义状态、条件和提交后动作，调度另有插件。高级审批与商业授权相关。V3 可管理工作台新增的草稿生命周期，原 PMS 的会签、验收和工时沿既有实例执行。[V2/V3 对照][nb-compare] · [生命周期][nb-life] · [工作流示例][nb-workflow] · [版本矩阵][nb-price] |
| Agent 与知识 | V2 AI Employees、知识库和动作依照该代码线的插件运行。 | 开发用的 Coding Agent 维护源码，运行时业务 Agent 可使用模型、会话、工具和知识。业务应用须接入工具并检查权限。固定提交的默认服务端注册表有 `agents`，知识库另有独立插件。配置、授权、模型及检索效果均需验证。[插件注册][nb-ts-plugins] · [Agents][nb-agents] · [知识库源码][nb-knowledge] |
| 版本和交付 | `v2.2.58` 的应用仍按 V2 平台配置组织。历史 `2.0` 分支用于协议回溯。 | V3 Core 可独立部署，Studio 是可选开发工具。迁移 V2 应用需要重建应用结构并映射数据，单改镜像标签无法复现旧页面与流程。PMS 原本是 Python 应用，应按外部系统集成。试点锁定已测发行标签、依赖锁文件和方言。[迁移说明][nb-compare] · [发布记录][nb-releases] |

**Python 服务与 React 组件的接点。** 在 V3 服务端插件中集中处理 FastAPI 的委托凭据、分页、超时和业务响应码，领域事务交回原 Python 服务。项目阶段门可能在 HTTP 200 的响应正文中写入 `code=400`。客户端必须同时判断传输与业务结果。已有 React 页面的 Axios 客户端绑定本地凭据与刷新逻辑，建议先保留深链。随后以仅依赖 props 的部件、甘特纯函数为单位迁移，并分别验证路由、Provider 与主题。新门户的组件读取应使用同一份授权数据契约。[阶段推进入口][advance] · [HTTP 客户端][fe-client] · [甘特工具][gantt-utils] · [现有系统集成][nb-existing]

**许可、采购与维护成本。** 官方在 Community 栏提供 Core，Professional 栏列高级审批、企业 SSO，Enterprise 栏列完整审计、集群与企业多租户。公开 Professional 标价为一次性 US$8,000，含一年升级和支持。Enterprise 询价。该金额仅为核查日的公开参考，连接开发、双栈运维、模型调用及本企业实际授权另计。V3 仓库协议纳入 Apache-2.0 并有补充条款，涉及界面标识、对外提供开发平台以及扩展发布。内部试点、白标交付和对外平台服务应分别按相应条款审阅。审计专题页明确企业审计须授权、注册并配置采集。V2/V3 比较页的审计行与专题页表述不同，采购以选定版本、实际插件和合同为准。[许可原文][nb-license] · [版本及价格][nb-price] · [审计插件][nb-audit] · [版本对照][nb-compare]

**按发布版本复核许可。** 历史 `2.0@ce5882b6` 的随包协议采用 AGPL-3.0／商业双许可。`v2.2.58@6df35a32` 的随包协议已引用 Apache-2.0 及补充条款。V3 协议第 5.2 节涉及主界面品牌声明及其例外，第 5.4 节限制对公众提供 AI 开发平台服务。第 5.5 节限制公开发布与商业功能实质相同的扩展，并列出内部自用及随业务应用交付客户的适用范围。企业 SSO、审批、审计的商业权利由所选版本与合同决定。[历史 V2 协议][nb-v2oldlicense] · [V2.2.58 协议][nb-v2license] · [V3 协议][nb-license] · [官方版本权益][nb-price]

<a id="mapping"></a>

## 四、功能映射与架构选择

### 4.1 注册表中的 21 个模块

“保留”表示 PMS 继续拥有记录和命令。“替换”限定到写明的局部功能且须通过验收。“重构”表示保留业务规则、改造接入边界。“新增”为当前目标设计。平台模块与业务模块用 `registry.py` 的域键定位。同一域有不同处置时拆行。[P01](#p01)

| 域 / 能力 | PMS 现状与证据 | 处置 | NocoBase 作用与写入归属 |
|---|---|---|---|
| platform-auth · 登录与身份 | JWT、刷新、用户/员工/角色。[P05](#p05) | 重构 | 共同 IdP，绑定两个本地账户。PMS 仍验证业务操作。 |
| platform-auth · 组织/项目权限 | 部门与组织树、任职、岗位角色、项目/机台成员、模块开通。[P05](#p05) [P16](#p16) | 保留 | 同步最少属性到授权投影，权限源和审批人由业务主系统裁决。 |
| platform-approval · 存量审批 | 节点、任务、适配器、流转日志。工时/ECN 已接线。[P11](#p11) [P12](#p12) | 保留 | V3 显示待办及回链。选择未来新流程时再试 Pro+。 |
| platform-notify · 新工作台消息 | 现有统一通知、告警与渠道服务。[P22](#p22) | 替换（仅新工作台内消息呈现） | V3 in-app notification 展示，由原域产生业务通知事件。防止两端重复发送。 |
| platform-file · 资料/签字附件 | 文件上传/生命周期、验收签字档与报告。[P14](#p14) [P22](#p22) | 保留 | V3 展示有时效的授权引用，原件、版本、签字证据与存储地址有唯一归属。 |
| platform-ai · 基础服务 | 模型客户端、AI 作业、反馈、已有售前工具。[P17](#p17) | 重构 | V3 管交互/运行记录，Python 继续执行有业务语义的工具，模型替换独立验证。 |
| platform-infra · 调度/监控 | 定时任务、健康探测、缓存、状态机和进程内 hooks。[P02](#p02) [P16](#p16) [P18](#p18) | 保留 | 分别监测两端，提供共享关联 ID。域内调度只保留一个逻辑执行者。 |
| presale · 售前 | 客户需求、方案、报价、ReAct 工具和作业。[P17](#p17) [P20](#p20) | 保留 | 借工具接入现有售前 Agent，写回方案走售前服务。 |
| sales · CRM | 线索、商机、合同、报价、销售操作日志。[P20](#p20) [P21](#p21) | 保留 | 客户/商机到项目做 ID 映射。若引入 NocoCRM，需先确定 CRM 主系统并评审历史数据。 |
| project · 主档、阶段、里程碑 | 项目/机台/成员、模板实例和 S1–S9 闸门。[P07](#p07) | 保留 | V3 读项目事实。正式推进由 PMS。 |
| project · WBS 与基线 | 模板、统一任务、依赖、计划快照。[P08](#p08) | 保留 | 保留树与历史 ID。独立基线操作需试点验证。 |
| project · 甘特与交付排程 | 关键路径、联动排期、交付排程版本、前端时间轴。[P09](#p09) | 重构 | 算法先留 Python，图表候选逐个复用。改造 DDL/方言依赖后再接读取。 |
| project · 风险与预警 | 责任人、矩阵、自动风险与告警。[P13](#p13) [P22](#p22) | 保留 | 项目授权与底表健康通过后方可展示，V3 可生成待确认建议。风险登记及关闭回原域。 |
| engineering · 技术规格/评审/研发 | 规格、评审、研发项目、费用与归集。[P23](#p23) | 保留 | 研发对象映射 PMS 项目。研发专属资料和工时单独授权。 |
| ecn · 工程变更 | 主单、部门评估、影响、执行及审批。[P12](#p12) | 保留 | 展示关联项目、机台、BOM 和状态，先不接写。 |
| bom-material · 物料与清单 | 物料、BOM 头行、机台和供应商引用。[P24](#p24) | 保留 | 提供版本化只读关系。变更走原服务。 |
| procurement · SRM 采购外协 | 采购申请/订单、收货、外协、供应商统一模型与历史表。[P24](#p24) | 保留 | 只读展现订单与交付关联，识别 vendor/supplier 历史命名。 |
| inventory-kitting · 库存/齐套 | 库存、仓位、出入库、有齐套服务，老视图有结构差异。[P03](#p03) [P24](#p24) | 保留 | 齐套率注明数据源和基准日期，待视图验收后接入。 |
| production · MES 与质量 | 车间、工单、生产计划、异常、质量接口。[P25](#p25) | 保留 | 先订阅进度和异常摘要，生产报工仍归原域。 |
| acceptance · FAT/SAT/终验 | 检查项、签字、阻塞问题、收款等下游联动。[P14](#p14) | 保留 | 工作台聚合，状态和结果双字段，正式签发保留原系统。 |
| aftersales · FSM | 服务工单/派工、安装、SLA、验收转维护计划。[P14](#p14) [P25](#p25) | 保留 | 用项目/机台链接到服务工单并回传进度。 |
| cost-finance · 成本/预算/EVM | 实际成本与财务来源、预算及 EVM。[P10](#p10) | 保留 | 权威金额沿原计算，V3 用快照、按角色遮蔽。 |
| performance-hr · HR/工时/绩效 | 组织、薪酬记录、工时审批、人工费率、绩效等。[P05](#p05) [P10](#p10) [P11](#p11) [P26](#p26) | 保留 | 最少同步人员与任职。薪酬、费率及个人绩效独立授权。 |
| analytics · 项目经理简报入口 | 原有仪表盘、报表与项目工作区。[P04](#p04) [P22](#p22) | 替换（仅试点简报入口） | 对照验证后，可将获选入口切到 V3。PMS 统计 API 和原报表保留。 |
| strategy-pmo · 战略与 PMO | KPI、PMO 立项、风险、结项与知识模块。[P23](#p23) | 保留 | 新工作台按权限引用决策证据。 |
| 跨域对象、命令与事件 | 现有 ORM、域注册、审批和售前工具分别提供一部分信息。[P01](#p01) [P11](#p11) [P17](#p17) | 新增 | Ontology Engine、ID 映射、统一事件合约、权限感知的能力目录。 |
| 跨域多 Agent、审计证据链 | 现有局部日志、材料包、运行记录。[P17](#p17) [P21](#p21) | 新增 | 统一租户、主体、运行 ID、来源与审批回执。人工决策留痕。 |

### 4.2 九个业务域及公共能力

| 企业业务域 | 可从现有 PMS 复用的资产 | 处置与记录归属 |
|---|---|---|
| CRM 销售 | 售前、线索、商机、合同、项目来源和售前 Agent。 | **保留**现有成交链。若企业同时使用飞书 CRM 或评估 NocoCRM，先确定客户与商机的权威来源，再映射客户、合同和项目 ID。[销售模型][sales-model] · [售前编排][ai-presale] |
| PMS 项目 | 项目和机台主档、阶段门、项目成员、里程碑、WBS、交付计划、成本。 | **保留**领域写入，**重构**供工作台使用的读契约。甘特和经营驾驶舱保留原入口，只试点替换交付简报入口。[项目模型][project-model] · [交付排程][delivery] · [甘特][gantt] |
| SRM 供应商 | 供应商、物料、BOM、采购订单、外协及收货。有物理旧表与当前模型身份并存的情况。 | **保留**交易，**新增**供应商及关键物料的跨系统标识。缺料到项目里程碑的关系须能追至订单/机台。[供应商][vendor-model] · [物料][mat-model] · [采购][purchase-model] |
| MES 生产 | 车间、工单、计划、报工、异常和生产质量服务。 | **保留**生产事实，先读项目关联工单。设备实时采集及外部 MES 的实际覆盖需现场验证。[生产服务][prod-service] · [模块表][mod-reg] |
| QMS 质量 | 质量接口、项目风险、验收问题、整改及签字证据。 | **保留**原检验、验收记录，**新增**跨质量问题与 ECN 的证据关系。厂级控制计划、量测管理的覆盖另行核实。[生产质量][prod-quality] · [验收对象][accept-model] · [ECN 模型][ecn-model] |
| FSM 售后 | 服务工单、客户沟通、满意度、知识与验收至售后的衔接。 | **保留**服务工单归属，按机台关联售后历史。现场或客户账号的可见范围需要单独验证。[服务模型][fsm] · [验收完成服务][accept-svc] |
| HRM 人力 | 人员、组织任职、项目成员、工时、绩效与费率。 | **保留**人事与工时审批记录，**重构**身份映射。项目层同步授权所需标识和角色，费率和个人绩效分别授权。[组织模型][org] · [项目成员][project-team] · [人工成本][labor] |
| RDM 研发 | 研发项目、研发费用、客户项目与研发项目的工时字段。 | **保留**研发归集事实，**新增**研发项目、客户项目、会计对象的有效期映射。财务签核映射后再形成跨域费用表。[研发模型][rd] · [工时模型][time-model] |
| IPO 内控 | 有局部审批历史、售前材料包、销售操作日志和研发费用资料。 | **新增**控制点、职责分离、审批人、证据版本与保留策略。该域需要由内控/财务用实际单据抽样验证，目前证据只支持局部能力。[审批历史][approvals-model] · [售前材料包][auditpack] · [销售日志][sales-logs] |

| 共用能力 | 范围与决定 | 验证条件 |
|---|---|---|
| 身份、组织、RBAC、租户 | **重构**登录联邦与身份映射。PMS 控制原领域，V3 控制工作台的操作和本地数据。 | 同一用户逐角色比较页面、API 和 Agent 结果，离职、调岗、撤销项目成员均生效。[项目数据范围][scope] · [NocoBase 权限][nb-authz] |
| 通知、表单及资料 | **替换**试点工作台的消息呈现和新草稿表单。原审批待办可深链接。正式附件与签字由原系统保存。 | 同一事件同一收件人只产生一项待办，链接重新鉴权，记录可追至原版本。[统一通知][notify] · [审批引擎][engine] · [验收模型][accept-model] |
| 审批、报表、审计 | **保留**已有业务审批及权威报表，**新增**两个运行时之间的审计关联。 | 财务能从一条显示结果定位到原金额、审批、操作者和证据，失败和重试分别显示。[成本统计][cost-stats] · [报表服务][reports] · [审计专题][nb-audit] |
| 业务本体、事件和 Agent 工具 | **新增**跨域对象字典、关系、事件/行动目录与授权执行。复用现有售前工具、V3 Agents 与消息基础设施。 | 一个 Agent 只能发现已获授权的能力，交付建议逐条可追溯。写入的权限和幂等在源系统再次校验。[售前工具][ai-tools] · [NocoBase Agents][nb-agents] · [消息库][nb-broker] |

### 4.3 三条集成路径

| 选项 | 数据和写入 | 相对成本与主要风险 | 可逆性与采用条件 |
|---|---|---|---|
| **A · API 集成，首期采用** | 新工作台按用户读 PMS 原 API，沿用原页面办理业务。 | 主要投入是身份、三份读契约、错误处理和对照测试。远端延迟与字段泄露需实测。 | 关闭试点入口即可恢复原路径。适合先衡量简报是否节省 PM 查找时间。 |
| **B · 混合架构，达标后采用** | PMS 拥有工业事实。V3 管工作台、建议及其状态，跨系统按契约投递事件。 | 需要长期维护 Python 和 TypeScript、权限投影、幂等与对账。适合跨域查询逐步增多的情况。 | 可按租户/功能放量和回退。先证明断线补偿、数据追溯、写入唯一与恢复。 |
| **C · 全面迁移，暂缓立项** | 在 V3 重建主档、工业状态机、审批、成本、排程、历史附件和兼容 API。 | 工作量包括 49 张同名异列的核对、大量旧契约以及审批/副作用回放。当前缺少生产规模、使用率和人力成本基线，总价与工期无法可靠量化。 | 需完成逐域等价、迁移演练、冻结写入、增量回放及逆向恢复，再评估切换。 |

从 A 扩展到 B 之前，用同一批项目比较取数用时、需要打开的页面数、可回链的结论占比、权限差异数，以及每月连接维护和模型费用。由 PMO 与 IT 在试点前记录基线。是否迁移某个域，取决于该域的使用收益、回归与替换成本。[当前 API 基线][api-base] · [现有系统集成说明][nb-existing]

<a id="architecture"></a>

## 五、目标架构与企业业务本体

下图为**拟建**混合架构。第一阶段仅启用项目经理工作台至 PMS 的读取链路。PMS 原界面和 V3 工作台都可以发起查询，Agent 只取得当前用户获准的工作上下文。

```mermaid
flowchart TD
    User["项目经理或职能负责人"] --> UI["NocoBase 工作台"]
    User --> Old["现有 PMS 页面"]
    UI --> Adapter["PMS 连接插件"]
    UI --> Agent["业务 Agent"]
    Agent --> Registry["本体与授权工具目录"]
    Registry --> Adapter
    Old --> API["PMS 领域 API"]
    Adapter --> API
    API --> DB["PMS 业务库及原始附件"]
    DB -.->|源事务中的事件| Bus["事件投递与重放"]
    Bus --> Read["V3 授权读模型、待办"]
    UI --> Read
```

### 5.1 Ontology Engine 的最小实现

首期用受版本控制的对象定义与关系表即可。业务本体负责说明“这个对象是什么、由谁负责、与哪些对象相关、谁可以对它做什么”。SQLAlchemy 模型和 NocoBase Collection 可提供结构信息，跨系统身份、角色生效期、业务事件与行动前置条件需要本项目定义。[项目和机台][project-model] · [NocoBase 数据模型][nb-db] · [工具授权][nb-agents]

| 待建登记项 | MVP 应记录的内容 | 一条工业示例 |
|---|---|---|
| 对象 | 类型、租户、主系统、源 ID、业务编码、对象版本、来源更新时间、负责部门。用 `租户 + 主系统 + 类型 + 源 ID` 实现幂等映射。 | 同一客户项目中的两台测试设备各有 `machine_id`，可分别验收。项目、机台、商机和研发课题保持各自标识。 |
| 关系 | 起止类型与主键、基数、关系方向、有效期、证据、查询所需权限。 | 合同关联项目，项目包含机台与里程碑，验收单对应项目及可选机台，变更影响某物料版本。沿关系打开目标时重新检查目标权限。 |
| 事件 | `event_id`、事件类型及版本、租户、源对象及版本、业务发生时间、关联 ID、证据引用及必要的最少字段。 | “验收单完成”带验收类型和结果。“已触发开票申请”“开票成功”分别由实际承担动作的系统确认。 |
| 行动 | 业务名、输入/输出契约、目标所有者、所需角色与数据范围、前置条件、是否需人工批准、幂等键和回执。 | “提出交付风险建议”创建 V3 草稿。“登记项目风险”调用 PMS 正式命令。“验收签发”继续由授权人进入原流程。 |
| 访问与来源 | 记录访问策略引用、字段分级、来源记录链接、证据版本、可见时点及撤权方式。 | 工程师可见风险、机台与责任事项。人工费率、未发布报价和其他部门资料须有独立授权。摘要、检索与导出沿用同一规则。 |

**权限继承。** 访问项目是读取其里程碑和风险的前置条件，子对象可进一步收窄字段或受众。共享机台、跨部门成员或多来源关系按两端可见范围的交集返回，缺少租户映射或来源授权时拒绝。工具目录根据登录主体、租户、动作和对象范围过滤，执行时源系统再次检查。首期对象限项目、里程碑、风险与其证据，机台、ECN 和验收单在下一轮纳入。

### 5.2 身份、消息、审计及 Agent 协作

| 横向能力 | 建设方案 | 必验异常场景 |
|---|---|---|
| 统一认证 | 对接共同身份提供方，建立 `issuer + subject` 到两个本地用户及租户任职的绑定。V3 服务端以受限、短时、面向 PMS 的用户委托调用，PMS 验证身份、租户模块、操作与记录范围。 | 同名员工、账号禁用、项目调岗、仅质量权限、跨租户同一业务编码。缓存按租户、主体、权限版本和对象隔离。撤权后使缓存与索引失效。 |
| 跨系统事件 | 在 PMS 同一业务事务写入事实和待发送事件（outbox）。投递可重复。消费端以 `consumer + event_id` 去重，与读模型更新同事务。按对象版本识别乱序与缺口，保留重试、失败队列和回放位点。V3 消息插件提供其本地 outbox/inbox 能力，PMS 端须另行接入。 | 事务回滚无成功事件。投递中断后补送。重复提交仅生成一张单。乱序不倒退。漏发可与源记录对账。写入已确认但 HTTP 超时，先查同幂等键的回执。[消息库][nb-broker] · [消息插件][nb-broker-plugin] |
| 操作审计 | 关联用户、代理、租户、操作及对象、变更前后版本、审批人、结果、时间和 `correlation_id`。附件保留原件版本与摘要，日志分权访问并设置留存。审计清单独立于普通运行日志。 | 一次 ECN 能从建议追至批准、实施、结果或补偿。财务及内控能从验收单追到开票办理结果。失败、拒绝、撤销都可查。[PMS 审计上下文][pms-audit] · [企业审计能力][nb-audit] |
| 工业 Agent 与长期记忆 | 简报 Agent 调用只读项目工具。风险 Agent 提拟议风险并附证据。成本 Agent 待财务确认口径后按授权解释差异。协调者传任务和来源引用，每个子任务沿用发起人的权限。会话与长期知识分存，长期条目有来源、负责人、生效期和撤权/删除机制。 | 模型不可用时仍显示原项目数据。无来源的建议不进入简报结论。运行记录可关联工具版本。Agent 不能以另一角色的记忆补全被遮蔽的金额，也不能自行批准自己的行动。[售前编排][ai-presale] · [Agent 工具职责][nb-agents] |

## 六、迁移、兼容与回滚

| 对象 | 迁移与并行验证 | 切换失败如何恢复 |
|---|---|---|
| 身份、组织与主数据 | 保留 PMS 历史 ID、组织任职、项目成员及生效时间。映射表另外保存各系统主键，先隔离重名、失效账号和孤立记录。记录抽取批次、截止时点、行数与校验摘要。 | 停止新映射和同步，切回 PMS 登录/入口。撤销失效授权，核对两端已签发会话和缓存。 |
| 项目、机台、里程碑、WBS | 只读全量快照之后按源版本或有序游标追增量。保留原编码、原枚举、模板版本、父子与依赖关系。按项目核对机台数、里程碑、未关闭风险、依赖与有效附件。未能映射的历史值保留原文并标记待核。 | 保留最后确认位点。关闭新投影读取，回到原页面。修正映射、从位点重放并逐项目重新对账。 |
| 成本和工时 | 财务分别对主档金额、业务明细和财务来源签定口径，按项目、期间、币种、类型、批准状态与金额精度对账。抽查历史 NULL、冲销、迟到工时、跨期费率、预算为零。 | 保持源账和审批历史，撤下异常指标。派生汇总可按版本重建。已入账或已审批单据走业务冲销/更正。 |
| 审批、ECN、验收、签字 | 每个在途实例固定归属旧引擎直至结束。历史回放同时核对状态、结果、审批任务、必要附件及下游回执。切换日后如迁新流程，只让新建且明确归属的实例进入新引擎。 | 关闭新命令，等待或隔离在途消息，按幂等键逐笔确认。已签发的验收、开票申请等回到相应负责部门做补偿或更正，保留原凭据。 |
| API、附件、版本 | 固定 URL、方法、认证主体、金额/日期序列化、分页、错误、字段白名单和弃用期。深链接通过身份校验，附件保存来源、版本、摘要及访问期限。数据库、附件与配置恢复点对齐。 | 切回上一版插件及入口，把失败引用列入待处理。回滚后检查原附件可读、撤权仍有效、消息位点及恢复后新增记录完整。 |

**未来更换权威写入系统时的回交。** 切换前记录最后一致位点，新端逐笔保留命令、源业务键、审批结果和附件版本。如果要切回，先暂停该域的新命令，确认在途请求与个别已生效的副作用，再将切换后的新增、更正及撤销映射回原端。项目负责人核对对象数、财务核对金额和业务日、内控抽查审批与原件。全部签认后再将写入权交回 PMS。历史事件重放使用专门的投影消费者，防止重复开票、计奖或发通知。[验收编排][accept-flow] · [成本口径][cost-basis] · [消息基础设施][nb-broker]

**切换演练。** 建议依次进行脱敏副本演练、影子查询（只比较结果）、小范围放量。写操作按“租户＋业务类型”选择唯一写入方。中止条件包括权限范围扩大、关键金额/阶段无法解释、重复生单、证据丢失或超过业务认可的可用性预算。中止后先暂停新入口、命令和消费者，再核对已提交动作与位点，最后重放或补偿。完成一次“切换—故障—回退—重新放量”的演练才开放首个正式写入口。[PMS 业务入口][advance] · [验收副作用][accept-flow] · [外部调用的事务边界][nb-existing]

<a id="pilot"></a>

## 七、试点、交付顺序与验收

**第一个可交付产品是项目经理交付简报。** 用户选择自己负责或获准参与的项目，看到 PMS 当前阶段和下一个未完成里程碑。风险数据须通过项目授权、状态口径与底表健康检查后才显示，暂未接入或来源不可用时标明原因。每项保留原记录链接、数据时间、来源状态。第一版可用确定性规则生成，不依赖大模型。阶段门、成本和验收明细依各自授权逐步加入。出现多台设备时按机台分开展示，现场验收通过也保留项目层面的终验状态。

| 阶段 | 负责方（建议） | 交付物与范围 | 进入下一阶段的验收标准 |
|---|---|---|---|
| 0 · 契约与样本 | PMO、IT、财务、项目/质量负责人 | 固定 PMS 提交、V3 标签与模板、三份读契约、角色矩阵和脱敏对照项目。选单机/多机台、SAT 已过但终验未过、风险关闭、无权、撤权样本。 | 每个字段有定义、来源和负责人。测试项目在原 PMS 的预期读数与拒绝结果已签认。部署方确认运行方言、目标版本与许可。 |
| 1 · 只读简报 | 一名业务负责人、PMS 与工作台开发、QA | 实现身份映射、受限读适配、原单回链和不可用状态。先用合成数据，再在授权样本上与原系统并排核对。 | 对照样本的项目集合、阶段、下一里程碑及拒绝结果逐条一致，PMS 业务库写入为零。开放风险卡前另验项目范围、完整分页与底表健康，未通过时保留已验收的两项读契约。模型停用或单个来源不可用时仍可区分已知、未知。对比取数用时与 API 延迟，记录基线。关闭入口可回原系统。 |
| 2 · 本体 MVP 与只读事件 | 领域负责人、两端开发、运维 | 登记项目、机台、里程碑、风险、ECN/验收关系及权限。只给试点事件建同事务 outbox、消费去重和重放能力。 | 任一抽样卡片可追溯到源 ID、版本及证据。对重复、乱序、断线、权限变动做回放。同一时点投影可与源系统逐对象对账。 |
| 3 · Agent 建议与首个受控命令 | PMO、质量负责人、IT | 简报/风险 Agent 基于授权证据提出草稿。经负责人审核后，仅选择一项范围清楚的命令试点，例如将已确认的风险建议登记为 PMS 的 `IDENTIFIED` 风险记录。正式批准权限在 PMS。 | 无证据不生成业务结论。撤权或源版本变化后要求重新确认。重复点击、超时重试都只形成一个源单和一份回执。人工可追到发起人、模型、工具和审批。 |
| 4 · 扩展至九域与经营指标 | 各业务负责人、财务、内控、运维 | 按受益与数据责任依次接入供应、生产、质量、售后、研发等域，再扩到成本和审计证据。每次新增域重新确认主系统及许可。 | 财务签认金额与历史期间，内控能抽一笔交易复核证据链，运维完成目标方言、真实负载和备份恢复演练。各域有维护人、异常处理和回退记录。 |

**首期签收表**可直接交给项目经理和测试人员。以下是下一阶段的验收设计，本次审计仅执行了 2.5 所列离线用例。

| 场景 | 工作台应呈现的结果 | 签收证据 |
|---|---|---|
| 同一项目两台机，一台 SAT 通过 | 展示各机台适用事实，项目阶段与 PMS 一致。标明是否还有终验或交付缺项。 | PMS 项目、机台、验收单三方对照，保留检查时点。 |
| 存在已逾期里程碑、关闭风险和第二页开放风险 | 依约定排序识别下一项，关闭风险排除，分页无漏项。无计划日期的记录按规则单列。 | 时间线原记录、分页结果与预期清单。 |
| 非成员、跨租户、调岗后的原项目成员 | 按已批准矩阵拒绝或裁剪。页面、直达链接、导出、搜索和 Agent 采用同一范围。 | 两端同身份结果与撤权生效时间。 |
| 上游风险源失败、模型停用 | 已知的阶段和里程碑仍可看。风险区显示不可用，简报可退回规则文本。 | 故障状态截图及对应来源回执。 |
| 后续命令的超时、重投和拒绝 | 按业务回执区分待确认、失败和已完成。每个批准的动作只有一个源记录。 | 同一个幂等键、源单 ID、事件 ID、消费及补偿记录。 |

## 八、证据范围及复核方法

- **源码与目录。** `git ls-tree -r --name-only 0f781b37` 枚举固定提交。生产树统计使用 `app/` 下 Python 文件并排除 `app/tests/`，目录覆盖不代表逐行审阅所有文件。
- **本地数据库。** 只读打开 `data/app.db`，采集 `sqlite_schema`、`PRAGMA table_info`、`foreign_key_list`。初次结构取样时未见 WAL，交付复核时 WAL 文件为 0 字节。主文件 SHA-256 为 `a644e396cb3d9cea43e3e1928070749c5301315f32f315315f48ac180d1df310`。视图用零行投影验证可解析。数量与差异适用于这个快照，报告未导出业务数据行。
- **API 与测试。** 从固定提交归档应用到临时目录，复用项目现有 Python 环境，关闭调度、stub 和网络，开启严格路由。隔离装配将 SQLite 方言注册为审计别名并拦截数据库连接，以避开开发环境自动补表，未进入 ASGI lifespan。由 `app.openapi().paths` 去重统计方法与路径，由 `Base.metadata.tables` 取得模型。固定提交的 57 个后端样本按 2.5 节五组用例执行，关闭数据库和网络连接。`TestScopeMemberVisibility` 另在归档副本叠加两份工作树文件，使用仓库自带夹具、进程内 SQLite 和 FastAPI TestClient，运行 10 个新增用例。两组实验分开计数。
- **上游。** 通过官方 Git 远端核对版本引用，审阅固定提交的默认插件列表、数据库库、生命周期库、消息库及协议，并与官方专题文档对读。没有安装 NocoBase 或联通真实 PMS。生产身份提供方、实际已购版本、线上 Schema/流量、全套测试、真实性能与恢复时间均待按路线图验证。[V3 固定提交][nb-src] · [官方发布记录][nb-releases]

### 8.1 在固定提交复现 API 和 ORM 清单

完整文件清单可用 `git ls-tree -r --name-only 0f781b37` 查看，根目录条目可用 `git ls-tree --name-only 0f781b37` 查看。在仓库根目录执行下列命令可得到去重后的方法与路径、已装配表及列名。它使用项目现有的 Python 环境，在临时目录展开固定提交。预期输出按顺序为 `2457 2973 544 1791 568`，最后两项分别为本次独有和旧基线独有的操作数。

<details>
<summary>展开已实跑的离线复核命令</summary>

```bash
repo_root=$(git rev-parse --show-toplevel) || exit 1
audit_dir=$(mktemp -d) || exit 1
git -C "$repo_root" archive 0f781b37 app api tests/openapi_baseline.json | tar -x -C "$audit_dir" || exit 1
(
  cd "$audit_dir" || exit 1
  env -i PATH="$PATH" PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_URL=auditdb:///unused-audit.sqlite DEBUG=false STRICT_API_ROUTER=true \
    ENABLE_STUB_ENDPOINTS=false ENABLE_SCHEDULER=false REDIS_CACHE_ENABLED=false \
    "$repo_root/.venv/bin/python" - <<'PY'
import json
import os
import secrets
import sys
from pathlib import Path
from sqlalchemy import event
from sqlalchemy.dialects import registry
from sqlalchemy.engine import Engine

os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
def guard(event_name, args):
    if event_name in {"socket.connect", "sqlite3.connect"}:
        raise RuntimeError("Offline inspection")
sys.addaudithook(guard)
def block_connection(*args, **kwargs):
    raise RuntimeError("Database connection disabled")
registry.register("auditdb", "sqlalchemy.dialects.sqlite.pysqlite", "SQLiteDialect_pysqlite")
event.listen(Engine, "do_connect", block_connection)
from app.main import app
from app.models.base import Base

methods = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
def operations(paths):
    return {(path, key.upper()) for path, item in paths.items() for key in item if key in methods}
paths = app.openapi()["paths"]
old = operations(json.loads(Path("tests/openapi_baseline.json").read_text())["paths"])
now = operations(paths)
tables = {t.name: [c.name for c in t.columns] for t in Base.metadata.tables.values()}
print("paths, operations, ORM, current-only, baseline-only:",
      len(paths), len(now), len(tables), len(now - old), len(old - now))
Path("contract.audit.json").write_text(
    json.dumps({"operations": sorted(now), "columns": tables}, ensure_ascii=False),
    encoding="utf-8")
print("snapshot", Path("contract.audit.json").resolve())
PY
)
```

</details>

<a id="source-index"></a>

### 8.2 逐项证据索引

表内的本仓路径相对于本报告。固定提交为 `0f781b37`，工作树补测文件的指纹见 2.3 节。上游源码按提交固定，授权与版本以所引协议和发布记录为准。

<details>
<summary>展开 26 组 PMS 源码与测试定位</summary>

| 编号 | 主题与核对点 | 仓库路径 |
|---|---|---|
| <a id="p01"></a>**P01** | **盘点与模块边界**。以固定提交的 Git 索引枚举目录。`MODULES` 的六项平台服务与十五个业务域是功能映射的分母。 | [app/modules/registry.py](../../app/modules/registry.py) · [.importlinter](../../.importlinter) · [app/plugins/core.py](../../app/plugins/core.py) · [app/plugins/hooks.py](../../app/plugins/hooks.py) · [app/modules/ecn/manifest.py](../../app/modules/ecn/manifest.py) · [docs/refactor/MODULE_MAP.md](../../docs/refactor/MODULE_MAP.md) |
| <a id="p02"></a>**P02** | **应用装配与依赖**。`create_api_router`、`app.include_router`、`startup_event` 给出装配顺序、严格模式和可选启动副作用。 | [app/main.py](../../app/main.py) · [app/api/v1/api.py](../../app/api/v1/api.py) · [app/api/deps.py](../../app/api/deps.py) · [app/core/config.py](../../app/core/config.py) · [api/requirements.txt](../../api/requirements.txt) · [app/api/requirements.txt](../../app/api/requirements.txt) |
| <a id="p03"></a>**P03** | **物理结构与 ORM**。本机 data/app.db 只读快照见附录 B。`get_engine`、`_ensure_sqlite_schema`、`RuntimePatchedSession`、模型导出与迁移文件解释三套计数的边界。 | [app/models/base.py](../../app/models/base.py) · [app/models/__init__.py](../../app/models/__init__.py) · [app/models/exports/](../../app/models/exports/) · [migrations/](../../migrations/) · [migrations/versions/](../../migrations/versions/) · [alembic/versions/](../../alembic/versions/) |
| <a id="p04"></a>**P04** | **API 快照、前端与兼容**。原始 OpenAPI 基线、请求客户端的解包/刷新、根 Provider、路由及项目工作台代码。运行时计量见附录 C。 | [tests/openapi_baseline.json](../../tests/openapi_baseline.json) · [tests/scripts/generate_openapi_baseline.py](../../tests/scripts/generate_openapi_baseline.py) · [frontend/package.json](../../frontend/package.json) · [frontend/src/main.jsx](../../frontend/src/main.jsx) · [frontend/src/App.jsx](../../frontend/src/App.jsx) · [frontend/src/routes/routeConfig.jsx](../../frontend/src/routes/routeConfig.jsx) · [frontend/src/services/api/client.js](../../frontend/src/services/api/client.js) · [app/services/project_workspace_service.py](../../app/services/project_workspace_service.py) |
| <a id="p05"></a>**P05** | **主体与授权**。两种项目过滤、两种项目访问 helper、租户级 ORM 监听、权限服务及前端角色入口。前端映射不代表租户实际赋权。 | [app/core/auth.py](../../app/core/auth.py) · [app/core/database/tenant_scope.py](../../app/core/database/tenant_scope.py) · [app/core/middleware/tenant_middleware.py](../../app/core/middleware/tenant_middleware.py) · [app/models/user.py](../../app/models/user.py) · [app/models/permission.py](../../app/models/permission.py) · [app/models/organization.py](../../app/models/organization.py) · [app/services/data_scope/project_filter.py](../../app/services/data_scope/project_filter.py) · [app/utils/permission_helpers.py](../../app/utils/permission_helpers.py) · [app/services/permission_management/permission_service.py](../../app/services/permission_management/permission_service.py) · [frontend/src/config/roleDashboardMap.js](../../frontend/src/config/roleDashboardMap.js) |
| <a id="p06"></a>**P06** | **测试证据**。目录、pytest 收集规则、五组离线用例、CI 和前端配置。权限失败发生在 mock 建立阶段。 | [pytest.ini](../../pytest.ini) · [tests/unit/test_stage_advance_service.py](../../tests/unit/test_stage_advance_service.py) · [tests/unit/test_permission_and_data_scope_normalization.py](../../tests/unit/test_permission_and_data_scope_normalization.py) · [tests/unit/test_acceptance_completion_service.py](../../tests/unit/test_acceptance_completion_service.py) · [tests/unit/test_project_risk_service.py](../../tests/unit/test_project_risk_service.py) · [tests/unit/test_project_filter.py](../../tests/unit/test_project_filter.py) · [.github/workflows/ci.yml](../../.github/workflows/ci.yml) · [frontend/vitest.config.js](../../frontend/vitest.config.js) · [frontend/playwright.config.js](../../frontend/playwright.config.js) |
| <a id="p07"></a>**P07** | **项目、机台、成员、闸门和健康度**。`read_projects`、`get_milestone_timeline`、`advance_project_stage`、`check_gate_detailed`、G7/G8、健康计算与阶段实例。 | [app/models/project/core.py](../../app/models/project/core.py) · [app/models/project/team.py](../../app/models/project/team.py) · [app/models/project/lifecycle.py](../../app/models/project/lifecycle.py) · [app/models/stage_instance.py](../../app/models/stage_instance.py) · [app/models/stage_template.py](../../app/models/stage_template.py) · [app/api/v1/endpoints/projects/project_crud.py](../../app/api/v1/endpoints/projects/project_crud.py) · [app/api/v1/endpoints/projects/milestones/crud.py](../../app/api/v1/endpoints/projects/milestones/crud.py) · [app/api/v1/endpoints/projects/status/stages.py](../../app/api/v1/endpoints/projects/status/stages.py) · [app/api/v1/endpoints/projects/gate_checks/gate_common.py](../../app/api/v1/endpoints/projects/gate_checks/gate_common.py) · [app/api/v1/endpoints/projects/gate_checks/gate_s7_s8.py](../../app/api/v1/endpoints/projects/gate_checks/gate_s7_s8.py) · [app/api/v1/endpoints/projects/gate_checks/gate_s8_s9.py](../../app/api/v1/endpoints/projects/gate_checks/gate_s8_s9.py) · [app/services/stage_advance_service.py](../../app/services/stage_advance_service.py) · [app/services/health_calculator.py](../../app/services/health_calculator.py) · [app/services/preset_stage_templates/templates/closure_stages.py](../../app/services/preset_stage_templates/templates/closure_stages.py) |
| <a id="p08"></a>**P08** | **WBS、任务与计划基线**。`WbsTemplate`、同表映射 `Task`、`TaskDependency`、`ScheduleBaseline`、统一任务、模板兼容端点和 WBS 建议。 | [app/models/progress.py](../../app/models/progress.py) · [app/models/task_center.py](../../app/models/task_center.py) · [app/models/project_schedule.py](../../app/models/project_schedule.py) · [app/api/v1/endpoints/progress_compat.py](../../app/api/v1/endpoints/progress_compat.py) · [app/services/ai_planning/wbs_decomposer.py](../../app/services/ai_planning/wbs_decomposer.py) |
| <a id="p09"></a>**P09** | **甘特与排程**。`_ensure_table`、`_cascade_reschedule_project`、`_has_path`、`get_critical_path`、交付排程与前端呈现/数据 Hook。 | [app/api/v1/endpoints/gantt_dependency.py](../../app/api/v1/endpoints/gantt_dependency.py) · [app/models/project_delivery.py](../../app/models/project_delivery.py) · [app/api/v1/endpoints/project_delivery/gantt.py](../../app/api/v1/endpoints/project_delivery/gantt.py) · [frontend/src/pages/GanttDependency/GanttTimeline.jsx](../../frontend/src/pages/GanttDependency/GanttTimeline.jsx) · [frontend/src/pages/GanttDependency/useGanttData.js](../../frontend/src/pages/GanttDependency/useGanttData.js) · [frontend/src/pages/GanttDependency/utils.js](../../frontend/src/pages/GanttDependency/utils.js) · [tests/unit/test_gantt_dependency_proj09.py](../../tests/unit/test_gantt_dependency_proj09.py) |
| <a id="p10"></a>**P10** | **成本、预算和挣值**。区分 `CostStatisticsService.get_summary`、`get_projects_cost_summary`、`_get_cost_breakdown_batch`、`actual_project_cost_filter` 和人工费率。 | [app/api/v1/endpoints/projects/costs/summary.py](../../app/api/v1/endpoints/projects/costs/summary.py) · [app/services/project_statistics_service.py](../../app/services/project_statistics_service.py) · [app/services/project_cost_aggregation_service.py](../../app/services/project_cost_aggregation_service.py) · [app/services/cost/cost_basis.py](../../app/services/cost/cost_basis.py) · [app/models/project/financial.py](../../app/models/project/financial.py) · [app/models/budget.py](../../app/models/budget.py) · [app/services/evm_service.py](../../app/services/evm_service.py) · [app/services/cost/labor_cost_service.py](../../app/services/cost/labor_cost_service.py) · [app/services/cost/labor_cost_utils.py](../../app/services/cost/labor_cost_utils.py) · [app/services/hourly_rate_service.py](../../app/services/hourly_rate_service.py) |
| <a id="p11"></a>**P11** | **工时与统一审批**。`Timesheet`、提交处理、11 类注册适配器、节点任务、处理人与审批记录。 | [app/models/timesheet.py](../../app/models/timesheet.py) · [app/api/v1/endpoints/timesheet/workflow.py](../../app/api/v1/endpoints/timesheet/workflow.py) · [app/models/approval/](../../app/models/approval/) · [app/services/approval_engine/adapters/__init__.py](../../app/services/approval_engine/adapters/__init__.py) · [app/services/approval_engine/engine/core.py](../../app/services/approval_engine/engine/core.py) · [app/services/approval_engine/engine/submit.py](../../app/services/approval_engine/engine/submit.py) · [app/services/approval_engine/engine/approve.py](../../app/services/approval_engine/engine/approve.py) · [app/services/approval_engine/execution_logger.py](../../app/services/approval_engine/execution_logger.py) |
| <a id="p12"></a>**P12** | **ECN**。旧路径导出、模块内主表/影响关系、按评估部门分支的实际提交、独立审批服务与基本状态机。 | [app/api/v1/endpoints/ecn/__init__.py](../../app/api/v1/endpoints/ecn/__init__.py) · [app/modules/ecn/models/core.py](../../app/modules/ecn/models/core.py) · [app/modules/ecn/models/evaluation_approval.py](../../app/modules/ecn/models/evaluation_approval.py) · [app/modules/ecn/models/material_impact.py](../../app/modules/ecn/models/material_impact.py) · [app/modules/ecn/api/core.py](../../app/modules/ecn/api/core.py) · [app/modules/ecn/api/approval.py](../../app/modules/ecn/api/approval.py) · [app/modules/ecn/api/execution.py](../../app/modules/ecn/api/execution.py) · [app/core/state_machine/ecn.py](../../app/core/state_machine/ecn.py) |
| <a id="p13"></a>**P13** | **风险台账与风险预测**。台账模型/风险评分、`get_risks`、`get_risk_list` 缺表分支、空审计 helper、预测服务和测试涉及的另一个同名服务。 | [app/models/project_risk.py](../../app/models/project_risk.py) · [app/api/v1/endpoints/projects/risks.py](../../app/api/v1/endpoints/projects/risks.py) · [app/services/project_risk/project_risk_service.py](../../app/services/project_risk/project_risk_service.py) · [app/services/project_risk/auto_risk_service.py](../../app/services/project_risk/auto_risk_service.py) · [app/services/project/project_risk_service.py](../../app/services/project/project_risk_service.py) |
| <a id="p14"></a>**P14** | **FAT、SAT 与终验**。`complete_acceptance`、必检项/阻塞规则、条件性联动、状态机、签字/报告、开票申请及维护计划。 | [app/models/acceptance.py](../../app/models/acceptance.py) · [app/api/v1/endpoints/acceptance/order_workflow.py](../../app/api/v1/endpoints/acceptance/order_workflow.py) · [app/api/v1/endpoints/acceptance/utils.py](../../app/api/v1/endpoints/acceptance/utils.py) · [app/services/acceptance_completion_service.py](../../app/services/acceptance_completion_service.py) · [app/core/state_machine/acceptance.py](../../app/core/state_machine/acceptance.py) · [app/api/v1/endpoints/acceptance/signatures.py](../../app/api/v1/endpoints/acceptance/signatures.py) · [app/api/v1/endpoints/acceptance/reports.py](../../app/api/v1/endpoints/acceptance/reports.py) |
| <a id="p15"></a>**P15** | **Schema 差异来源**。物理表、已装配模型、历史迁移、视图定义和校验结果以附录 B 快照为准。 | [app/models/project/core.py](../../app/models/project/core.py) · [app/models/progress.py](../../app/models/progress.py) · [app/models/change_impact.py](../../app/models/change_impact.py) · [app/models/material.py](../../app/models/material.py) · [migrations/](../../migrations/) |
| <a id="p16"></a>**P16** | **租户开通与 Python 扩展**。`require_module`、`MODULE_GATING_MODE`、租户模块服务、旧 ECN 路径和插件生命周期。 | [app/models/tenant.py](../../app/models/tenant.py) · [app/models/tenant_module.py](../../app/models/tenant_module.py) · [app/services/tenant_module_service.py](../../app/services/tenant_module_service.py) · [app/api/deps.py](../../app/api/deps.py) · [app/core/config.py](../../app/core/config.py) · [app/plugins/core.py](../../app/plugins/core.py) · [app/api/v1/endpoints/ecn/__init__.py](../../app/api/v1/endpoints/ecn/__init__.py) · [app/modules/presale/manifest.py](../../app/modules/presale/manifest.py) |
| <a id="p17"></a>**P17** | **AI 与运行边界**。`run_presale_agent` 与工具注册、异步作业与恢复、真实模型/模拟/规则回退、自动工时日志与人员推荐。 | [app/modules/presale/services/presale_agent_orchestrator.py](../../app/modules/presale/services/presale_agent_orchestrator.py) · [app/modules/presale/services/presale_tool_registry.py](../../app/modules/presale/services/presale_tool_registry.py) · [app/api/v1/endpoints/ai_jobs.py](../../app/api/v1/endpoints/ai_jobs.py) · [app/services/ai_job_service.py](../../app/services/ai_job_service.py) · [app/services/ai_client_service.py](../../app/services/ai_client_service.py) · [app/services/ai_feedback_service.py](../../app/services/ai_feedback_service.py) · [app/services/work_log_auto_generator.py](../../app/services/work_log_auto_generator.py) · [app/services/staff_matching/matching.py](../../app/services/staff_matching/matching.py) · [app/services/sales_prediction_service.py](../../app/services/sales_prediction_service.py) |
| <a id="p18"></a>**P18** | **启动、镜像与部署**。容器构建依赖、MySQL/Redis/反代、四 worker、进程内任务、Vercel 部署入口及监控。 | [start.sh](../../start.sh) · [start-dev.sh](../../start-dev.sh) · [api/index.py](../../api/index.py) · [vercel.json](../../vercel.json) · [docker/Dockerfile](../../docker/Dockerfile) · [docker/Dockerfile.fullstack](../../docker/Dockerfile.fullstack) · [docker/docker-compose.yml](../../docker/docker-compose.yml) · [docker/docker-compose.production.yml](../../docker/docker-compose.production.yml) · [app/utils/scheduler.py](../../app/utils/scheduler.py) · [app/scheduler_progress.py](../../app/scheduler_progress.py) · [monitoring/](../../monitoring/) |
| <a id="p19"></a>**P19** | **存量质量基线**。第二十批集成测试记录、静态权限扫描分母、真实路由/契约与 stub 门禁。 | [PROJECT_NOTES.md](../../PROJECT_NOTES.md) · [PERMISSION_COVERAGE_AUDIT.json](../../PERMISSION_COVERAGE_AUDIT.json) · [.github/workflows/contract_drift.yml](../../.github/workflows/contract_drift.yml) · [.github/workflows/guard-router-strict.yml](../../.github/workflows/guard-router-strict.yml) · [.github/workflows/guard-stub-defaults.yml](../../.github/workflows/guard-stub-defaults.yml) · [scripts/audit_permission_coverage.py](../../scripts/audit_permission_coverage.py) |
| <a id="p20"></a>**P20** | **售前与 CRM**。客户、线索/商机、报价、合同与项目源 ID。 | [app/models/project/customer.py](../../app/models/project/customer.py) · [app/models/sales/leads.py](../../app/models/sales/leads.py) · [app/models/sales/quotes.py](../../app/models/sales/quotes.py) · [app/models/sales/contracts.py](../../app/models/sales/contracts.py) · [app/models/project/core.py](../../app/models/project/core.py) · [app/modules/presale/](../../app/modules/presale/) |
| <a id="p21"></a>**P21** | **审计现状**。请求上下文、销售操作日志、售前证据包及风险台账审计空实现的直接证据。 | [app/middleware/audit.py](../../app/middleware/audit.py) · [app/models/sales/operation_log.py](../../app/models/sales/operation_log.py) · [app/services/sales/contract_operation_audit.py](../../app/services/sales/contract_operation_audit.py) · [app/modules/presale/services/audit_pack_generator.py](../../app/modules/presale/services/audit_pack_generator.py) · [app/api/v1/endpoints/projects/risks.py](../../app/api/v1/endpoints/projects/risks.py) |
| <a id="p22"></a>**P22** | **分析、告警、通知与文件**。真实报表框架、项目经理看板、告警规则、通知分发、文件生命周期。 | [app/services/dashboard/adapters/pm_view.py](../../app/services/dashboard/adapters/pm_view.py) · [app/services/report_framework/engine.py](../../app/services/report_framework/engine.py) · [app/services/alert/rule_engine/condition_evaluator.py](../../app/services/alert/rule_engine/condition_evaluator.py) · [app/services/notification/unified_notification_service.py](../../app/services/notification/unified_notification_service.py) · [app/services/document_file_lifecycle.py](../../app/services/document_file_lifecycle.py) · [app/api/v1/endpoints/project_workspace.py](../../app/api/v1/endpoints/project_workspace.py) |
| <a id="p23"></a>**P23** | **工程、研发、战略与 PMO**。技术规格、评审、研发项目与费用分摊、战略 KPI 和 PMO 立项/结项。 | [app/models/technical_review.py](../../app/models/technical_review.py) · [app/models/technical_spec.py](../../app/models/technical_spec.py) · [app/models/rd_project.py](../../app/models/rd_project.py) · [app/services/rd_report_data_service.py](../../app/services/rd_report_data_service.py) · [app/api/v1/endpoints/rd_project/allocation.py](../../app/api/v1/endpoints/rd_project/allocation.py) · [app/models/strategy/core.py](../../app/models/strategy/core.py) · [app/models/pmo/initiation_phase.py](../../app/models/pmo/initiation_phase.py) · [app/models/pmo/resource_closure.py](../../app/models/pmo/resource_closure.py) |
| <a id="p24"></a>**P24** | **BOM、采购、仓储与齐套**。物料/BOM、供应商、采购收货、外协、库存服务及齐套。 | [app/models/material.py](../../app/models/material.py) · [app/models/vendor.py](../../app/models/vendor.py) · [app/models/purchase.py](../../app/models/purchase.py) · [app/models/outsourcing.py](../../app/models/outsourcing.py) · [app/api/v1/endpoints/purchase/receipts.py](../../app/api/v1/endpoints/purchase/receipts.py) · [app/services/assembly_kit_service.py](../../app/services/assembly_kit_service.py) · [app/services/inventory/stock_query_service.py](../../app/services/inventory/stock_query_service.py) |
| <a id="p25"></a>**P25** | **生产、质量与售后**。生产计划、工单/报工、质量检验、服务工单、SLA 和安装派工。 | [app/models/production/production_plan.py](../../app/models/production/production_plan.py) · [app/models/production/work_order.py](../../app/models/production/work_order.py) · [app/models/production/work_report.py](../../app/models/production/work_report.py) · [app/api/v1/endpoints/production/quality.py](../../app/api/v1/endpoints/production/quality.py) · [app/models/production/quality_inspection.py](../../app/models/production/quality_inspection.py) · [app/models/service/ticket.py](../../app/models/service/ticket.py) · [app/models/installation_dispatch.py](../../app/models/installation_dispatch.py) · [app/services/sla_service.py](../../app/services/sla_service.py) |
| <a id="p26"></a>**P26** | **人力与绩效**。员工与任职模型、薪酬记录、岗位职级、工时与绩效。 | [app/models/organization.py](../../app/models/organization.py) · [app/api/v1/endpoints/organization/positions.py](../../app/api/v1/endpoints/organization/positions.py) · [app/models/timesheet.py](../../app/models/timesheet.py) · [app/models/qualification.py](../../app/models/qualification.py) · [app/models/engineer_performance/](../../app/models/engineer_performance/) · [app/models/performance/](../../app/models/performance/) |

</details>

<details>
<summary>展开 10 组 NocoBase 官方源码与文档</summary>

| 编号 | 核查内容 | 官方依据 |
|---|---|---|
| <a id="n01"></a>**N01** | **可复查的版本**。Git 远端 `HEAD` 与 Core 预发布标签分开查询；对照 V2 稳定标签的随包文件。 | [V3 审计提交](https://github.com/nocobase/nocobase/commit/83ea7157a855287cf2def851b893d9f380945e60) · [Core 2026-12-09.1 预发布](https://github.com/nocobase/nocobase/releases/tag/nocobase-v3-beta%2F2026-12-09.1) · [V2 对照标签](https://github.com/nocobase/nocobase/tree/v2.2.58) · [发布记录](https://github.com/nocobase/nocobase/releases) |
| <a id="n02"></a>**N02** | **V2 与 V3 产品差异**。V2 的 Koa、Sequelize、FlowEngine 和工作流依赖取自固定标签。跨代迁移与产品维护以官方 FAQ 为据。 | [两代比较](https://docs.nocobase.com/faq/from-v2/) · [V2 Server](https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/packages/core/server/package.json) · [V2 Database](https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/packages/core/database/package.json) · [V2 FlowEngine](https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/packages/core/flow-engine/package.json) · [V2 工作流](https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/packages/plugins/@nocobase/plugin-workflow/package.json) · [V2 数据源与 ACL](https://nocode.docs.nocobase.com/plugin-development/server/data-source-manager) · [V2.0 发布与 AI Employees](https://www.nocobase.com/blog/nocobase-2-0-officially-released/) |
| <a id="n03"></a>**N03** | **既有服务与外部数据**。远程 HTTP、数据库连接、可读/可写边界及独立运行。 | [已有业务系统集成](https://docs.nocobase.com/faq/existing-systems/) · [数据库架构](https://docs.nocobase.com/core/framework/database/overview/) · [packages/libs/db/README.zh-CN.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/db/README.zh-CN.md) |
| <a id="n04"></a>**N04** | **V3 基座与插件装配**。固定提交的客户端、服务端、CLI、包导出、宿主库及模板配置。App Foundation 可检视能力的注册、配置和使用。 | [packages/templates/app-template-default/server/plugins.ts](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default/server/plugins.ts) · [packages/templates/app-template-default/client/plugins.ts](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default/client/plugins.ts) · [packages/templates/app-template-default/cli/plugins.ts](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default/cli/plugins.ts) · [packages/templates/app-template-default/package.json](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default/package.json) · [packages/app/app-server/package.json](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/app/app-server/package.json) · [packages/app/app-client/package.json](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/app/app-client/package.json) · [插件结构](https://docs.nocobase.com/core/extension-development/plugin-structure/) · [App Foundation](https://docs.nocobase.com/core/using-plugins/application-support/foundation/) |
| <a id="n05"></a>**N05** | **数据模型、认证与授权**。关系、元数据、方言、Knex 和授权服务、作用域及规则的组合。 | [packages/libs/db/package.json](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/db/package.json) · [packages/libs/db/docs/zh-CN/database/overview.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/db/docs/zh-CN/database/overview.md) · [packages/libs/authorization/README.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/authorization/README.md) · [packages/plugins/app-plugin-authentication/package.json](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-authentication/package.json) · [身份与数据范围](https://docs.nocobase.com/core/developing-apps/authentication-and-permissions/) · [默认数据访问](https://docs.nocobase.com/core/using-plugins/authorization/default-access/) · [共享规则](https://docs.nocobase.com/core/using-plugins/authorization/sharing-rules/) |
| <a id="n06"></a>**N06** | **生命周期、商业审批与审计**。开源生命周期库、商业审批、任务中心、协调插件与企业审计专题分别核查。 | [packages/libs/lifecycle/README.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/lifecycle/README.md) · [packages/libs/audit](https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/audit) · [工作流与协作插件分级](https://docs.nocobase.com/core/using-plugins/overview/) · [审批专题](https://docs.nocobase.com/core/using-plugins/collaboration/approval/) · [审计专题](https://docs.nocobase.com/core/using-plugins/application-support/audit-logs/) |
| <a id="n07"></a>**N07** | **许可证与商业边界**。V3 协议第 3–7 节、官网权益，以及新旧 V2 源码随包条款。商业合同以签署文本为准。 | [V3 固定提交的协议](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/LICENSE.txt) · [官网 V3 协议](https://www.nocobase.com/license/) · [版本权益](https://www.nocobase.com/pricing/) · [V2.2.58 随包协议](https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/LICENSE.txt) · [历史 2.0 分支协议](https://github.com/nocobase/nocobase/blob/ce5882b643353fcb8e56b96cb7040f731c8988a9/LICENSE.txt) · [官网 V2 协议](https://nocode.nocobase.com/en/agreement) |
| <a id="n08"></a>**N08** | **Agent 与知识**。运行身份、能力清单、业务工具、会话与知识集成。可用包及模板的注册要分别核对。 | [packages/plugins/app-plugin-agents/README.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-agents/README.md) · [packages/plugins/app-plugin-agents/server/cli/run-credential.ts](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-agents/server/cli/run-credential.ts) · [packages/plugins/app-plugin-knowledge](https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-knowledge) · [Agents 专题](https://docs.nocobase.com/core/using-plugins/agents-and-knowledge/agents/) · [插件索引](https://docs.nocobase.com/core/reference/plugins/) |
| <a id="n09"></a>**N09** | **消息与一致性**。公共 broker 契约、默认 inMemory、事务 outbox/inbox、订阅去重与本地事务范围。 | [packages/libs/message-broker/README.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/message-broker/README.md) · [packages/plugins/app-plugin-message-broker](https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-message-broker) · [packages/libs/jobs](https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/jobs) · [既有系统与远程事务](https://docs.nocobase.com/faq/existing-systems/) |
| <a id="n10"></a>**N10** | **应用运行与工程治理**。Core 应用结构、ServiceProvider 和公开 Token，Studio 与已发布应用的运行边界。 | [README.md](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/README.md) · [packages/templates/app-template-default/server/app.ts](https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default/server/app.ts) · [packages/libs/service-provider](https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/service-provider) · [框架总览](https://docs.nocobase.com/core/framework/overview/) · [Core 概述](https://docs.nocobase.com/core/) |

</details>

<a id="inventory"></a>

## 附录 A · 完整目录索引

统计基准为正文所列 PMS 提交，根目录另有 24 个跟踪文件。下表的文件数包含子目录；选择目录名可打开仓库相应位置。

| 顶层目录 | 跟踪文件 | 用途 |
|---|---:|---|
| [.github](../../.github/) | 11 | CI、契约及质量检查 |
| [.gstack](../../.gstack/) | 18 | 仓库 QA 配置与脚本 |
| [.issues](../../.issues/) | 1 | 历史问题记录 |
| [.sisyphus](../../.sisyphus/) | 1 | 项目辅助配置 |
| [.specify](../../.specify/) | 11 | 规范和模板 |
| [.tasks](../../.tasks/) | 1 | 项目任务记录 |
| [alembic](../../alembic/) | 8 | Alembic 版本文件 |
| [api](../../api/) | 2 | 部署适配与依赖清单 |
| [app](../../app/) | 2,440 | 主应用和包内测试 |
| [archives](../../archives/) | 2 | 历史归档 |
| [attachments](../../attachments/) | 1 | 附件目录占位或跟踪文件 |
| [data](../../data/) | 54 | 跟踪的数据和样例资料 |
| [docker](../../docker/) | 13 | 镜像、反向代理和 Compose |
| [docs](../../docs/) | 452 | 设计、契约、操作说明和历史文档 |
| [frontend](../../frontend/) | 2,786 | Web 客户端与前端测试 |
| [hooks](../../hooks/) | 1 | 仓库钩子 |
| [migrations](../../migrations/) | 362 | SQL 与 Python 迁移 |
| [monitoring](../../monitoring/) | 3 | 监控配置 |
| [reports](../../reports/) | 1 | 报告目录 |
| [scripts](../../scripts/) | 300 | 运维、诊断、导入和核对工具 |
| [templates](../../templates/) | 10 | 文档与表格模板 |
| [tests](../../tests/) | 2,116 | 后端测试及契约基线 |

<details>
<summary>展开全部 1,100 个目录的父子索引</summary>

每行列出该父目录的直接子目录，组合两列得到完整相对路径。没有子目录的叶节点已在父行列出。

| 父目录 | 直接子目录 |
|---|---|
| `.` | `.github`、`.gstack`、`.issues`、`.sisyphus`、`.specify`、`.tasks`、`alembic`、`api`、`app`、`archives`、`attachments`、`data`、`docker`、`docs`、`frontend`、`hooks`、`migrations`、`monitoring`、`reports`、`scripts`、`templates`、`tests` |
| `.github` | `ISSUE_TEMPLATE`、`workflows` |
| `.gstack` | `qa-scripts` |
| `.issues` | `closed` |
| `.specify` | `memory`、`scripts`、`templates` |
| `.specify/scripts` | `bash` |
| `alembic` | `versions` |
| `app` | `api`、`common`、`core`、`middleware`、`models`、`modules`、`plugins`、`report_configs`、`schemas`、`services`、`templates`、`tests`、`utils` |
| `app/api` | `v1` |
| `app/api/v1` | `core`、`endpoints` |
| `app/api/v1/endpoints` | `_shared`、`acceptance`、`alerts`、`analytics`、`approvals`、`assembly_kit`、`bom`、`bonus`、`budget`、`business_support`、`business_support_orders`、`cost_endpoints`、`culture_wall`、`customers`、`dashboard`、`data_import_export`、`departments`、`documents`、`ecn`、`engineer_performance`、`engineers`、`hourly_rate`、`hr_management`、`installation_dispatch`、`inventory`、`issues`、`kit_check`、`kit_rate`、`management_rhythm`、`material_demands`、`materials`、`my`、`notifications`、`organization`、`outsourcing`、`performance`、`permissions`、`pitfalls`、`pmo`、`presale`、`procurement`、`production`、`project_delivery`、`project_review`、`projects`、`purchase`、`qualification`、`rd_project`、`report_center`、`reports`、`sales`、`scheduler`、`service`、`shortage`、`sla`、`staff_matching`、`standard_costs`、`strategy`、`task_center`、`technical_review`、`technical_spec`、`template_configs`、`timesheet`、`users`、`warehouse` |
| `app/api/v1/endpoints/acceptance` | `issues`、`templates` |
| `app/api/v1/endpoints/alerts` | `statistics` |
| `app/api/v1/endpoints/assembly_kit` | `kit_analysis` |
| `app/api/v1/endpoints/bonus` | `allocation_sheets` |
| `app/api/v1/endpoints/business_support_orders` | `delivery_orders`、`sales_orders` |
| `app/api/v1/endpoints/outsourcing` | `payments` |
| `app/api/v1/endpoints/performance` | `individual` |
| `app/api/v1/endpoints/production` | `capacity`、`work_orders` |
| `app/api/v1/endpoints/projects` | `approvals`、`costs`、`evaluations`、`gate_checks`、`machines`、`members`、`milestones`、`progress`、`resource_plan`、`roles`、`stages`、`status`、`timesheet`、`work_logs`、`workload` |
| `app/api/v1/endpoints/report_center` | `generate` |
| `app/api/v1/endpoints/sales` | `assessments`、`contracts`、`invoices`、`leads`、`payments`、`team`、`templates`、`utils` |
| `app/api/v1/endpoints/service` | `knowledge`、`tickets` |
| `app/api/v1/endpoints/shortage` | `analytics`、`detection`、`handling` |
| `app/common` | `crud`、`dashboard`、`reports`、`statistics`、`workflow` |
| `app/core` | `database`、`middleware`、`permissions`、`schemas`、`state_machine` |
| `app/models` | `ai_planning`、`approval`、`bom`、`business_support`、`ecn`、`engineer_performance`、`enums`、`exports`、`performance`、`pmo`、`presale`、`production`、`project`、`sales`、`service`、`shortage`、`strategy` |
| `app/models/exports` | `complete` |
| `app/modules` | `ecn`、`presale` |
| `app/modules/ecn` | `api`、`models`、`services` |
| `app/modules/ecn/services` | `approval`、`bom_analysis`、`integration`、`knowledge`、`notification` |
| `app/modules/presale` | `api`、`models`、`services` |
| `app/modules/presale/api` | `advantage_products`、`assessments`、`presale_analytics`、`quotes`、`requirements_cluster`、`solution_credits`、`tickets` |
| `app/plugins` | `installed` |
| `app/report_configs` | `acceptance`、`department`、`inventory`、`meeting`、`project`、`sales`、`template`、`timesheet` |
| `app/schemas` | `approval`、`business_support`、`engineer_performance`、`production`、`project`、`project_review`、`sales`、`stage_template`、`strategy` |
| `app/services` | `acceptance`、`acceptance_approval`、`ai_planning`、`alert`、`approval_engine`、`best_practices`、`bom_attributes`、`bonus`、`business_support_reports`、`business_support_utils`、`cache`、`channel_handlers`、`collaboration_rating`、`contract_approval`、`cost`、`dashboard`、`dashboard_adapters`、`data_integrity`、`data_scope`、`ecn`、`ecn_cost_impact_service`、`employee_performance`、`engineer_performance`、`export`、`inventory`、`invoice_auto_service`、`kit_rate`、`knowledge`、`lead_priority_scoring`、`machine_custom`、`manager_performance`、`material`、`notification`、`otd`、`outsourcing_workflow`、`performance_collector`、`performance_service`、`permission_management`、`pitfall`、`pmo_cockpit`、`pmo_initiation`、`presale`、`preset_stage_templates`、`procurement_analysis`、`production`、`project`、`project_change_requests`、`project_cost_prediction`、`project_crud`、`project_members`、`project_performance`、`project_report_auto`、`project_review_ai`、`project_risk`、`purchase`、`purchase_workflow`、`quote_approval`、`report`、`report_data_generation`、`report_framework`、`resource_allocation_service`、`role_management`、`sales`、`sales_reminder`、`service`、`shortage`、`shortage_alerts`、`shortage_analytics`、`staff_matching`、`stage_instance`、`stage_template`、`statistics`、`status_handlers`、`strategy`、`team_performance`、`template_report`、`timesheet`、`unified_import`、`views` |
| `app/services/alert` | `rule_engine` |
| `app/services/approval_engine` | `adapters`、`engine`、`notify` |
| `app/services/dashboard` | `adapters` |
| `app/services/notification` | `channels`、`handlers` |
| `app/services/preset_stage_templates` | `templates` |
| `app/services/preset_stage_templates/templates` | `execution`、`standard` |
| `app/services/production` | `capacity`、`exception`、`material_tracking` |
| `app/services/report_framework` | `adapters`、`data_sources`、`expressions`、`formatters`、`generators`、`renderers` |
| `app/services/sales` | `contract`、`cost`、`engines` |
| `app/services/strategy` | `annual_work_service`、`decomposition`、`kpi_collector`、`kpi_service`、`review` |
| `app/services/timesheet` | `reminder`、`reminders` |
| `app/templates` | `email` |
| `app/tests` | `services` |
| `app/tests/services` | `approval_workflow`、`backup`、`base_approval_workflow`、`core`、`cost`、`data_scope`、`engineer_performance`、`file_upload`、`inventory`、`knowledge`、`material_procurement`、`notification`、`permission_management`、`procurement_analysis`、`production`、`production_progress`、`profit`、`project_data_flow`、`project_management`、`purchase`、`purchase_workflow`、`quality`、`report_framework`、`role_management`、`sales`、`unified_import` |
| `app/tests/services/report_framework` | `adapters` |
| `app/utils` | `exports`、`scheduled_tasks`、`scheduler_config`、`spec_extractor` |
| `data` | `demo`、`quotation_samples`、`scoring_rules` |
| `docker` | `nginx` |
| `docker/nginx` | `conf.d`、`modsecurity`、`ssl` |
| `docs` | `ai-agents`、`ai-planning-assistant`、`api`、`api-audit`、`architecture`、`archive`、`backup`、`dashboard`、`database`、`deployment`、`design`、`development`、`examples`、`guides`、`modules`、`multi-tenant`、`operations`、`plans`、`production`、`production-progress`、`purchase-intelligence`、`purchase_integration`、`refactor`、`reports`、`root-docs-archive`、`security`、`technical`、`templates`、`testing`、`user-guide`、`user-guides` |
| `docs/api` | `sales` |
| `docs/archive` | `stale-docs-20260704` |
| `docs/archive/stale-docs-20260704` | `implementation`、`modules`、`progress`、`reports`、`security` |
| `docs/archive/stale-docs-20260704/modules` | `hr`、`production` |
| `docs/database` | `sales` |
| `docs/modules` | `acceptance`、`alert`、`ecn`、`hr`、`procurement`、`production`、`project`、`sales` |
| `docs/production-progress` | `admin-manual`、`api`、`best-practices`、`design`、`user-manuals` |
| `docs/refactor` | `module-map` |
| `docs/root-docs-archive` | `20260704` |
| `docs/templates` | `nonstandard-automation` |
| `docs/templates/nonstandard-automation` | `advanced`、`base`、`table-fields` |
| `docs/user-guide` | `sales` |
| `frontend` | `.gstack`、`data`、`e2e`、`public`、`scripts`、`src` |
| `frontend/.gstack` | `qa-reports` |
| `frontend/.gstack/qa-reports` | `screenshots` |
| `frontend/e2e` | `helpers` |
| `frontend/src` | `components`、`config`、`context`、`core`、`hooks`、`lib`、`pages`、`routes`、`services`、`temp`、`test`、`types`、`utils` |
| `frontend/src/components` | `acceptance`、`administrative`、`administrative-manager-workstation`、`ai`、`alert-center`、`alert-statistics`、`approval`、`approval-center`、`assembler-task`、`assessment`、`board`、`business-support`、`chairman-workstation`、`charts`、`common`、`contract-management`、`cost`、`culture`、`customer-360`、`customer-communication`、`customer-satisfaction`、`customer-service`、`customer-service-dashboard`、`dashboard`、`delivery-management`、`dependency`、`ecn`、`engineer`、`evaluation`、`finance-dashboard`、`hr`、`installation-dispatch`、`invoice-management`、`issue`、`issue-template-management`、`itr`、`knowledge-base`、`layout`、`lead-assessment`、`lead-management`、`login`、`material-analysis`、`material-readiness`、`monthlySummary`、`opportunity`、`opportunity-board`、`otd`、`payment-management`、`performance`、`pmo`、`presales`、`procurement-analysis`、`procurement-manager-dashboard`、`production`、`project`、`project-closure`、`project-detail`、`project-phase`、`project-review`、`purchase`、`purchase-orders`、`qualification`、`quote`、`quote-cost-management`、`risk-management`、`sales`、`sales-director`、`sales-manager-workstation`、`schedule-board`、`service`、`service-analytics`、`service-knowledge-base`、`service-record`、`task-center`、`timesheet`、`ui`、`user-management`、`weightConfig`、`worker-workstation` |
| `frontend/src/components/administrative` | `__tests__` |
| `frontend/src/components/ai` | `__tests__` |
| `frontend/src/components/business-support` | `__tests__` |
| `frontend/src/components/business-support/__tests__` | `__snapshots__` |
| `frontend/src/components/charts` | `__tests__`、`business` |
| `frontend/src/components/charts/__tests__` | `__snapshots__` |
| `frontend/src/components/common` | `__tests__` |
| `frontend/src/components/common/__tests__` | `__snapshots__` |
| `frontend/src/components/dashboard` | `__tests__` |
| `frontend/src/components/dashboard/__tests__` | `__snapshots__` |
| `frontend/src/components/delivery-management` | `__tests__` |
| `frontend/src/components/ecn` | `dialogs`、`hooks` |
| `frontend/src/components/finance-dashboard` | `__tests__` |
| `frontend/src/components/hr` | `hooks`、`tabs` |
| `frontend/src/components/installation-dispatch` | `__tests__` |
| `frontend/src/components/invoice-management` | `dialogs` |
| `frontend/src/components/layout` | `__tests__`、`sidebarConfig` |
| `frontend/src/components/opportunity` | `__tests__` |
| `frontend/src/components/presales` | `workstation` |
| `frontend/src/components/procurement-manager-dashboard` | `__tests__` |
| `frontend/src/components/procurement-manager-dashboard/__tests__` | `__snapshots__` |
| `frontend/src/components/production` | `assembler` |
| `frontend/src/components/project` | `__tests__`、`steps`、`timeline` |
| `frontend/src/components/project/__tests__` | `__snapshots__` |
| `frontend/src/components/purchase` | `hooks`、`orders` |
| `frontend/src/components/purchase/orders` | `__tests__` |
| `frontend/src/components/quote` | `__tests__` |
| `frontend/src/components/sales` | `__tests__`、`payment`、`team` |
| `frontend/src/components/sales/__tests__` | `__snapshots__` |
| `frontend/src/components/sales/team` | `components`、`hooks`、`utils` |
| `frontend/src/components/ui` | `__tests__` |
| `frontend/src/components/ui/__tests__` | `__snapshots__` |
| `frontend/src/context` | `__tests__` |
| `frontend/src/core` | `__tests__`、`components`、`hooks` |
| `frontend/src/core/__tests__` | `integration` |
| `frontend/src/core/components` | `Dashboard`、`DataTable`、`FilterPanel`、`Form` |
| `frontend/src/core/components/DataTable` | `__tests__` |
| `frontend/src/core/components/FilterPanel` | `__tests__` |
| `frontend/src/core/hooks` | `__tests__` |
| `frontend/src/hooks` | `__tests__` |
| `frontend/src/lib` | `__tests__`、`constants`、`permission`、`roleConfig`、`utils` |
| `frontend/src/lib/permission` | `__tests__` |
| `frontend/src/pages` | `AIStaffMatching`、`Acceptance`、`AcceptanceExecution`、`AcceptanceManagement`、`AcceptanceTemplateManagement`、`AdministrativeApprovals`、`AfterSales`、`AlertCenter`、`AlertSubscriptionSettings`、`ApprovalCenter`、`ApprovalDesigner`、`ArrivalDetail`、`AssemblyKitBoard`、`AuditPack`、`BOMManagement`、`BiddingCenter`、`BiddingDetail`、`BomAssemblyAttrs`、`CompanyCertifications`、`ContractApproval`、`CostAccounting`、`CostTemplateManagement`、`CpqConfigurator`、`CustomerCommunication`、`CustomerList`、`CustomerManagement`、`CustomerServiceDashboard`、`DataImportExport`、`DeliveryManagement`、`DepartmentManagement`、`DependencyCheck`、`ECNOverdueAlerts`、`EmployeeProfileList`、`EngineerKnowledge`、`EngineerWorkstation`、`ExceptionManagement`、`FinancialReports`、`GanttDependency`、`GoodsReceiptNew`、`HRManagement`、`InitiationManagement`、`InventoryAnalysis`、`IssueStatisticsSnapshot`、`KPIList`、`KnowledgeBase`、`LeadAssessment`、`LeaveManagement`、`LessonsLearnedLibrary`、`MachineManagement`、`MaterialReadiness`、`MaterialTracking`、`OperationDashboard`、`OpportunityBoard`、`OpportunityManagement`、`OrganizationManagement`、`PaymentApproval`、`PaymentManagement`、`PerformanceContract`、`PermissionManagement`、`PositionManagement`、`PresaleAgent`、`PresaleProposalReview`、`PresaleProposals`、`PresaleTemplates`、`PresaleTicketBoard`、`PresaleUsageFeedback`、`PresalesManagerWorkstation`、`PresalesTasks`、`ProcurementEngineerWorkstation`、`ProductionExceptionList`、`ProductionPlanList`、`ProjectBoard`、`ProjectClosureManagement`、`ProjectDeliverySchedule`、`ProjectDetail`、`ProjectPhaseManagement`、`ProjectReviewDetail`、`ProjectRoles`、`ProjectSettlement`、`ProjectStaffingNeed`、`ProjectStageView`、`ProjectTaskList`、`PurchaseMaterialCostManagement`、`PurchaseOrderDetail`、`PurchaseOrderFromBOM`、`PurchaseOrders`、`PurchaseRequestDetail`、`PurchaseRequestNew`、`QualificationManagement`、`QuoteCostAnalysis`、`QuoteCreateEdit`、`QuoteManagement`、`RdProjectDetail`、`RdProjectList`、`ReceivableManagement`、`RequirementSurvey`、`RoleManagement`、`SalesAI`、`SalesFunnel`、`SalesProjectTrack`、`SalesTarget`、`SalesTeam`、`SalesTemplateCenter`、`SchedulerConfigManagement`、`SchedulerMonitoringDashboard`、`ServiceAnalytics`、`ServiceKnowledgeBase`、`ServiceRecord`、`Settings`、`ShortageAlert`、`ShortageManagement`、`ShortageReportDetail`、`SolutionDetail`、`SolutionList`、`StageTemplateEditor`、`StageTemplateManagement`、`Strategy`、`SubstitutionDetail`、`SupplierManagement`、`SupplierManagementData`、`TaskCenter`、`TechnicalAssessment`、`TechnicalReviewDetail`、`TechnicalReviewList`、`TemplateConfigEditor`、`Timesheet`、`TimesheetBatchOperations`、`UnifiedDashboard`、`UserManagement`、`WorkLog`、`WorkOrderManagement`、`WorkerManagement`、`WorkshopManagement`、`__tests__`、`alert-rule-config`、`executive-dashboard`、`gm-workstation`、`inventory`、`invoice`、`mobile`、`purchase`、`quality`、`shortage`、`warehouse` |
| `frontend/src/pages/AIStaffMatching` | `hooks` |
| `frontend/src/pages/AIStaffMatching/hooks` | `__tests__` |
| `frontend/src/pages/Acceptance` | `__tests__`、`hooks` |
| `frontend/src/pages/Acceptance/hooks` | `__tests__` |
| `frontend/src/pages/AcceptanceExecution` | `hooks` |
| `frontend/src/pages/AcceptanceExecution/hooks` | `__tests__` |
| `frontend/src/pages/AcceptanceManagement` | `__tests__` |
| `frontend/src/pages/AcceptanceTemplateManagement` | `hooks` |
| `frontend/src/pages/AcceptanceTemplateManagement/hooks` | `__tests__` |
| `frontend/src/pages/AdministrativeApprovals` | `hooks` |
| `frontend/src/pages/AdministrativeApprovals/hooks` | `__tests__` |
| `frontend/src/pages/AfterSales` | `__tests__` |
| `frontend/src/pages/AlertCenter` | `hooks` |
| `frontend/src/pages/AlertCenter/hooks` | `__tests__` |
| `frontend/src/pages/AlertSubscriptionSettings` | `hooks` |
| `frontend/src/pages/AlertSubscriptionSettings/hooks` | `__tests__` |
| `frontend/src/pages/ApprovalCenter` | `hooks` |
| `frontend/src/pages/ApprovalCenter/hooks` | `__tests__` |
| `frontend/src/pages/ApprovalDesigner` | `components`、`hooks` |
| `frontend/src/pages/ArrivalDetail` | `hooks` |
| `frontend/src/pages/ArrivalDetail/hooks` | `__tests__` |
| `frontend/src/pages/AssemblyKitBoard` | `hooks` |
| `frontend/src/pages/AssemblyKitBoard/hooks` | `__tests__` |
| `frontend/src/pages/BOMManagement` | `hooks` |
| `frontend/src/pages/BOMManagement/hooks` | `__tests__` |
| `frontend/src/pages/BiddingCenter` | `hooks` |
| `frontend/src/pages/BiddingCenter/hooks` | `__tests__` |
| `frontend/src/pages/BiddingDetail` | `hooks` |
| `frontend/src/pages/BiddingDetail/hooks` | `__tests__` |
| `frontend/src/pages/BomAssemblyAttrs` | `hooks` |
| `frontend/src/pages/BomAssemblyAttrs/hooks` | `__tests__` |
| `frontend/src/pages/ContractApproval` | `hooks` |
| `frontend/src/pages/ContractApproval/hooks` | `__tests__` |
| `frontend/src/pages/CostAccounting` | `hooks` |
| `frontend/src/pages/CostAccounting/hooks` | `__tests__` |
| `frontend/src/pages/CostTemplateManagement` | `hooks` |
| `frontend/src/pages/CostTemplateManagement/hooks` | `__tests__` |
| `frontend/src/pages/CpqConfigurator` | `hooks` |
| `frontend/src/pages/CpqConfigurator/hooks` | `__tests__` |
| `frontend/src/pages/CustomerCommunication` | `hooks` |
| `frontend/src/pages/CustomerCommunication/hooks` | `__tests__` |
| `frontend/src/pages/CustomerList` | `hooks` |
| `frontend/src/pages/CustomerList/hooks` | `__tests__` |
| `frontend/src/pages/CustomerManagement` | `components`、`hooks` |
| `frontend/src/pages/CustomerManagement/hooks` | `__tests__` |
| `frontend/src/pages/CustomerServiceDashboard` | `__tests__`、`hooks` |
| `frontend/src/pages/CustomerServiceDashboard/hooks` | `__tests__` |
| `frontend/src/pages/DataImportExport` | `components`、`hooks` |
| `frontend/src/pages/DataImportExport/hooks` | `__tests__` |
| `frontend/src/pages/DeliveryManagement` | `__tests__` |
| `frontend/src/pages/DepartmentManagement` | `hooks` |
| `frontend/src/pages/DepartmentManagement/hooks` | `__tests__` |
| `frontend/src/pages/DependencyCheck` | `hooks` |
| `frontend/src/pages/DependencyCheck/hooks` | `__tests__` |
| `frontend/src/pages/ECNOverdueAlerts` | `hooks` |
| `frontend/src/pages/ECNOverdueAlerts/hooks` | `__tests__` |
| `frontend/src/pages/EmployeeProfileList` | `components`、`hooks` |
| `frontend/src/pages/EmployeeProfileList/hooks` | `__tests__` |
| `frontend/src/pages/EngineerKnowledge` | `hooks` |
| `frontend/src/pages/EngineerKnowledge/hooks` | `__tests__` |
| `frontend/src/pages/EngineerWorkstation` | `hooks` |
| `frontend/src/pages/EngineerWorkstation/hooks` | `__tests__` |
| `frontend/src/pages/ExceptionManagement` | `hooks` |
| `frontend/src/pages/ExceptionManagement/hooks` | `__tests__` |
| `frontend/src/pages/FinancialReports` | `__tests__`、`hooks` |
| `frontend/src/pages/FinancialReports/hooks` | `__tests__` |
| `frontend/src/pages/GoodsReceiptNew` | `hooks` |
| `frontend/src/pages/GoodsReceiptNew/hooks` | `__tests__` |
| `frontend/src/pages/HRManagement` | `hooks` |
| `frontend/src/pages/HRManagement/hooks` | `__tests__` |
| `frontend/src/pages/InitiationManagement` | `components`、`hooks` |
| `frontend/src/pages/InitiationManagement/components` | `__tests__` |
| `frontend/src/pages/InitiationManagement/hooks` | `__tests__` |
| `frontend/src/pages/InventoryAnalysis` | `hooks` |
| `frontend/src/pages/InventoryAnalysis/hooks` | `__tests__` |
| `frontend/src/pages/IssueStatisticsSnapshot` | `hooks` |
| `frontend/src/pages/IssueStatisticsSnapshot/hooks` | `__tests__` |
| `frontend/src/pages/KnowledgeBase` | `hooks` |
| `frontend/src/pages/KnowledgeBase/hooks` | `__tests__` |
| `frontend/src/pages/LeadAssessment` | `hooks` |
| `frontend/src/pages/LeadAssessment/hooks` | `__tests__` |
| `frontend/src/pages/LeaveManagement` | `components`、`hooks` |
| `frontend/src/pages/LeaveManagement/hooks` | `__tests__` |
| `frontend/src/pages/LessonsLearnedLibrary` | `components`、`hooks` |
| `frontend/src/pages/LessonsLearnedLibrary/hooks` | `__tests__` |
| `frontend/src/pages/MachineManagement` | `components`、`hooks` |
| `frontend/src/pages/MachineManagement/hooks` | `__tests__` |
| `frontend/src/pages/MaterialReadiness` | `hooks` |
| `frontend/src/pages/MaterialReadiness/hooks` | `__tests__` |
| `frontend/src/pages/MaterialTracking` | `__tests__`、`hooks` |
| `frontend/src/pages/MaterialTracking/hooks` | `__tests__` |
| `frontend/src/pages/OpportunityBoard` | `__tests__`、`hooks` |
| `frontend/src/pages/OpportunityBoard/hooks` | `__tests__` |
| `frontend/src/pages/OpportunityManagement` | `hooks` |
| `frontend/src/pages/OpportunityManagement/hooks` | `__tests__` |
| `frontend/src/pages/OrganizationManagement` | `hooks` |
| `frontend/src/pages/OrganizationManagement/hooks` | `__tests__` |
| `frontend/src/pages/PaymentApproval` | `hooks` |
| `frontend/src/pages/PaymentApproval/hooks` | `__tests__` |
| `frontend/src/pages/PaymentManagement` | `components`、`hooks` |
| `frontend/src/pages/PaymentManagement/hooks` | `__tests__` |
| `frontend/src/pages/PermissionManagement` | `hooks` |
| `frontend/src/pages/PermissionManagement/hooks` | `__tests__` |
| `frontend/src/pages/PositionManagement` | `hooks` |
| `frontend/src/pages/PositionManagement/hooks` | `__tests__` |
| `frontend/src/pages/PresaleTicketBoard` | `__tests__` |
| `frontend/src/pages/PresalesManagerWorkstation` | `components`、`hooks` |
| `frontend/src/pages/PresalesManagerWorkstation/hooks` | `__tests__` |
| `frontend/src/pages/PresalesTasks` | `hooks` |
| `frontend/src/pages/PresalesTasks/hooks` | `__tests__` |
| `frontend/src/pages/ProcurementEngineerWorkstation` | `hooks` |
| `frontend/src/pages/ProcurementEngineerWorkstation/hooks` | `__tests__` |
| `frontend/src/pages/ProductionExceptionList` | `hooks` |
| `frontend/src/pages/ProductionExceptionList/hooks` | `__tests__` |
| `frontend/src/pages/ProductionPlanList` | `hooks` |
| `frontend/src/pages/ProductionPlanList/hooks` | `__tests__` |
| `frontend/src/pages/ProjectClosureManagement` | `components`、`hooks` |
| `frontend/src/pages/ProjectClosureManagement/hooks` | `__tests__` |
| `frontend/src/pages/ProjectDetail` | `__tests__` |
| `frontend/src/pages/ProjectPhaseManagement` | `hooks` |
| `frontend/src/pages/ProjectPhaseManagement/hooks` | `__tests__` |
| `frontend/src/pages/ProjectReviewDetail` | `hooks` |
| `frontend/src/pages/ProjectReviewDetail/hooks` | `__tests__` |
| `frontend/src/pages/ProjectSettlement` | `hooks` |
| `frontend/src/pages/ProjectSettlement/hooks` | `__tests__` |
| `frontend/src/pages/ProjectStaffingNeed` | `hooks` |
| `frontend/src/pages/ProjectStaffingNeed/hooks` | `__tests__` |
| `frontend/src/pages/ProjectStageView` | `components`、`hooks` |
| `frontend/src/pages/ProjectTaskList` | `hooks` |
| `frontend/src/pages/ProjectTaskList/hooks` | `__tests__` |
| `frontend/src/pages/PurchaseMaterialCostManagement` | `hooks` |
| `frontend/src/pages/PurchaseMaterialCostManagement/hooks` | `__tests__` |
| `frontend/src/pages/PurchaseOrderDetail` | `hooks` |
| `frontend/src/pages/PurchaseOrderDetail/hooks` | `__tests__` |
| `frontend/src/pages/PurchaseOrderFromBOM` | `components`、`hooks` |
| `frontend/src/pages/PurchaseOrderFromBOM/hooks` | `__tests__` |
| `frontend/src/pages/PurchaseOrders` | `components`、`hooks` |
| `frontend/src/pages/PurchaseOrders/hooks` | `__tests__` |
| `frontend/src/pages/PurchaseRequestDetail` | `hooks` |
| `frontend/src/pages/PurchaseRequestDetail/hooks` | `__tests__` |
| `frontend/src/pages/PurchaseRequestNew` | `hooks` |
| `frontend/src/pages/PurchaseRequestNew/hooks` | `__tests__` |
| `frontend/src/pages/QualificationManagement` | `__tests__`、`hooks` |
| `frontend/src/pages/QualificationManagement/hooks` | `__tests__` |
| `frontend/src/pages/QuoteCostAnalysis` | `hooks` |
| `frontend/src/pages/QuoteCostAnalysis/hooks` | `__tests__` |
| `frontend/src/pages/QuoteCreateEdit` | `hooks` |
| `frontend/src/pages/QuoteCreateEdit/hooks` | `__tests__` |
| `frontend/src/pages/QuoteManagement` | `__tests__` |
| `frontend/src/pages/RdProjectDetail` | `hooks` |
| `frontend/src/pages/RdProjectDetail/hooks` | `__tests__` |
| `frontend/src/pages/RdProjectList` | `hooks` |
| `frontend/src/pages/RdProjectList/hooks` | `__tests__` |
| `frontend/src/pages/ReceivableManagement` | `hooks` |
| `frontend/src/pages/ReceivableManagement/hooks` | `__tests__` |
| `frontend/src/pages/RoleManagement` | `components`、`hooks` |
| `frontend/src/pages/RoleManagement/hooks` | `__tests__` |
| `frontend/src/pages/SalesProjectTrack` | `hooks` |
| `frontend/src/pages/SalesProjectTrack/hooks` | `__tests__` |
| `frontend/src/pages/SalesTarget` | `hooks` |
| `frontend/src/pages/SalesTarget/hooks` | `__tests__` |
| `frontend/src/pages/SalesTemplateCenter` | `hooks` |
| `frontend/src/pages/SalesTemplateCenter/hooks` | `__tests__` |
| `frontend/src/pages/SchedulerConfigManagement` | `hooks` |
| `frontend/src/pages/SchedulerConfigManagement/hooks` | `__tests__` |
| `frontend/src/pages/SchedulerMonitoringDashboard` | `hooks` |
| `frontend/src/pages/SchedulerMonitoringDashboard/hooks` | `__tests__` |
| `frontend/src/pages/ServiceAnalytics` | `hooks` |
| `frontend/src/pages/ServiceAnalytics/hooks` | `__tests__` |
| `frontend/src/pages/ServiceKnowledgeBase` | `hooks` |
| `frontend/src/pages/ServiceKnowledgeBase/hooks` | `__tests__` |
| `frontend/src/pages/ServiceRecord` | `hooks` |
| `frontend/src/pages/ServiceRecord/hooks` | `__tests__` |
| `frontend/src/pages/Settings` | `hooks` |
| `frontend/src/pages/Settings/hooks` | `__tests__` |
| `frontend/src/pages/ShortageAlert` | `hooks` |
| `frontend/src/pages/ShortageAlert/hooks` | `__tests__` |
| `frontend/src/pages/ShortageManagement` | `hooks` |
| `frontend/src/pages/ShortageManagement/hooks` | `__tests__` |
| `frontend/src/pages/ShortageReportDetail` | `hooks` |
| `frontend/src/pages/ShortageReportDetail/hooks` | `__tests__` |
| `frontend/src/pages/SolutionDetail` | `__tests__`、`components`、`hooks` |
| `frontend/src/pages/SolutionDetail/components` | `__tests__` |
| `frontend/src/pages/SolutionDetail/hooks` | `__tests__` |
| `frontend/src/pages/SolutionList` | `hooks` |
| `frontend/src/pages/SolutionList/hooks` | `__tests__` |
| `frontend/src/pages/Strategy` | `components`、`hooks` |
| `frontend/src/pages/SubstitutionDetail` | `hooks` |
| `frontend/src/pages/SubstitutionDetail/hooks` | `__tests__` |
| `frontend/src/pages/SupplierManagement` | `hooks` |
| `frontend/src/pages/SupplierManagement/hooks` | `__tests__` |
| `frontend/src/pages/SupplierManagementData` | `hooks` |
| `frontend/src/pages/SupplierManagementData/hooks` | `__tests__` |
| `frontend/src/pages/TaskCenter` | `components`、`hooks` |
| `frontend/src/pages/TechnicalAssessment` | `components`、`hooks`、`utils` |
| `frontend/src/pages/TechnicalAssessment/hooks` | `__tests__` |
| `frontend/src/pages/TechnicalReviewDetail` | `__tests__`、`hooks` |
| `frontend/src/pages/TechnicalReviewDetail/hooks` | `__tests__` |
| `frontend/src/pages/TechnicalReviewList` | `__tests__`、`components`、`hooks` |
| `frontend/src/pages/TechnicalReviewList/components` | `__tests__` |
| `frontend/src/pages/TechnicalReviewList/hooks` | `__tests__` |
| `frontend/src/pages/Timesheet` | `components`、`hooks`、`utils` |
| `frontend/src/pages/Timesheet/hooks` | `__tests__` |
| `frontend/src/pages/TimesheetBatchOperations` | `hooks` |
| `frontend/src/pages/TimesheetBatchOperations/hooks` | `__tests__` |
| `frontend/src/pages/UnifiedDashboard` | `config`、`hooks`、`widgets` |
| `frontend/src/pages/UnifiedDashboard/widgets` | `admin`、`dept-head`、`engineer`、`executive`、`member`、`pm`、`production`、`sales` |
| `frontend/src/pages/UserManagement` | `hooks` |
| `frontend/src/pages/UserManagement/hooks` | `__tests__` |
| `frontend/src/pages/WorkOrderManagement` | `hooks` |
| `frontend/src/pages/WorkOrderManagement/hooks` | `__tests__` |
| `frontend/src/pages/WorkerManagement` | `hooks` |
| `frontend/src/pages/WorkerManagement/hooks` | `__tests__` |
| `frontend/src/pages/WorkshopManagement` | `hooks` |
| `frontend/src/pages/WorkshopManagement/hooks` | `__tests__` |
| `frontend/src/pages/executive-dashboard` | `tabs` |
| `frontend/src/pages/gm-workstation` | `__tests__` |
| `frontend/src/pages/inventory` | `analysis`、`operations`、`overview`、`stockCount`、`stocks` |
| `frontend/src/pages/inventory/analysis` | `components` |
| `frontend/src/pages/inventory/operations` | `components` |
| `frontend/src/pages/inventory/overview` | `components` |
| `frontend/src/pages/inventory/stockCount` | `components` |
| `frontend/src/pages/inventory/stocks` | `components` |
| `frontend/src/pages/mobile` | `__tests__` |
| `frontend/src/pages/purchase` | `orders`、`quotations`、`suggestions`、`suppliers` |
| `frontend/src/pages/purchase/orders` | `components` |
| `frontend/src/pages/purchase/quotations` | `components` |
| `frontend/src/pages/purchase/suggestions` | `components` |
| `frontend/src/pages/purchase/suppliers` | `components` |
| `frontend/src/pages/quality` | `__tests__` |
| `frontend/src/pages/shortage` | `alerts`、`analysis`、`dashboard`、`forecast` |
| `frontend/src/pages/shortage/alerts` | `components` |
| `frontend/src/pages/shortage/analysis` | `components` |
| `frontend/src/pages/shortage/dashboard` | `components` |
| `frontend/src/pages/shortage/forecast` | `components` |
| `frontend/src/routes` | `modules` |
| `frontend/src/routes/modules` | `__tests__` |
| `frontend/src/services` | `__tests__`、`api`、`purchase` |
| `frontend/src/services/api` | `__tests__` |
| `frontend/src/test` | `__mocks__` |
| `frontend/src/types` | `purchase` |
| `migrations` | `skip`、`versions` |
| `monitoring` | `alerts`、`grafana` |
| `monitoring/grafana` | `datasources` |
| `scripts` | `analysis`、`database`、`deployment`、`purchase_integration`、`splitting`、`waf` |
| `templates` | `management_rhythm`、`progress_tracking`、`quotation_pdf`、`reports` |
| `tests` | `ai_planning`、`api`、`audit_p0`、`common`、`core`、`e2e`、`fixtures`、`helpers`、`integration`、`middleware`、`performance`、`scenarios`、`schemas`、`scripts`、`security`、`services`、`unit`、`utils` |
| `tests/api` | `v1` |
| `tests/api/v1` | `endpoints` |
| `tests/integration` | `purchase_material_inventory`、`sales` |
| `tests/services` | `project_crud`、`project_review_ai` |
| `tests/unit` | `api`、`core`、`models`、`schemas`、`services`、`test_performance_collector`、`test_unified_import`、`utils` |
| `tests/unit/api` | `sales` |
| `tests/unit/core` | `state_machine` |
| `tests/unit/models` | `auth`、`finance`、`procurement`、`project`、`sales` |
| `tests/unit/schemas` | `auth`、`finance`、`procurement`、`project`、`sales` |
| `tests/unit/services` | `report_framework`、`resource_waste_analysis`、`sales`、`sla_service`、`stage_instance`、`stage_template`、`strategy` |
| `tests/unit/services/report_framework` | `data_sources`、`expressions`、`generators` |
| `tests/unit/services/strategy` | `annual_work_service`、`decomposition`、`kpi_collector` |

</details>

## 附录 B · 数据结构对照

本地库中，493 张共有表的列名集合与本次 ORM 登记一致，49 张有差异。物理独有/ORM 独有均以本次装配为界，按需导入或历史表需要另行追溯。以下只列结构与模型来源。

<details>
<summary>展开 21 张物理独有表、2 张 ORM 独有表及 49 张列差异表</summary>

**物理独有表**　`accountability_records`、`ai_settings`、`ai_standard_modules`、`bom_versions`、`cost_breakdowns`、`holidays`、`jwt_token_blacklist`、`knowledge_alerts`、`knowledge_entries`、`lessons_learned`、`outsourcing_vendors`、`payments`、`permission_cache_revisions`、`pipeline_break_records`、`pipeline_health_snapshots`、`position_role_mapping`、`project_cost_summaries`、`suppliers`、`timesheet_anomaly_record`、`timesheet_reminder_config`、`timesheet_reminder_record`。

**ORM 独有表**　`change_impact_analysis`、`change_response_suggestions`。

| 表名 | 仅物理库有的列 | 仅本次 ORM 有的列 |
|---|---|---|
| `ai_project_plan_templates` | `metadata` | `extra_metadata` |
| `ai_resource_allocations` | `metadata` | `extra_metadata` |
| `ai_wbs_suggestions` | `metadata` | `extra_metadata` |
| `baseline_tasks` | `created_at`、`updated_at` | — |
| `collaboration_rating` | — | `auto_completed_at`、`auto_completion_reason`、`is_auto_completed`、`rating_weight` |
| `contracts` | `approval_instance_id`、`approval_status`、`break_risk_level`、`health_score`、`health_status` | — |
| `customers` | `is_active` | — |
| `hr_ai_matching_log` | `updated_at` | — |
| `knowledge_reuse_log` | `updated_at` | — |
| `leads` | `break_risk_level`、`health_score`、`health_status`、`importance_level`、`is_key_lead`、`last_follow_up_at`、`priority_level`、`urgency_level` | — |
| `login_attempts` | `updated_at` | — |
| `mes_kit_rate_snapshot` | `created_at`、`updated_at` | — |
| `opportunities` | `break_risk_level`、`health_score`、`health_status`、`is_key_opportunity`、`last_progress_at`、`priority_level` | — |
| `outsourcing_orders` | — | `work_order_id` |
| `performance_result` | `dimension_details` | — |
| `pmo_project_closure` | `review_notes`、`reviewed_at`、`status` | — |
| `position_roles` | `created_at`、`updated_at` | — |
| `presale_ai_audit_log` | `updated_at` | — |
| `presale_ai_cost_estimation` | `submitted_at` | — |
| `presale_ai_emotion_analysis` | `updated_at` | — |
| `presale_ai_generation_log` | `updated_at` | — |
| `presale_ai_qa` | `updated_at` | — |
| `presale_ai_workflow_log` | `updated_at` | — |
| `presale_cost_optimization_record` | `updated_at` | — |
| `presale_follow_up_reminder` | `updated_at` | — |
| `presale_knowledge_case` | `actual_margin`、`actual_total_cost`、`automation_level`、`cost_deviation`、`cycle_time`、`deal_discount`、`final_price`、`initial_quote`、`is_won`、`plc_requirement`、`process_flow`、`quote_cost`、`reusable_modules`、`risk_tags`、`robot_count`、`station_count`、`vision_count`、`workpiece_type` | — |
| `presale_proposal_versions` | `updated_at` | — |
| `presale_ticket_progress` | `updated_at` | — |
| `progress_logs` | `created_at` | — |
| `project_contribution` | `contribution_score` | — |
| `project_status_logs` | `created_at`、`updated_at` | — |
| `projects` | `deleted_at` | — |
| `quotation_versions` | `updated_at` | — |
| `quote_items` | `created_at`、`updated_at` | — |
| `quotes` | `break_risk_level`、`health_score`、`health_status` | — |
| `review_checklist_records` | `updated_at` | — |
| `review_participants` | `updated_at` | — |
| `role_api_permissions` | `updated_at` | — |
| `role_menus` | `updated_at` | — |
| `roles` | `parent_role_id` | — |
| `sales_data_audit_requests` | `created_at`、`updated_at` | — |
| `sales_operation_logs` | `created_at`、`updated_at` | — |
| `solution_credit_transactions` | `updated_at` | — |
| `task_comment` | `updated_at` | — |
| `task_dependencies` | `created_at`、`project_id`、`updated_at` | — |
| `task_operation_log` | `created_at`、`updated_at` | — |
| `user_2fa_backup_codes` | `updated_at` | — |
| `user_roles` | `created_at`、`updated_at` | — |
| `wbs_template_tasks` | `created_at`、`updated_at` | — |

</details>

<details>
<summary>展开 563 张物理表的列数、外键数及模型来源</summary>

源码链接按字面量表声明定位，存在多处声明时可分别打开；装配列数采用同一次运行的元数据。外键按表内约束 ID 去重。

| 物理表 | 物理列数 | 外键数 | 装配列数 | 源码中的声明 |
|---|---:|---:|---:|---|
| `acceptance_issues` | 24 | 7 | 24 | [AcceptanceIssue](../../app/models/acceptance.py#L231) |
| `acceptance_order_items` | 28 | 5 | 28 | [AcceptanceOrderItem](../../app/models/acceptance.py#L178) |
| `acceptance_orders` | 32 | 6 | 32 | [AcceptanceOrder](../../app/models/acceptance.py#L105) |
| `acceptance_reports` | 14 | 3 | 14 | [AcceptanceReport](../../app/models/acceptance.py#L335) |
| `acceptance_signatures` | 14 | 3 | 14 | [AcceptanceSignature](../../app/models/acceptance.py#L309) |
| `acceptance_templates` | 13 | 2 | 13 | [AcceptanceTemplate](../../app/models/acceptance.py#L24) |
| `acceptance_tracking` | 34 | 9 | 34 | [AcceptanceTracking](../../app/models/business_support/acceptance.py#L22) |
| `acceptance_tracking_records` | 12 | 3 | 12 | [AcceptanceTrackingRecord](../../app/models/business_support/acceptance.py#L108) |
| `accountability_records` | 12 | 2 | — | 未识别字面量声明 |
| `admin_assets` | 15 | 2 | 15 | [AdminAsset](../../app/models/admin_office.py#L80) |
| `admin_expenses` | 11 | 2 | 11 | [AdminExpense](../../app/models/admin_office.py#L100) |
| `admin_supplies` | 14 | 2 | 14 | [AdminSupply](../../app/models/admin_office.py#L11) |
| `admin_supply_requests` | 12 | 4 | 12 | [AdminSupplyRequest](../../app/models/admin_office.py#L30) |
| `admin_vehicle_requests` | 13 | 4 | 13 | [AdminVehicleRequest](../../app/models/admin_office.py#L62) |
| `admin_vehicles` | 10 | 1 | 10 | [AdminVehicle](../../app/models/admin_office.py#L47) |
| `advantage_product_categories` | 12 | 1 | 12 | [AdvantageProductCategory](../../app/modules/presale/models/advantage_product.py#L105) |
| `advantage_products` | 24 | 2 | 24 | [AdvantageProduct](../../app/modules/presale/models/advantage_product.py#L139) |
| `after_sales_feedback` | 13 | 4 | 13 | [AfterSalesFeedback](../../app/models/after_sales.py#L25) |
| `after_sales_field_services` | 29 | 6 | 29 | [AfterSalesFieldService](../../app/models/after_sales.py#L159) |
| `after_sales_knowledge` | 14 | 2 | 14 | [AfterSalesKnowledge](../../app/models/after_sales.py#L271) |
| `after_sales_maintenance` | 13 | 4 | 13 | [AfterSalesMaintenance](../../app/models/after_sales.py#L58) |
| `after_sales_satisfaction` | 14 | 5 | 14 | [AfterSalesSatisfaction](../../app/models/after_sales.py#L243) |
| `after_sales_sla` | 12 | 3 | 12 | [AfterSalesSLA](../../app/models/after_sales.py#L218) |
| `after_sales_spare_parts` | 14 | 2 | 14 | [AfterSalesSparePart](../../app/models/after_sales.py#L126) |
| `after_sales_warranty` | 14 | 3 | 14 | [AfterSalesWarranty](../../app/models/after_sales.py#L91) |
| `ai_clarifications` | 9 | 1 | 9 | [AIClarification](../../app/models/sales/technical_assessment.py#L299) |
| `ai_generation_jobs` | 13 | 1 | 13 | [AIGenerationJob](../../app/models/ai_job.py#L12) |
| `ai_output_feedbacks` | 11 | 1 | 11 | [AIOutputFeedback](../../app/models/ai_feedback.py#L14) |
| `ai_project_plan_templates` | 35 | 3 | 35 | [AIProjectPlanTemplate](../../app/models/ai_planning/plan_template.py#L23) |
| `ai_resource_allocations` | 67 | 7 | 67 | [AIResourceAllocation](../../app/models/ai_planning/resource_allocation.py#L24) |
| `ai_settings` | 5 | 0 | — | 未识别字面量声明 |
| `ai_standard_modules` | 10 | 0 | — | 未识别字面量声明 |
| `ai_wbs_suggestions` | 51 | 6 | 51 | [AIWbsSuggestion](../../app/models/ai_planning/wbs_suggestion.py#L23) |
| `alert_notifications` | 16 | 3 | 16 | [AlertNotification](../../app/models/alert.py#L177) |
| `alert_records` | 31 | 7 | 31 | [AlertRecord](../../app/models/alert.py#L107) |
| `alert_rule_templates` | 11 | 1 | 11 | [AlertRuleTemplate](../../app/models/alert.py#L24) |
| `alert_rules` | 28 | 2 | 28 | [AlertRule](../../app/models/alert.py#L43) |
| `alert_statistics` | 20 | 1 | 20 | [AlertStatistics](../../app/models/alert.py#L365) |
| `alert_subscriptions` | 12 | 3 | 12 | [AlertSubscription](../../app/models/alert.py#L451) |
| `annual_key_work_project_links` | 10 | 3 | 10 | [AnnualKeyWorkProjectLink](../../app/models/strategy/annual_work.py#L100) |
| `annual_key_works` | 28 | 4 | 28 | [AnnualKeyWork](../../app/models/strategy/annual_work.py#L22) |
| `api_keys` | 17 | 2 | 17 | [APIKey](../../app/models/api_key.py#L14) |
| `api_permissions` | 14 | 1 | 14 | [ApiPermission](../../app/models/user.py#L195) |
| `approval_action_logs` | 20 | 5 | 20 | [ApprovalActionLog](../../app/models/approval/log.py#L26) |
| `approval_carbon_copies` | 12 | 4 | 12 | [ApprovalCarbonCopy](../../app/models/approval/task.py#L156) |
| `approval_comments` | 15 | 6 | 15 | [ApprovalComment](../../app/models/approval/log.py#L115) |
| `approval_countersign_results` | 13 | 3 | 13 | [ApprovalCountersignResult](../../app/models/approval/task.py#L204) |
| `approval_delegate_logs` | 13 | 6 | 13 | [ApprovalDelegateLog](../../app/models/approval/delegate.py#L86) |
| `approval_delegates` | 16 | 4 | 16 | [ApprovalDelegate](../../app/models/approval/delegate.py#L24) |
| `approval_flow_definitions` | 11 | 3 | 11 | [ApprovalFlowDefinition](../../app/models/approval/flow.py#L23) |
| `approval_instances` | 23 | 7 | 23 | [ApprovalInstance](../../app/models/approval/instance.py#L25) |
| `approval_node_definitions` | 24 | 2 | 24 | [ApprovalNodeDefinition](../../app/models/approval/flow.py#L67) |
| `approval_routing_rules` | 12 | 4 | 12 | [ApprovalRoutingRule](../../app/models/approval/flow.py#L236) |
| `approval_tasks` | 25 | 7 | 25 | [ApprovalTask](../../app/models/approval/task.py#L25) |
| `approval_template_versions` | 11 | 3 | 11 | [ApprovalTemplateVersion](../../app/models/approval/template.py#L106) |
| `approval_templates` | 19 | 4 | 19 | [ApprovalTemplate](../../app/models/approval/template.py#L25) |
| `arrival_follow_ups` | 11 | 3 | 11 | [ArrivalFollowUp](../../app/models/shortage/arrivals.py#L86) |
| `assessment_items` | 16 | 2 | 16 | [AssessmentItem](../../app/models/sales/assessment_template.py#L150) |
| `assessment_risks` | 20 | 3 | 20 | [AssessmentRisk](../../app/models/sales/assessment_template.py#L208) |
| `assessment_templates` | 17 | 3 | 17 | [AssessmentTemplate](../../app/models/sales/assessment_template.py#L78) |
| `assessment_versions` | 13 | 3 | 13 | [AssessmentVersion](../../app/models/sales/assessment_template.py#L292) |
| `audit_pack_requests` | 21 | 1 | 21 | [AuditPackRequest](../../app/modules/presale/models/audit_pack.py#L15) |
| `baseline_tasks` | 9 | 3 | 7 | [BaselineTask](../../app/models/progress.py#L312) |
| `benchmark_configurations` | 21 | 2 | 21 | [BenchmarkConfiguration](../../app/models/project/cost_benchmark.py#L115) |
| `bidding_documents` | 14 | 3 | 14 | [BiddingDocument](../../app/models/business_support/bidding.py#L106) |
| `bidding_projects` | 35 | 4 | 35 | [BiddingProject](../../app/models/business_support/bidding.py#L23) |
| `bom_headers` | 17 | 5 | 17 | [BomHeader](../../app/models/material.py#L140) |
| `bom_item_assembly_attrs` | 21 | 5 | 21 | [BomItemAssemblyAttrs](../../app/models/assembly_kit.py#L124) |
| `bom_items` | 28 | 5 | 28 | [BomItem](../../app/models/material.py#L186) |
| `bom_versions` | 16 | 5 | — | 未识别字面量声明 |
| `bonus_allocation_sheets` | 25 | 5 | 25 | [BonusAllocationSheet](../../app/models/bonus.py#L232) |
| `bonus_calculations` | 20 | 9 | 20 | [BonusCalculation](../../app/models/bonus.py#L84) |
| `bonus_distributions` | 16 | 4 | 16 | [BonusDistribution](../../app/models/bonus.py#L149) |
| `bonus_rules` | 20 | 1 | 20 | [BonusRule](../../app/models/bonus.py#L29) |
| `catch_up_solutions` | 24 | 2 | 24 | [CatchUpSolution](../../app/models/project/schedule_prediction.py#L94) |
| `change_notifications` | 16 | 3 | 16 | [ChangeNotification](../../app/models/change_request.py#L214) |
| `change_requests` | 41 | 5 | 41 | [ChangeRequest](../../app/models/change_request.py#L35) |
| `code_module` | 17 | 2 | 17 | [CodeModule](../../app/models/engineer_performance/test.py#L107) |
| `code_review_record` | 16 | 4 | 16 | [CodeReviewRecord](../../app/models/engineer_performance/test.py#L68) |
| `collaboration_rating` | 16 | 5 | 20 | [CollaborationRating](../../app/models/engineer_performance/common.py#L105) |
| `company_certifications` | 14 | 1 | 14 | [CompanyCertification](../../app/models/company_certification.py#L10) |
| `company_profile` | 9 | 1 | 9 | [CompanyProfile](../../app/modules/presale/models/company_profile.py#L15) |
| `competitors` | 18 | 1 | 18 | [Competitor](../../app/modules/presale/models/competitor.py#L15) |
| `component_selection` | 14 | 3 | 14 | [ComponentSelection](../../app/models/engineer_performance/electrical.py#L139) |
| `contacts` | 22 | 2 | 22 | [Contact](../../app/models/sales/contacts.py#L21) |
| `contract_amendments` | 22 | 4 | 22 | [ContractAmendment](../../app/models/sales/contracts.py#L251) |
| `contract_attachments` | 10 | 3 | 10 | [ContractAttachment](../../app/models/sales/contracts.py#L314) |
| `contract_deliverables` | 9 | 2 | 9 | [ContractDeliverable](../../app/models/sales/contracts.py#L233) |
| `contract_reminders` | 17 | 4 | 17 | [ContractReminder](../../app/models/organization.py#L316) |
| `contract_reviews` | 11 | 3 | 11 | [ContractReview](../../app/models/business_support/contract.py#L22) |
| `contract_seal_records` | 15 | 3 | 15 | [ContractSealRecord](../../app/models/business_support/contract.py#L52) |
| `contract_template_versions` | 15 | 4 | 15 | [ContractTemplateVersion](../../app/models/sales/contracts.py#L65) |
| `contract_templates` | 13 | 3 | 13 | [ContractTemplate](../../app/models/sales/contracts.py#L24) |
| `contract_terms` | 7 | 2 | 7 | [ContractTerm](../../app/models/sales/contracts.py#L292) |
| `contracts` | 34 | 7 | 29 | [Contract](../../app/models/sales/contracts.py#L104) |
| `cost_alert_rules` | 15 | 3 | 15 | [CostAlertRule](../../app/models/project/cost_forecast.py#L187) |
| `cost_alerts` | 24 | 3 | 24 | [CostAlert](../../app/models/project/cost_forecast.py#L106) |
| `cost_breakdowns` | 28 | 7 | — | [CostBreakdown](../../app/models/bom/cost_breakdown.py#L38) |
| `cost_forecasts` | 24 | 3 | 24 | [CostForecast](../../app/models/project/cost_forecast.py#L24) |
| `cost_optimization_suggestions` | 47 | 6 | 47 | [CostOptimizationSuggestion](../../app/models/cost_prediction.py#L177) |
| `cost_prediction` | 44 | 5 | 44 | [CostPrediction](../../app/models/cost_prediction.py#L27) |
| `cpq_rule_sets` | 16 | 1 | 16 | [CpqRuleSet](../../app/models/sales/quotes.py#L422) |
| `csfs` | 15 | 4 | 15 | [CSF](../../app/models/strategy/core.py#L76) |
| `culture_wall_config` | 12 | 1 | 12 | [CultureWallConfig](../../app/models/culture_wall_config.py#L12) |
| `culture_wall_content` | 22 | 5 | 22 | [CultureWallContent](../../app/models/culture_wall.py#L24) |
| `culture_wall_read_record` | 8 | 3 | 8 | [CultureWallReadRecord](../../app/models/culture_wall.py#L132) |
| `customer_communications` | 31 | 2 | 31 | [CustomerCommunication](../../app/models/service/communication_satisfaction.py#L24) |
| `customer_relationship_scores` | 19 | 4 | 19 | [CustomerRelationshipScore](../../app/models/sales/relationship_scores.py#L21) |
| `customer_satisfactions` | 24 | 2 | 24 | [CustomerSatisfaction](../../app/models/service/communication_satisfaction.py#L90) |
| `customer_supplier_registrations` | 23 | 3 | 23 | [CustomerSupplierRegistration](../../app/models/business_support/registration.py#L12) |
| `customer_tags` | 6 | 2 | 6 | [CustomerTag](../../app/models/sales/customer_tags.py#L18) |
| `customers` | 36 | 3 | 35 | [Customer](../../app/models/project/customer.py#L13) |
| `dashboard_chart_configs` | 13 | 2 | 13 | [DashboardChartConfig](../../app/models/dashboard_chart_config.py#L9) |
| `data_export_task` | 20 | 2 | 20 | [DataExportTask](../../app/models/report_center.py#L328) |
| `data_import_task` | 21 | 2 | 21 | [DataImportTask](../../app/models/report_center.py#L275) |
| `defect_analysis` | 29 | 9 | 29 | [DefectAnalysis](../../app/models/production/quality_inspection.py#L91) |
| `delivery_order_items` | 15 | 4 | 15 | [DeliveryOrderItem](../../app/models/business_support/delivery.py#L111) |
| `delivery_orders` | 34 | 7 | 34 | [DeliveryOrder](../../app/models/business_support/delivery.py#L23) |
| `department_objectives` | 16 | 5 | 16 | [DepartmentObjective](../../app/models/strategy/decomposition.py#L21) |
| `departments` | 11 | 3 | 11 | [Department](../../app/models/organization.py#L40) |
| `design_reuse_record` | 12 | 4 | 12 | [DesignReuseRecord](../../app/models/engineer_performance/mechanical.py#L103) |
| `design_review` | 17 | 4 | 17 | [DesignReview](../../app/models/engineer_performance/mechanical.py#L22) |
| `document_archives` | 16 | 2 | 16 | [DocumentArchive](../../app/models/business_support/document.py#L12) |
| `earned_value_data` | 33 | 4 | 33 | [EarnedValueData](../../app/models/earned_value.py#L26) |
| `earned_value_snapshots` | 20 | 5 | 20 | [EarnedValueSnapshot](../../app/models/earned_value.py#L165) |
| `ecn` | 48 | 6 | 48 | [Ecn](../../app/modules/ecn/models/core.py#L22) |
| `ecn_affected_materials` | 27 | 6 | 27 | [EcnAffectedMaterial](../../app/modules/ecn/models/impact.py#L22) |
| `ecn_affected_orders` | 14 | 3 | 14 | [EcnAffectedOrder](../../app/modules/ecn/models/impact.py#L81) |
| `ecn_bom_changes` | 13 | 2 | 13 | [EcnBomChange](../../app/modules/ecn/models/impact.py#L161) |
| `ecn_bom_impacts` | 16 | 6 | 16 | [EcnBomImpact](../../app/modules/ecn/models/impact.py#L111) |
| `ecn_cost_records` | 30 | 8 | 30 | [EcnCostRecord](../../app/modules/ecn/models/cost_record.py#L22) |
| `ecn_evaluations` | 19 | 3 | 19 | [EcnEvaluation](../../app/modules/ecn/models/evaluation_approval.py#L21) |
| `ecn_execution_progress` | 22 | 3 | 22 | [EcnExecutionProgress](../../app/modules/ecn/models/material_impact.py#L99) |
| `ecn_logs` | 12 | 3 | 12 | [EcnLog](../../app/modules/ecn/models/log.py#L11) |
| `ecn_material_dispositions` | 27 | 7 | 27 | [EcnMaterialDisposition](../../app/modules/ecn/models/material_impact.py#L23) |
| `ecn_responsibilities` | 15 | 3 | 15 | [EcnResponsibility](../../app/modules/ecn/models/responsibility_template.py#L22) |
| `ecn_solution_templates` | 27 | 4 | 27 | [EcnSolutionTemplate](../../app/modules/ecn/models/responsibility_template.py#L62) |
| `ecn_stakeholders` | 15 | 3 | 15 | [EcnStakeholder](../../app/modules/ecn/models/material_impact.py#L159) |
| `ecn_tasks` | 21 | 3 | 21 | [EcnTask](../../app/modules/ecn/models/execution.py#L20) |
| `ecn_types` | 11 | 1 | 11 | [EcnType](../../app/modules/ecn/models/config.py#L10) |
| `electrical_drawing_version` | 16 | 4 | 16 | [ElectricalDrawingVersion](../../app/models/engineer_performance/electrical.py#L22) |
| `electrical_fault_record` | 18 | 4 | 18 | [ElectricalFaultRecord](../../app/models/engineer_performance/electrical.py#L175) |
| `employee_contracts` | 27 | 3 | 27 | [EmployeeContract](../../app/models/organization.py#L257) |
| `employee_hr_profiles` | 41 | 2 | 41 | [EmployeeHrProfile](../../app/models/organization.py#L106) |
| `employee_org_assignments` | 13 | 5 | 13 | [EmployeeOrgAssignment](../../app/models/organization.py#L556) |
| `employee_qualification` | 12 | 4 | 12 | [EmployeeQualification](../../app/models/qualification.py#L166) |
| `employees` | 16 | 1 | 16 | [Employee](../../app/models/organization.py#L69) |
| `engineer_capacity` | 38 | 2 | 38 | [EngineerCapacity](../../app/models/engineer_capacity.py#L23) |
| `engineer_dimension_config` | 20 | 2 | 20 | [EngineerDimensionConfig](../../app/models/engineer_performance/common.py#L58) |
| `engineer_profile` | 11 | 2 | 11 | [EngineerProfile](../../app/models/engineer_performance/common.py#L25) |
| `engineer_recommendations` | 20 | 3 | 20 | [EngineerRecommendation](../../app/models/project_requirements.py#L84) |
| `engineer_task_assignments` | 23 | 1 | 23 | [EngineerTaskAssignment](../../app/models/engineer_capacity.py#L118) |
| `equipment` | 16 | 2 | 16 | [Equipment](../../app/models/production/equipment.py#L21) |
| `equipment_maintenance` | 12 | 2 | 12 | [EquipmentMaintenance](../../app/models/production/equipment.py#L53) |
| `equipment_oee_record` | 34 | 7 | 34 | [EquipmentOEERecord](../../app/models/production/equipment_oee_record.py#L23) |
| `evaluation_weight_config` | 9 | 2 | 9 | [EvaluationWeightConfig](../../app/models/performance/monthly_system.py#L97) |
| `exception_actions` | 11 | 3 | 11 | [ExceptionAction](../../app/models/alert.py#L303) |
| `exception_escalations` | 13 | 4 | 13 | [ExceptionEscalation](../../app/models/alert.py#L336) |
| `exception_events` | 38 | 9 | 38 | [ExceptionEvent](../../app/models/alert.py#L215) |
| `exception_handling_flow` | 22 | 4 | 22 | [ExceptionHandlingFlow](../../app/models/production/exception_handling_flow.py#L42) |
| `exception_knowledge` | 22 | 4 | 22 | [ExceptionKnowledge](../../app/models/production/exception_knowledge.py#L21) |
| `exception_pdca` | 36 | 6 | 36 | [ExceptionPDCA](../../app/models/production/exception_pdca.py#L34) |
| `expedite_records` | 28 | 7 | 28 | [ExpediteRecord](../../app/models/kitting_optimization.py#L24) |
| `failure_cases` | 23 | 2 | 23 | [FailureCase](../../app/models/sales/technical_assessment.py#L125) |
| `field_checkins` | 9 | 2 | 9 | [FieldCheckin](../../app/models/field_commissioning.py#L39) |
| `field_issues` | 13 | 2 | 13 | [FieldIssue](../../app/models/field_commissioning.py#L57) |
| `field_tasks` | 15 | 1 | 15 | [FieldTask](../../app/models/field_commissioning.py#L10) |
| `financial_project_costs` | 32 | 6 | 32 | [FinancialProjectCost](../../app/models/project/financial.py#L201) |
| `funnel_snapshots` | 12 | 2 | 12 | [FunnelSnapshot](../../app/models/sales/sales_funnel.py#L446) |
| `funnel_transition_logs` | 16 | 3 | 16 | [FunnelTransitionLog](../../app/models/sales/sales_funnel.py#L386) |
| `goods_receipt_items` | 19 | 3 | 19 | [GoodsReceiptItem](../../app/models/purchase.py#L198) |
| `goods_receipts` | 20 | 6 | 20 | [GoodsReceipt](../../app/models/purchase.py#L146) |
| `holidays` | 10 | 1 | — | [Holiday](../../app/models/holiday.py#L12) |
| `hourly_rate_configs` | 14 | 5 | 14 | [HourlyRateConfig](../../app/models/hourly_rate.py#L23) |
| `hr_ai_matching_log` | 17 | 5 | 16 | [HrAIMatchingLog](../../app/models/staff_matching.py#L306) |
| `hr_employee_profile` | 17 | 2 | 17 | [HrEmployeeProfile](../../app/models/staff_matching.py#L154) |
| `hr_employee_tag_evaluation` | 11 | 4 | 11 | [HrEmployeeTagEvaluation](../../app/models/staff_matching.py#L118) |
| `hr_project_performance` | 17 | 4 | 17 | [HrProjectPerformance](../../app/models/staff_matching.py#L205) |
| `hr_tag_dict` | 13 | 2 | 13 | [HrTagDict](../../app/models/staff_matching.py#L80) |
| `hr_transactions` | 39 | 5 | 39 | [HrTransaction](../../app/models/organization.py#L175) |
| `import_template` | 13 | 1 | 13 | [ImportTemplate](../../app/models/report_center.py#L382) |
| `inbound_order_items` | 13 | 3 | 13 | [InboundOrderItem](../../app/models/warehouse.py#L80) |
| `inbound_orders` | 17 | 2 | 17 | [InboundOrder](../../app/models/warehouse.py#L60) |
| `industries` | 15 | 2 | 15 | [Industry](../../app/modules/presale/models/advantage_product.py#L30) |
| `industry_category_mappings` | 9 | 3 | 9 | [IndustryCategoryMapping](../../app/modules/presale/models/advantage_product.py#L72) |
| `installation_dispatch_orders` | 35 | 8 | 35 | [InstallationDispatchOrder](../../app/models/installation_dispatch.py#L61) |
| `inventory` | 18 | 3 | 18 | [Inventory](../../app/models/warehouse.py#L133) |
| `invoice_requests` | 32 | 8 | 32 | [InvoiceRequest](../../app/models/business_support/invoice.py#L22) |
| `invoices` | 24 | 4 | 24 | [Invoice](../../app/models/sales/invoices.py#L21) |
| `issue_follow_up_records` | 12 | 3 | 12 | [IssueFollowUpRecord](../../app/models/issue.py#L200) |
| `issue_follow_ups` | 11 | 3 | 11 | [IssueFollowUp](../../app/models/acceptance.py#L288) |
| `issue_statistics_snapshots` | 38 | 1 | 38 | [IssueStatisticsSnapshot](../../app/models/issue.py#L238) |
| `issue_templates` | 21 | 1 | 21 | [IssueTemplate](../../app/models/issue.py#L309) |
| `issues` | 44 | 11 | 44 | [Issue](../../app/models/issue.py#L39) |
| `job_duty_template` | 19 | 1 | 19 | [JobDutyTemplate](../../app/models/task_center.py#L216) |
| `job_levels` | 11 | 1 | 11 | [JobLevel](../../app/models/organization.py#L534) |
| `jwt_token_blacklist` | 5 | 0 | — | 未识别字面量声明 |
| `knowledge_alerts` | 11 | 3 | — | [KnowledgeAlert](../../app/models/knowledge_base.py#L168) |
| `knowledge_base` | 24 | 2 | 24 | [KnowledgeBase](../../app/models/service/knowledge.py#L12) |
| `knowledge_contribution` | 17 | 3 | 17 | [KnowledgeContribution](../../app/models/engineer_performance/common.py#L154) |
| `knowledge_entries` | 37 | 5 | — | [KnowledgeEntry](../../app/models/knowledge_base.py#L66) |
| `knowledge_reuse_log` | 10 | 4 | 9 | [KnowledgeReuseLog](../../app/models/engineer_performance/common.py#L194) |
| `kpi_data_sources` | 18 | 2 | 18 | [KPIDataSource](../../app/models/strategy/core.py#L248) |
| `kpi_history` | 15 | 3 | 15 | [KPIHistory](../../app/models/strategy/core.py#L201) |
| `kpis` | 24 | 3 | 24 | [KPI](../../app/models/strategy/core.py#L128) |
| `lead_follow_ups` | 11 | 3 | 11 | [LeadFollowUp](../../app/models/sales/leads.py#L87) |
| `lead_requirement_details` | 62 | 3 | 62 | [LeadRequirementDetail](../../app/models/sales/technical_assessment.py#L162) |
| `leads` | 31 | 5 | 23 | [Lead](../../app/models/sales/leads.py#L29) |
| `lessons_learned` | 16 | 1 | — | 未识别字面量声明 |
| `login_attempts` | 10 | 1 | 9 | [LoginAttempt](../../app/models/login_attempt.py#L14) |
| `machines` | 29 | 3 | 29 | [Machine](../../app/models/project/core.py#L465) |
| `management_rhythm_config` | 13 | 2 | 13 | [ManagementRhythmConfig](../../app/models/management_rhythm.py#L27) |
| `margin_alert_configs` | 22 | 2 | 22 | [MarginAlertConfig](../../app/models/sales/margin_alert.py#L47) |
| `margin_alert_records` | 30 | 10 | 30 | [MarginAlertRecord](../../app/models/sales/margin_alert.py#L109) |
| `mat_alert_log` | 15 | 2 | 15 | [AlertHandleLog](../../app/models/shortage/alerts.py#L28) |
| `mat_kit_check` | 23 | 5 | 23 | [KitCheck](../../app/models/shortage/requirements.py#L124) |
| `mat_material_requirement` | 21 | 4 | 21 | [MaterialRequirement](../../app/models/shortage/requirements.py#L70) |
| `mat_shortage_daily_report` | 26 | 1 | 26 | [ShortageDailyReport](../../app/models/shortage/alerts.py#L70) |
| `mat_work_order_bom` | 18 | 4 | 18 | [WorkOrderBom](../../app/models/shortage/requirements.py#L25) |
| `material_alert` | 28 | 5 | 28 | [MaterialAlert](../../app/models/production/material_tracking.py#L155) |
| `material_alert_rule` | 20 | 4 | 20 | [MaterialAlertRule](../../app/models/production/material_tracking.py#L235) |
| `material_alternatives` | 16 | 4 | 16 | [MaterialAlternative](../../app/models/kitting_optimization.py#L99) |
| `material_arrivals` | 25 | 7 | 25 | [MaterialArrival](../../app/models/shortage/arrivals.py#L24) |
| `material_batch` | 24 | 5 | 24 | [MaterialBatch](../../app/models/production/material_tracking.py#L25) |
| `material_categories` | 12 | 2 | 12 | [MaterialCategory](../../app/models/material.py#L23) |
| `material_consumption` | 25 | 8 | 25 | [MaterialConsumption](../../app/models/production/material_tracking.py#L87) |
| `material_cost_update_reminders` | 17 | 2 | 17 | [MaterialCostUpdateReminder](../../app/models/sales/quotes.py#L375) |
| `material_demand_forecasts` | 35 | 4 | 35 | [MaterialDemandForecast](../../app/models/shortage/smart_alert.py#L243) |
| `material_progress_subscriptions` | 11 | 3 | 11 | [MaterialProgressSubscription](../../app/models/material_progress_subscription.py#L19) |
| `material_requisition` | 17 | 6 | 17 | [MaterialRequisition](../../app/models/production/material.py#L23) |
| `material_requisition_item` | 11 | 3 | 11 | [MaterialRequisitionItem](../../app/models/production/material.py#L68) |
| `material_reservation` | 21 | 7 | 21 | [MaterialReservation](../../app/models/inventory_tracking.py#L162) |
| `material_shortages` | 32 | 9 | 32 | [MaterialShortage](../../app/models/material.py#L245) |
| `material_stock` | 21 | 2 | 21 | [MaterialStock](../../app/models/inventory_tracking.py#L100) |
| `material_substitutions` | 31 | 10 | 31 | [MaterialSubstitution](../../app/models/shortage/handling.py#L11) |
| `material_suppliers` | 16 | 3 | 16 | [MaterialSupplier](../../app/models/material.py#L103) |
| `material_transaction` | 22 | 3 | 22 | [MaterialTransaction](../../app/models/inventory_tracking.py#L26) |
| `material_transfers` | 27 | 8 | 27 | [MaterialTransfer](../../app/models/shortage/handling.py#L84) |
| `materials` | 25 | 4 | 25 | [Material](../../app/models/material.py#L47) |
| `mechanical_debug_issue` | 18 | 4 | 18 | [MechanicalDebugIssue](../../app/models/engineer_performance/mechanical.py#L62) |
| `meeting_action_item` | 14 | 4 | 14 | [MeetingActionItem](../../app/models/management_rhythm.py#L228) |
| `meeting_report` | 20 | 2 | 20 | [MeetingReport](../../app/models/management_rhythm.py#L334) |
| `meeting_report_config` | 13 | 2 | 13 | [MeetingReportConfig](../../app/models/management_rhythm.py#L414) |
| `menu_permissions` | 15 | 2 | 15 | [MenuPermission](../../app/models/permission.py#L116) |
| `mes_assembly_stage` | 12 | 1 | 12 | [AssemblyStage](../../app/models/assembly_kit.py#L27) |
| `mes_assembly_template` | 12 | 2 | 12 | [AssemblyTemplate](../../app/models/assembly_kit.py#L55) |
| `mes_category_stage_mapping` | 17 | 3 | 17 | [CategoryStageMapping](../../app/models/assembly_kit.py#L86) |
| `mes_kit_rate_snapshot` | 24 | 3 | 22 | [KitRateSnapshot](../../app/models/assembly_kit.py#L452) |
| `mes_material_readiness` | 33 | 6 | 33 | [MaterialReadiness](../../app/models/assembly_kit.py#L189) |
| `mes_project_staffing_need` | 21 | 3 | 21 | [MesProjectStaffingNeed](../../app/models/staff_matching.py#L253) |
| `mes_scheduling_suggestion` | 25 | 5 | 25 | [SchedulingSuggestion](../../app/models/assembly_kit.py#L400) |
| `mes_shortage_alert_rule` | 21 | 2 | 21 | [ShortageAlertRule](../../app/models/assembly_kit.py#L359) |
| `mes_shortage_detail` | 37 | 7 | 37 | [ShortageDetail](../../app/models/assembly_kit.py#L271) |
| `monthly_work_summary` | 13 | 2 | 13 | [MonthlyWorkSummary](../../app/models/performance/monthly_system.py#L12) |
| `new_product_requests` | 20 | 6 | 20 | [NewProductRequest](../../app/modules/presale/models/advantage_product.py#L212) |
| `node_configs` | 12 | 2 | 12 | [NodeConfig](../../app/models/project_template_config.py#L105) |
| `node_definitions` | 20 | 2 | 20 | [NodeDefinition](../../app/models/stage_template.py#L111) |
| `node_tasks` | 23 | 4 | 23 | [NodeTask](../../app/models/stage_instance.py#L186) |
| `notification_settings` | 16 | 2 | 16 | [NotificationSettings](../../app/models/notification.py#L73) |
| `notifications` | 16 | 2 | 16 | [Notification](../../app/models/notification.py#L23) |
| `open_items` | 16 | 2 | 16 | [OpenItem](../../app/models/sales/technical_assessment.py#L266) |
| `opportunities` | 35 | 6 | 29 | [Opportunity](../../app/models/sales/leads.py#L117) |
| `opportunity_requirements` | 13 | 2 | 13 | [OpportunityRequirement](../../app/models/sales/leads.py#L173) |
| `organization_units` | 13 | 3 | 13 | [OrganizationUnit](../../app/models/organization.py#L442) |
| `otd_risk_snapshots` | 23 | 2 | 23 | [OTDRiskSnapshot](../../app/models/otd_risk_snapshot.py#L31) |
| `otd_threshold_configs` | 43 | 2 | 43 | [OtdThresholdConfig](../../app/models/otd_threshold_config.py#L45) |
| `outbound_order_items` | 13 | 3 | 13 | [OutboundOrderItem](../../app/models/warehouse.py#L117) |
| `outbound_orders` | 18 | 2 | 18 | [OutboundOrder](../../app/models/warehouse.py#L96) |
| `outsourcing_deliveries` | 18 | 5 | 18 | [OutsourcingDelivery](../../app/models/outsourcing.py#L146) |
| `outsourcing_delivery_items` | 14 | 3 | 14 | [OutsourcingDeliveryItem](../../app/models/outsourcing.py#L192) |
| `outsourcing_evaluations` | 17 | 4 | 17 | [OutsourcingEvaluation](../../app/models/outsourcing.py#L330) |
| `outsourcing_inspections` | 23 | 4 | 23 | [OutsourcingInspection](../../app/models/outsourcing.py#L231) |
| `outsourcing_order_items` | 26 | 3 | 26 | [OutsourcingOrderItem](../../app/models/outsourcing.py#L88) |
| `outsourcing_orders` | 26 | 5 | 27 | [OutsourcingOrder](../../app/models/outsourcing.py#L24) |
| `outsourcing_payments` | 19 | 5 | 19 | [OutsourcingPayment](../../app/models/outsourcing.py#L286) |
| `outsourcing_progress` | 16 | 4 | 16 | [OutsourcingProgress](../../app/models/outsourcing.py#L368) |
| `outsourcing_vendors` | 26 | 1 | — | 未识别字面量声明 |
| `overtime_application` | 23 | 4 | 23 | [OvertimeApplication](../../app/models/timesheet.py#L267) |
| `payment_reminders` | 17 | 4 | 17 | [PaymentReminder](../../app/models/business_support/payment.py#L12) |
| `payments` | 20 | 0 | — | 未识别字面量声明 |
| `performance_adjustment_history` | 17 | 3 | 17 | [PerformanceAdjustmentHistory](../../app/models/performance/appeal_adjustment.py#L58) |
| `performance_appeal` | 19 | 4 | 19 | [PerformanceAppeal](../../app/models/performance/appeal_adjustment.py#L13) |
| `performance_contract_items` | 22 | 2 | 22 | [PerformanceContractItem](../../app/models/performance/contract.py#L60) |
| `performance_contracts` | 26 | 1 | 26 | [PerformanceContract](../../app/models/performance/contract.py#L10) |
| `performance_evaluation` | 14 | 3 | 14 | [PerformanceEvaluation](../../app/models/performance/result_evaluation.py#L104) |
| `performance_evaluation_record` | 15 | 5 | 15 | [PerformanceEvaluationRecord](../../app/models/performance/monthly_system.py#L50) |
| `performance_indicator` | 17 | 1 | 17 | [PerformanceIndicator](../../app/models/performance/period_indicator.py#L48) |
| `performance_period` | 15 | 1 | 15 | [PerformancePeriod](../../app/models/performance/period_indicator.py#L11) |
| `performance_ranking_snapshot` | 16 | 2 | 16 | [PerformanceRankingSnapshot](../../app/models/performance/contribution_ranking.py#L46) |
| `performance_result` | 38 | 4 | 37 | [PerformanceResult](../../app/models/performance/result_evaluation.py#L24) |
| `permission_audits` | 11 | 2 | 11 | [PermissionAudit](../../app/models/user.py#L298) |
| `permission_cache_revisions` | 4 | 0 | — | 未识别字面量声明 |
| `permission_groups` | 10 | 2 | 10 | [PermissionGroup](../../app/models/permission.py#L96) |
| `personal_goal` | 19 | 3 | 19 | [PersonalGoal](../../app/models/culture_wall.py#L83) |
| `personal_kpis` | 23 | 3 | 23 | [PersonalKPI](../../app/models/strategy/decomposition.py#L85) |
| `pipeline_break_records` | 13 | 2 | — | 未识别字面量声明 |
| `pipeline_health_snapshots` | 10 | 1 | — | 未识别字面量声明 |
| `pitfall_learning_progress` | 9 | 3 | 9 | [PitfallLearningProgress](../../app/models/pitfall.py#L121) |
| `pitfall_recommendations` | 10 | 3 | 10 | [PitfallRecommendation](../../app/models/pitfall.py#L89) |
| `pitfalls` | 28 | 3 | 28 | [Pitfall](../../app/models/pitfall.py#L25) |
| `plc_module_library` | 17 | 2 | 17 | [PlcModuleLibrary](../../app/models/engineer_performance/electrical.py#L99) |
| `plc_program_version` | 16 | 3 | 16 | [PlcProgramVersion](../../app/models/engineer_performance/electrical.py#L61) |
| `pmo_change_request` | 28 | 3 | 28 | [PmoChangeRequest](../../app/models/pmo/change_risk.py#L23) |
| `pmo_meeting` | 21 | 4 | 21 | [PmoMeeting](../../app/models/pmo/cost_meeting.py#L51) |
| `pmo_project_closure` | 32 | 3 | 29 | [PmoProjectClosure](../../app/models/pmo/resource_closure.py#L46) |
| `pmo_project_cost` | 16 | 3 | 16 | [PmoProjectCost](../../app/models/pmo/cost_meeting.py#L10) |
| `pmo_project_initiation` | 29 | 5 | 29 | [PmoProjectInitiation](../../app/models/pmo/initiation_phase.py#L23) |
| `pmo_project_phase` | 22 | 2 | 22 | [PmoProjectPhase](../../app/models/pmo/initiation_phase.py#L84) |
| `pmo_project_risk` | 24 | 3 | 24 | [PmoProjectRisk](../../app/models/pmo/change_risk.py#L75) |
| `pmo_resource_allocation` | 16 | 3 | 16 | [PmoResourceAllocation](../../app/models/pmo/resource_closure.py#L12) |
| `position_competency_model` | 9 | 2 | 9 | [PositionCompetencyModel](../../app/models/qualification.py#L115) |
| `position_role_mapping` | 7 | 0 | — | 未识别字面量声明 |
| `position_roles` | 7 | 3 | 5 | [PositionRole](../../app/models/organization.py#L596) |
| `positions` | 12 | 2 | 12 | [Position](../../app/models/organization.py#L499) |
| `presale_agent_metrics` | 19 | 1 | 19 | [PresaleAgentMetric](../../app/modules/presale/models/presale_agent_metric.py#L19) |
| `presale_agent_revisions` | 16 | 1 | 16 | [PresaleAgentRevision](../../app/modules/presale/models/presale_agent_revision.py#L19) |
| `presale_ai_audit_log` | 12 | 2 | 11 | [PresaleAIAuditLog](../../app/modules/presale/models/presale_ai.py#L181) |
| `presale_ai_config` | 11 | 1 | 11 | [PresaleAIConfig](../../app/modules/presale/models/presale_ai.py#L125) |
| `presale_ai_cost_estimation` | 27 | 1 | 26 | [PresaleAICostEstimation](../../app/models/sales/presale_ai_cost.py#L26) |
| `presale_ai_emotion_analysis` | 12 | 2 | 11 | [PresaleAIEmotionAnalysis](../../app/modules/presale/models/presale_ai_emotion_analysis.py#L29) |
| `presale_ai_feedback` | 9 | 2 | 9 | [PresaleAIFeedback](../../app/modules/presale/models/presale_ai.py#L93) |
| `presale_ai_generation_log` | 13 | 2 | 12 | [PresaleAIGenerationLog](../../app/modules/presale/models/presale_ai_solution.py#L89) |
| `presale_ai_qa` | 10 | 1 | 9 | [PresaleAIQA](../../app/modules/presale/models/presale_ai_qa.py#L11) |
| `presale_ai_quotation` | 23 | 1 | 23 | [PresaleAIQuotation](../../app/modules/presale/models/presale_ai_quotation.py#L44) |
| `presale_ai_requirement_analysis` | 20 | 3 | 20 | [PresaleAIRequirementAnalysis](../../app/modules/presale/models/presale_ai_requirement_analysis.py#L14) |
| `presale_ai_solution` | 29 | 4 | 29 | [PresaleAISolution](../../app/modules/presale/models/presale_ai_solution.py#L14) |
| `presale_ai_usage_stats` | 10 | 2 | 10 | [PresaleAIUsageStats](../../app/modules/presale/models/presale_ai.py#L61) |
| `presale_ai_win_rate` | 14 | 2 | 14 | [PresaleAIWinRate](../../app/models/sales/presale_ai_win_rate.py#L35) |
| `presale_ai_workflow_log` | 12 | 1 | 11 | [PresaleAIWorkflowLog](../../app/modules/presale/models/presale_ai.py#L153) |
| `presale_cost_history` | 12 | 1 | 12 | [PresaleCostHistory](../../app/models/sales/presale_ai_cost.py#L92) |
| `presale_cost_optimization_record` | 14 | 2 | 13 | [PresaleCostOptimizationRecord](../../app/models/sales/presale_ai_cost.py#L125) |
| `presale_customer_tech_profile` | 17 | 1 | 17 | [PresaleCustomerTechProfile](../../app/modules/presale/models/core.py#L454) |
| `presale_emotion_trend` | 8 | 2 | 8 | [PresaleEmotionTrend](../../app/modules/presale/models/presale_emotion_trend.py#L11) |
| `presale_expenses` | 30 | 7 | 30 | [PresaleExpense](../../app/modules/presale/models/presale_expense.py#L24) |
| `presale_follow_up_reminder` | 10 | 2 | 9 | [PresaleFollowUpReminder](../../app/modules/presale/models/presale_follow_up_reminder.py#L29) |
| `presale_knowledge_case` | 36 | 1 | 18 | [PresaleKnowledgeCase](../../app/modules/presale/models/presale_knowledge_case.py#L11) |
| `presale_mobile_assistant_chat` | 11 | 3 | 11 | [PresaleMobileAssistantChat](../../app/modules/presale/models/presale_mobile.py#L23) |
| `presale_mobile_offline_data` | 11 | 2 | 11 | [PresaleMobileOfflineData](../../app/modules/presale/models/presale_mobile.py#L110) |
| `presale_mobile_quick_estimate` | 15 | 4 | 15 | [PresaleMobileQuickEstimate](../../app/modules/presale/models/presale_mobile.py#L85) |
| `presale_proposal_versions` | 12 | 1 | 11 | [PresaleProposalVersion](../../app/modules/presale/models/presale_proposal.py#L64) |
| `presale_proposals` | 16 | 1 | 16 | [PresaleProposal](../../app/modules/presale/models/presale_proposal.py#L20) |
| `presale_solution` | 32 | 5 | 32 | [PresaleSolution](../../app/modules/presale/models/core.py#L268) |
| `presale_solution_cost` | 14 | 2 | 14 | [PresaleSolutionCost](../../app/modules/presale/models/core.py#L347) |
| `presale_solution_template` | 15 | 2 | 15 | [PresaleSolutionTemplate](../../app/modules/presale/models/core.py#L382) |
| `presale_support_ticket` | 41 | 6 | 41 | [PresaleSupportTicket](../../app/modules/presale/models/core.py#L95) |
| `presale_tender_record` | 25 | 3 | 25 | [PresaleTenderRecord](../../app/modules/presale/models/core.py#L495) |
| `presale_ticket_deliverable` | 16 | 4 | 16 | [PresaleTicketDeliverable](../../app/modules/presale/models/core.py#L199) |
| `presale_ticket_progress` | 10 | 3 | 9 | [PresaleTicketProgress](../../app/modules/presale/models/core.py#L237) |
| `presale_usage_feedback` | 16 | 1 | 16 | [PresaleUsageFeedback](../../app/modules/presale/models/presale_usage_feedback.py#L21) |
| `presale_visit_record` | 15 | 4 | 15 | [PresaleVisitRecord](../../app/modules/presale/models/presale_mobile.py#L48) |
| `presale_win_rate_history` | 15 | 3 | 15 | [PresaleWinRateHistory](../../app/models/sales/presale_ai_win_rate.py#L81) |
| `presale_workload` | 12 | 2 | 12 | [PresaleWorkload](../../app/modules/presale/models/core.py#L422) |
| `process_dict` | 11 | 1 | 11 | [ProcessDict](../../app/models/production/process.py#L11) |
| `production_daily_report` | 23 | 3 | 23 | [ProductionDailyReport](../../app/models/production/material.py#L99) |
| `production_exception` | 24 | 7 | 24 | [ProductionException](../../app/models/production/production_exception.py#L22) |
| `production_plan` | 18 | 5 | 18 | [ProductionPlan](../../app/models/production/production_plan.py#L11) |
| `production_progress_log` | 22 | 4 | 22 | [ProductionProgressLog](../../app/models/production/production_progress_log.py#L21) |
| `production_resource_conflicts` | 23 | 4 | 23 | [ProductionResourceConflict](../../app/models/production/production_schedule.py#L98) |
| `production_schedule` | 31 | 9 | 31 | [ProductionSchedule](../../app/models/production/production_schedule.py#L22) |
| `progress_alert` | 25 | 6 | 25 | [ProgressAlert](../../app/models/production/progress_alert.py#L21) |
| `progress_logs` | 8 | 3 | 7 | [ProgressLog](../../app/models/progress.py#L263) |
| `progress_reports` | 15 | 5 | 15 | [ProgressReport](../../app/models/progress.py#L339) |
| `project_best_practices` | 22 | 4 | 22 | [ProjectBestPractice](../../app/models/project_review.py#L168) |
| `project_budget_items` | 12 | 3 | 12 | [ProjectBudgetItem](../../app/models/budget.py#L89) |
| `project_budgets` | 22 | 5 | 22 | [ProjectBudget](../../app/models/budget.py#L25) |
| `project_change_impacts` | 35 | 6 | 35 | [ProjectChangeImpact](../../app/models/project/change_impact.py#L26) |
| `project_contribution` | 17 | 4 | 16 | [ProjectContribution](../../app/models/performance/contribution_ranking.py#L12) |
| `project_cost_allocation_rules` | 16 | 2 | 16 | [ProjectCostAllocationRule](../../app/models/budget.py#L127) |
| `project_cost_benchmarks` | 28 | 4 | 28 | [ProjectCostBenchmark](../../app/models/project/cost_benchmark.py#L37) |
| `project_cost_summaries` | 15 | 2 | — | [ProjectCostSummary](../../app/models/bom/cost_breakdown.py#L112) |
| `project_costs` | 18 | 4 | 18 | [ProjectCost](../../app/models/project/financial.py#L139) |
| `project_delivery_change_logs` | 18 | 3 | 18 | [ProjectDeliveryChangeLog](../../app/models/project_delivery.py#L308) |
| `project_delivery_dependencies` | 9 | 4 | 9 | [ProjectDeliveryDependency](../../app/models/project_delivery.py#L363) |
| `project_delivery_long_cycle_purchases` | 20 | 3 | 20 | [ProjectDeliveryLongCyclePurchase](../../app/models/project_delivery.py#L200) |
| `project_delivery_mechanical_designs` | 18 | 4 | 18 | [ProjectDeliveryMechanicalDesign](../../app/models/project_delivery.py#L251) |
| `project_delivery_schedules` | 22 | 8 | 22 | [ProjectDeliverySchedule](../../app/models/project_delivery.py#L29) |
| `project_delivery_tasks` | 30 | 6 | 30 | [ProjectDeliveryTask](../../app/models/project_delivery.py#L115) |
| `project_documents` | 21 | 6 | 21 | [ProjectDocument](../../app/models/project/document.py#L22) |
| `project_erp` | 11 | 2 | 11 | [ProjectERP](../../app/models/project/extensions.py#L93) |
| `project_evaluation_dimensions` | 13 | 1 | 13 | [ProjectEvaluationDimension](../../app/models/project_evaluation.py#L129) |
| `project_evaluations` | 20 | 3 | 20 | [ProjectEvaluation](../../app/models/project_evaluation.py#L27) |
| `project_financials` | 11 | 2 | 11 | [ProjectFinancial](../../app/models/project/extensions.py#L37) |
| `project_health_snapshots` | 21 | 2 | 21 | [ProjectHealthSnapshot](../../app/models/alert.py#L403) |
| `project_implementations` | 12 | 2 | 12 | [ProjectImplementation](../../app/models/project/extensions.py#L208) |
| `project_lessons` | 21 | 3 | 21 | [ProjectLesson](../../app/models/project_review.py#L109) |
| `project_margin_snapshots` | 14 | 2 | 14 | [ProjectMarginSnapshot](../../app/models/project_margin_snapshot.py#L25) |
| `project_member_contributions` | 16 | 3 | 16 | [ProjectMemberContribution](../../app/models/project/team.py#L100) |
| `project_members` | 20 | 7 | 20 | [ProjectMember](../../app/models/project/team.py#L22) |
| `project_milestones` | 18 | 4 | 18 | [ProjectMilestone](../../app/models/project/financial.py#L23) |
| `project_node_instances` | 30 | 7 | 30 | [ProjectNodeInstance](../../app/models/stage_instance.py#L98) |
| `project_payment_plans` | 23 | 5 | 23 | [ProjectPaymentPlan](../../app/models/project/financial.py#L69) |
| `project_presales` | 12 | 2 | 12 | [ProjectPresale](../../app/models/project/extensions.py#L259) |
| `project_requirements` | 27 | 3 | 27 | [ProjectRequirement](../../app/models/project_requirements.py#L21) |
| `project_reviews` | 35 | 3 | 35 | [ProjectReview](../../app/models/project_review.py#L27) |
| `project_risk_history` | 11 | 2 | 11 | [ProjectRiskHistory](../../app/models/project/risk_history.py#L17) |
| `project_risk_snapshot` | 13 | 2 | 13 | [ProjectRiskSnapshot](../../app/models/project/risk_history.py#L60) |
| `project_risks` | 28 | 5 | 28 | [ProjectRisk](../../app/models/project_risk.py#L49) |
| `project_role_configs` | 10 | 4 | 10 | [ProjectRoleConfig](../../app/models/project_role.py#L85) |
| `project_role_types` | 12 | 1 | 12 | [ProjectRoleType](../../app/models/project_role.py#L24) |
| `project_schedule_plans` | 27 | 4 | 27 | [ProjectSchedulePlan](../../app/models/project_schedule.py#L20) |
| `project_schedule_prediction` | 13 | 1 | 13 | [ProjectSchedulePrediction](../../app/models/project/schedule_prediction.py#L27) |
| `project_stage_instances` | 28 | 3 | 28 | [ProjectStageInstance](../../app/models/stage_instance.py#L32) |
| `project_stage_resource_plan` | 17 | 5 | 17 | [ProjectStageResourcePlan](../../app/models/project/resource_plan.py#L43) |
| `project_stages` | 21 | 2 | 21 | [ProjectStage](../../app/models/project/lifecycle.py#L40) |
| `project_status_logs` | 17 | 4 | 15 | [ProjectStatusLog](../../app/models/project/lifecycle.py#L173) |
| `project_statuses` | 12 | 2 | 12 | [ProjectStatus](../../app/models/project/lifecycle.py#L138) |
| `project_team_approvals` | 12 | 3 | 12 | [ProjectTeamApproval](../../app/models/project_team.py#L140) |
| `project_team_members` | 18 | 3 | 18 | [ProjectTeamMember](../../app/models/project_team.py#L88) |
| `project_team_plans` | 28 | 4 | 28 | [ProjectTeamPlan](../../app/models/project_team.py#L22) |
| `project_template_configs` | 12 | 2 | 12 | [ProjectTemplateConfig](../../app/models/project_template_config.py#L25) |
| `project_template_versions` | 12 | 4 | 12 | [ProjectTemplateVersion](../../app/models/project/document.py#L127) |
| `project_templates` | 18 | 3 | 18 | [ProjectTemplate](../../app/models/project/document.py#L69) |
| `project_warranties` | 10 | 2 | 10 | [ProjectWarranty](../../app/models/project/extensions.py#L147) |
| `projects` | 76 | 13 | 75 | [Project](../../app/models/project/core.py#L26) |
| `purchase_material_costs` | 27 | 3 | 27 | [PurchaseMaterialCost](../../app/models/sales/quotes.py#L308) |
| `purchase_order_items` | 25 | 4 | 25 | [PurchaseOrderItem](../../app/models/purchase.py#L95) |
| `purchase_order_trackings` | 17 | 2 | 17 | [PurchaseOrderTracking](../../app/models/purchase_intelligence.py#L257) |
| `purchase_orders` | 31 | 6 | 31 | [PurchaseOrder](../../app/models/purchase.py#L23) |
| `purchase_request_items` | 17 | 4 | 17 | [PurchaseRequestItem](../../app/models/purchase.py#L313) |
| `purchase_requests` | 26 | 8 | 26 | [PurchaseRequest](../../app/models/purchase.py#L244) |
| `purchase_suggestions` | 32 | 6 | 32 | [PurchaseSuggestion](../../app/models/purchase_intelligence.py#L25) |
| `qualification_assessment` | 14 | 4 | 14 | [QualificationAssessment](../../app/models/qualification.py#L217) |
| `qualification_level` | 10 | 1 | 10 | [QualificationLevel](../../app/models/qualification.py#L76) |
| `quality_alert_rule` | 21 | 4 | 21 | [QualityAlertRule](../../app/models/production/quality_inspection.py#L157) |
| `quality_inspection` | 27 | 6 | 27 | [QualityInspection](../../app/models/production/quality_inspection.py#L20) |
| `quality_risk_detection` | 27 | 5 | 27 | [QualityRiskDetection](../../app/models/quality_risk_detection.py#L86) |
| `quality_test_recommendations` | 29 | 4 | 29 | [QualityTestRecommendation](../../app/models/quality_risk_detection.py#L161) |
| `quotation_versions` | 9 | 2 | 8 | [QuotationVersion](../../app/modules/presale/models/presale_ai_quotation.py#L93) |
| `quote_cost_templates` | 16 | 2 | 16 | [QuoteCostTemplate](../../app/models/sales/quotes.py#L268) |
| `quote_items` | 16 | 2 | 14 | [QuoteItem](../../app/models/sales/quotes.py#L234) |
| `quote_template_versions` | 16 | 5 | 16 | [QuoteTemplateVersion](../../app/models/sales/quotes.py#L494) |
| `quote_templates` | 13 | 3 | 13 | [QuoteTemplate](../../app/models/sales/quotes.py#L454) |
| `quote_versions` | 33 | 5 | 33 | [QuoteVersion](../../app/models/sales/quotes.py#L117) |
| `quotes` | 15 | 5 | 12 | [Quote](../../app/models/sales/quotes.py#L25) |
| `rd_cost` | 28 | 8 | 28 | [RdCost](../../app/models/rd_project.py#L164) |
| `rd_cost_allocation_rule` | 14 | 1 | 14 | [RdCostAllocationRule](../../app/models/rd_project.py#L246) |
| `rd_cost_type` | 12 | 1 | 12 | [RdCostType](../../app/models/rd_project.py#L135) |
| `rd_project` | 34 | 6 | 34 | [RdProject](../../app/models/rd_project.py#L51) |
| `rd_project_category` | 10 | 1 | 10 | [RdProjectCategory](../../app/models/rd_project.py#L28) |
| `rd_report_record` | 17 | 2 | 17 | [RdReportRecord](../../app/models/rd_project.py#L283) |
| `receivable_disputes` | 11 | 3 | 11 | [ReceivableDispute](../../app/models/sales/invoices.py#L91) |
| `reconciliations` | 23 | 2 | 23 | [Reconciliation](../../app/models/business_support/reconciliation.py#L22) |
| `report_archive` | 15 | 2 | 15 | [ReportArchive](../../app/models/report.py#L150) |
| `report_definition` | 19 | 3 | 19 | [ReportDefinition](../../app/models/report_center.py#L123) |
| `report_generation` | 21 | 4 | 21 | [ReportGeneration](../../app/models/report_center.py#L175) |
| `report_metric_definition` | 21 | 2 | 21 | [ReportMetricDefinition](../../app/models/management_rhythm.py#L492) |
| `report_recipient` | 10 | 2 | 10 | [ReportRecipient](../../app/models/report.py#L198) |
| `report_subscription` | 20 | 4 | 20 | [ReportSubscription](../../app/models/report_center.py#L225) |
| `report_template` | 23 | 2 | 23 | [TimesheetReportTemplate](../../app/models/report.py#L88)、[ReportTemplate](../../app/models/report_center.py#L78) |
| `requirement_freezes` | 12 | 2 | 12 | [RequirementFreeze](../../app/models/sales/technical_assessment.py#L239) |
| `resource_conflicts` | 16 | 5 | 16 | [ResourceConflict](../../app/models/project/resource_plan.py#L108) |
| `review_checklist_records` | 14 | 4 | 13 | [ReviewChecklistRecord](../../app/models/technical_review.py#L177) |
| `review_issues` | 18 | 4 | 18 | [ReviewIssue](../../app/models/technical_review.py#L216) |
| `review_materials` | 13 | 3 | 13 | [ReviewMaterial](../../app/models/technical_review.py#L147) |
| `review_participants` | 12 | 4 | 11 | [ReviewParticipant](../../app/models/technical_review.py#L109) |
| `rework_order` | 27 | 7 | 27 | [ReworkOrder](../../app/models/production/quality_inspection.py#L207) |
| `rhythm_dashboard_snapshot` | 19 | 2 | 19 | [RhythmDashboardSnapshot](../../app/models/management_rhythm.py#L279) |
| `role_api_permissions` | 6 | 3 | 5 | [RoleApiPermission](../../app/models/user.py#L238) |
| `role_menus` | 7 | 3 | 6 | [RoleMenu](../../app/models/permission.py#L184) |
| `role_templates` | 17 | 0 | 17 | [RoleTemplate](../../app/models/user.py#L273) |
| `roles` | 22 | 4 | 21 | [Role](../../app/models/user.py#L146) |
| `salary_records` | 20 | 3 | 20 | [SalaryRecord](../../app/models/organization.py#L362) |
| `sales_data_audit_requests` | 22 | 4 | 20 | [SalesDataAuditRequest](../../app/models/sales/data_audit.py#L37) |
| `sales_funnel_stages` | 18 | 1 | 18 | [SalesFunnelStage](../../app/models/sales/sales_funnel.py#L84) |
| `sales_operation_logs` | 20 | 2 | 18 | [SalesOperationLog](../../app/models/sales/operation_log.py#L18) |
| `sales_order_items` | 12 | 2 | 12 | [SalesOrderItem](../../app/models/business_support/sales_order.py#L104) |
| `sales_orders` | 28 | 6 | 28 | [SalesOrder](../../app/models/business_support/sales_order.py#L23) |
| `sales_ranking_configs` | 7 | 3 | 7 | [SalesRankingConfig](../../app/models/sales/workflow.py#L61) |
| `sales_regions` | 16 | 5 | 16 | [SalesRegion](../../app/models/sales/region.py#L21) |
| `sales_targets` | 15 | 5 | 15 | [SalesTarget](../../app/models/sales/workflow.py#L21) |
| `sales_team_members` | 11 | 3 | 11 | [SalesTeamMember](../../app/models/sales/team.py#L88) |
| `sales_teams` | 14 | 5 | 14 | [SalesTeam](../../app/models/sales/team.py#L26) |
| `satisfaction_survey_templates` | 16 | 2 | 16 | [SatisfactionSurveyTemplate](../../app/models/service/communication_satisfaction.py#L150) |
| `schedule_adjustment_log` | 23 | 4 | 23 | [ScheduleAdjustmentLog](../../app/models/production/production_schedule.py#L168) |
| `schedule_alerts` | 21 | 2 | 21 | [ScheduleAlert](../../app/models/project/schedule_prediction.py#L180) |
| `schedule_baselines` | 7 | 3 | 7 | [ScheduleBaseline](../../app/models/progress.py#L286) |
| `schedule_tasks` | 24 | 3 | 24 | [ScheduleTask](../../app/models/project_schedule.py#L86) |
| `scheduler_task_configs` | 17 | 2 | 17 | [SchedulerTaskConfig](../../app/models/scheduler_config.py#L54) |
| `scoring_rules` | 9 | 2 | 9 | [ScoringRule](../../app/models/sales/technical_assessment.py#L102) |
| `service_records` | 28 | 5 | 28 | [ServiceRecord](../../app/models/service/record.py#L23) |
| `service_ticket_cc_users` | 8 | 3 | 8 | [ServiceTicketCcUser](../../app/models/service/ticket.py#L129) |
| `service_ticket_projects` | 7 | 3 | 7 | [ServiceTicketProject](../../app/models/service/ticket.py#L99) |
| `service_tickets` | 27 | 5 | 27 | [ServiceTicket](../../app/models/service/ticket.py#L12) |
| `shortage_alerts_enhanced` | 45 | 8 | 45 | [ShortageAlert](../../app/models/shortage/smart_alert.py#L28) |
| `shortage_handling_plans` | 40 | 7 | 40 | [ShortageHandlingPlan](../../app/models/shortage/smart_alert.py#L138) |
| `shortage_reports` | 25 | 8 | 25 | [ShortageReport](../../app/models/shortage/reports.py#L13) |
| `sla_monitors` | 19 | 3 | 19 | [SLAMonitor](../../app/models/sla.py#L84) |
| `sla_policies` | 17 | 2 | 17 | [SLAPolicy](../../app/models/sla.py#L29) |
| `solution_credit_configs` | 8 | 1 | 8 | [SolutionCreditConfig](../../app/models/user.py#L365) |
| `solution_credit_transactions` | 15 | 3 | 14 | [SolutionCreditTransaction](../../app/models/user.py#L320) |
| `solution_templates` | 24 | 3 | 24 | [SolutionTemplate](../../app/models/issue.py#L137) |
| `spec_match_records` | 12 | 4 | 12 | [SpecMatchRecord](../../app/models/technical_spec.py#L69) |
| `stage_configs` | 12 | 2 | 12 | [StageConfig](../../app/models/project_template_config.py#L64) |
| `stage_definitions` | 14 | 2 | 14 | [StageDefinition](../../app/models/stage_template.py#L72) |
| `stage_dwell_time_alerts` | 21 | 4 | 21 | [StageDwellTimeAlert](../../app/models/sales/sales_funnel.py#L310) |
| `stage_dwell_time_configs` | 14 | 2 | 14 | [StageDwellTimeConfig](../../app/models/sales/sales_funnel.py#L259) |
| `stage_gate_configs` | 17 | 1 | 17 | [StageGateConfig](../../app/models/sales/sales_funnel.py#L144) |
| `stage_gate_results` | 20 | 3 | 20 | [StageGateResult](../../app/models/sales/sales_funnel.py#L198) |
| `stage_template_change_logs` | 12 | 3 | 12 | [StageTemplateChangeLog](../../app/models/stage_template.py#L158) |
| `stage_templates` | 13 | 2 | 13 | [StageTemplate](../../app/models/stage_template.py#L32) |
| `standard_cost_history` | 15 | 3 | 15 | [StandardCostHistory](../../app/models/standard_cost.py#L90) |
| `standard_costs` | 22 | 4 | 22 | [StandardCost](../../app/models/standard_cost.py#L23) |
| `state_transition_logs` | 13 | 2 | 13 | [StateTransitionLog](../../app/models/state_machine.py#L14) |
| `stock_adjustment` | 26 | 5 | 26 | [StockAdjustment](../../app/models/inventory_tracking.py#L226) |
| `stock_count_detail` | 22 | 4 | 22 | [StockCountDetail](../../app/models/inventory_tracking.py#L372) |
| `stock_count_items` | 12 | 3 | 12 | [StockCountItem](../../app/models/warehouse.py#L173) |
| `stock_count_orders` | 16 | 2 | 16 | [StockCountOrder](../../app/models/warehouse.py#L154) |
| `stock_count_task` | 22 | 5 | 22 | [StockCountTask](../../app/models/inventory_tracking.py#L306) |
| `strategic_meeting` | 29 | 5 | 29 | [StrategicMeeting](../../app/models/management_rhythm.py#L83) |
| `strategies` | 18 | 3 | 18 | [Strategy](../../app/models/strategy/core.py#L23) |
| `strategy_calendar_events` | 23 | 4 | 23 | [StrategyCalendarEvent](../../app/models/strategy/review.py#L80) |
| `strategy_comparisons` | 39 | 4 | 39 | [StrategyComparison](../../app/models/strategy/comparison.py#L21) |
| `strategy_reviews` | 24 | 3 | 24 | [StrategyReview](../../app/models/strategy/review.py#L21) |
| `supplier_performances` | 35 | 3 | 35 | [SupplierPerformance](../../app/models/purchase_intelligence.py#L171) |
| `supplier_quotations` | 25 | 3 | 25 | [SupplierQuotation](../../app/models/purchase_intelligence.py#L108) |
| `suppliers` | 32 | 1 | — | 未识别字面量声明 |
| `task_comment` | 11 | 4 | 10 | [TaskComment](../../app/models/task_center.py#L286) |
| `task_completion_proofs` | 14 | 3 | 14 | [TaskCompletionProof](../../app/models/task_center.py#L342) |
| `task_dependencies` | 9 | 3 | 6 | [TaskDependency](../../app/models/progress.py#L234) |
| `task_operation_log` | 12 | 3 | 10 | [TaskOperationLog](../../app/models/task_center.py#L257) |
| `task_reminder` | 11 | 3 | 11 | [TaskReminder](../../app/models/task_center.py#L312) |
| `task_unified` | 67 | 10 | 67 | [TaskUnified](../../app/models/task_center.py#L89) |
| `team_bonus_allocations` | 12 | 4 | 12 | [TeamBonusAllocation](../../app/models/bonus.py#L197) |
| `team_performance_snapshots` | 19 | 2 | 19 | [TeamPerformanceSnapshot](../../app/models/sales/team.py#L144) |
| `team_pk_records` | 15 | 3 | 15 | [TeamPKRecord](../../app/models/sales/team.py#L205) |
| `technical_assessments` | 25 | 2 | 25 | [TechnicalAssessment](../../app/models/sales/technical_assessment.py#L27) |
| `technical_parameter_templates` | 17 | 1 | 17 | [TechnicalParameterTemplate](../../app/modules/presale/models/technical_parameter_template.py#L70) |
| `technical_reviews` | 27 | 7 | 27 | [TechnicalReview](../../app/models/technical_review.py#L27) |
| `technical_spec_requirements` | 15 | 4 | 15 | [TechnicalSpecRequirement](../../app/models/technical_spec.py#L22) |
| `template_categories` | 11 | 2 | 11 | [TemplateCategory](../../app/models/acceptance.py#L53) |
| `template_check_items` | 16 | 2 | 16 | [TemplateCheckItem](../../app/models/acceptance.py#L77) |
| `tenant_modules` | 9 | 2 | 9 | [TenantModule](../../app/models/tenant_module.py#L30) |
| `tenants` | 15 | 0 | 15 | [Tenant](../../app/models/tenant.py#L33) |
| `test_bug_record` | 20 | 4 | 20 | [TestBugRecord](../../app/models/engineer_performance/test.py#L24) |
| `timesheet` | 30 | 6 | 30 | [Timesheet](../../app/models/timesheet.py#L51) |
| `timesheet_anomaly_record` | 17 | 5 | — | [TimesheetAnomalyRecord](../../app/models/timesheet_reminder.py#L198) |
| `timesheet_batch` | 22 | 3 | 22 | [TimesheetBatch](../../app/models/timesheet.py#L163) |
| `timesheet_reminder_config` | 18 | 2 | — | [TimesheetReminderConfig](../../app/models/timesheet_reminder.py#L74) |
| `timesheet_reminder_record` | 23 | 4 | — | [TimesheetReminderRecord](../../app/models/timesheet_reminder.py#L128) |
| `timesheet_rule` | 17 | 1 | 17 | [TimesheetRule](../../app/models/timesheet.py#L341) |
| `timesheet_summary` | 23 | 3 | 23 | [TimesheetSummary](../../app/models/timesheet.py#L213) |
| `user_2fa_backup_codes` | 9 | 2 | 8 | [User2FABackupCode](../../app/models/two_factor.py#L49) |
| `user_2fa_secrets` | 8 | 2 | 8 | [User2FASecret](../../app/models/two_factor.py#L23) |
| `user_roles` | 6 | 3 | 4 | [UserRole](../../app/models/user.py#L258) |
| `user_sessions` | 22 | 2 | 22 | [UserSession](../../app/models/session.py#L24) |
| `users` | 27 | 4 | 27 | [User](../../app/models/user.py#L25) |
| `vendors` | 30 | 2 | 30 | [Vendor](../../app/models/vendor.py#L17) |
| `warehouse_locations` | 15 | 2 | 15 | [WarehouseLocation](../../app/models/warehouse.py#L39) |
| `warehouses` | 13 | 1 | 13 | [Warehouse](../../app/models/warehouse.py#L23) |
| `wbs_template_tasks` | 11 | 3 | 9 | [WbsTemplateTask](../../app/models/progress.py#L57) |
| `wbs_templates` | 10 | 1 | 10 | [WbsTemplate](../../app/models/progress.py#L32) |
| `work_log_configs` | 9 | 3 | 9 | [WorkLogConfig](../../app/models/work_log.py#L92) |
| `work_log_mentions` | 8 | 2 | 8 | [WorkLogMention](../../app/models/work_log.py#L134) |
| `work_logs` | 10 | 3 | 10 | [WorkLog](../../app/models/work_log.py#L45) |
| `work_order` | 40 | 12 | 40 | [WorkOrder](../../app/models/production/work_order.py#L21) |
| `work_report` | 20 | 4 | 20 | [WorkReport](../../app/models/production/work_report.py#L22) |
| `worker` | 16 | 3 | 16 | [Worker](../../app/models/production/worker.py#L21) |
| `worker_efficiency_record` | 41 | 7 | 41 | [WorkerEfficiencyRecord](../../app/models/production/worker_efficiency_record.py#L23) |
| `worker_skill` | 10 | 3 | 10 | [WorkerSkill](../../app/models/production/worker.py#L57) |
| `workload_warnings` | 19 | 4 | 19 | [WorkloadWarning](../../app/models/engineer_capacity.py#L177) |
| `workshop` | 12 | 2 | 12 | [Workshop](../../app/models/production/workshop.py#L20) |
| `workstation` | 13 | 5 | 13 | [Workstation](../../app/models/production/workshop.py#L48) |
| `workstation_status` | 24 | 4 | 24 | [WorkstationStatus](../../app/models/production/workstation_status.py#L21) |

</details>

<details>
<summary>展开 14 个视图的解析结果</summary>

| 视图 | 描述查询结果 |
|---|---|
| `equipment_selection_view` | 8 列，可解析 |
| `material_price_variance_view` | 11 列，可解析 |
| `supplier_profile_view` | 13 列，可解析 |
| `supply_chain_risk_view` | 10 列，可解析 |
| `v_acceptance_overview` | 20 列，可解析 |
| `v_bom_ready_rate` | `no such column: bi.ready_status` |
| `v_ecn_overview` | 18 列，可解析 |
| `v_open_exceptions` | 16 列，可解析 |
| `v_outsourcing_overview` | 19 列，可解析 |
| `v_pending_alerts` | 15 列，可解析 |
| `v_po_statistics` | 12 列，可解析 |
| `v_project_overview` | 20 列，可解析 |
| `v_project_progress` | 11 列，可解析 |
| `v_role_hierarchy` | 10 列，可解析 |

</details>

## 附录 C · 已装配 API 分布

按 `/api/v1/` 之后的第一个路径段归组，保留原始路径，同一 URL 的不同 HTTP 方法分别计数。销售 493 个、项目 323 个、生产 120 个。所有组的合计与正文的 2,973 个操作一致。

<details>
<summary>展开所有路径组与方法计数</summary>

| 路径组 | GET | POST | PUT | DELETE | PATCH | 合计 |
|---|---:|---:|---:|---:|---:|---:|
| `/api/v1/sales` | 275 | 160 | 39 | 19 | 0 | 493 |
| `/api/v1/projects` | 176 | 95 | 34 | 18 | 0 | 323 |
| `/api/v1/production` | 68 | 30 | 21 | 1 | 0 | 120 |
| `/api/v1/presale` | 57 | 45 | 14 | 1 | 0 | 117 |
| `/api/v1/engineer-performance` | 55 | 29 | 3 | 1 | 0 | 88 |
| `/api/v1/strategy` | 43 | 24 | 8 | 9 | 0 | 84 |
| `/api/v1/ecns` | 23 | 29 | 11 | 2 | 0 | 65 |
| `/api/v1/shortage` | 38 | 15 | 11 | 0 | 1 | 65 |
| `/api/v1/approvals` | 27 | 24 | 4 | 6 | 0 | 61 |
| `/api/v1/service` | 27 | 15 | 7 | 2 | 0 | 51 |
| `/api/v1/business-support-orders` | 20 | 20 | 6 | 0 | 0 | 46 |
| `/api/v1/pmo` | 20 | 12 | 13 | 0 | 0 | 45 |
| `/api/v1/org` | 22 | 8 | 7 | 6 | 0 | 43 |
| `/api/v1/management-rhythm` | 24 | 7 | 6 | 0 | 0 | 37 |
| `/api/v1/purchase-orders` | 13 | 13 | 7 | 2 | 0 | 35 |
| `/api/v1/admin` | 19 | 7 | 7 | 1 | 0 | 34 |
| `/api/v1/business-support` | 16 | 9 | 8 | 0 | 0 | 33 |
| `/api/v1/report-center` | 21 | 11 | 1 | 0 | 0 | 33 |
| `/api/v1/assembly-kit` | 13 | 12 | 5 | 2 | 0 | 32 |
| `/api/v1/issues` | 15 | 13 | 1 | 1 | 0 | 30 |
| `/api/v1/staff-matching` | 12 | 9 | 3 | 3 | 0 | 27 |
| `/api/v1/bonus` | 10 | 14 | 1 | 1 | 0 | 26 |
| `/api/v1/timesheet` | 16 | 8 | 1 | 1 | 0 | 26 |
| `/api/v1/timesheet-reminders` | 16 | 8 | 1 | 1 | 0 | 26 |
| `/api/v1/acceptance-orders` | 10 | 11 | 3 | 1 | 0 | 25 |
| `/api/v1/rd-projects` | 11 | 7 | 5 | 0 | 0 | 23 |
| `/api/v1/roles` | 11 | 5 | 5 | 2 | 0 | 23 |
| `/api/v1/after-sales` | 9 | 10 | 3 | 0 | 0 | 22 |
| `/api/v1/warehouse` | 12 | 4 | 5 | 1 | 0 | 22 |
| `/api/v1/analytics` | 20 | 1 | 0 | 0 | 0 | 21 |
| `/api/v1/performance` | 14 | 4 | 3 | 0 | 0 | 21 |
| `/api/v1/progress` | 11 | 7 | 2 | 1 | 0 | 21 |
| `/api/v1/task-center` | 5 | 12 | 4 | 0 | 0 | 21 |
| `/api/v1/alerts` | 11 | 1 | 6 | 1 | 0 | 19 |
| `/api/v1/project-reviews` | 11 | 5 | 0 | 1 | 2 | 19 |
| `/api/v1/bom` | 8 | 7 | 2 | 1 | 0 | 18 |
| `/api/v1/technical-reviews` | 6 | 5 | 4 | 3 | 0 | 18 |
| `/api/v1/budgets` | 6 | 5 | 3 | 3 | 0 | 17 |
| `/api/v1/qualifications` | 8 | 6 | 2 | 1 | 0 | 17 |
| `/api/v1/users` | 5 | 6 | 5 | 1 | 0 | 17 |
| `/api/v1/auth` | 4 | 11 | 1 | 0 | 0 | 16 |
| `/api/v1/outsourcing-orders` | 8 | 5 | 3 | 0 | 0 | 16 |
| `/api/v1/engineer-scheduling` | 7 | 6 | 1 | 1 | 0 | 15 |
| `/api/v1/node-tasks` | 5 | 6 | 3 | 1 | 0 | 15 |
| `/api/v1/report` | 7 | 5 | 1 | 2 | 0 | 15 |
| `/api/v1/hr` | 7 | 4 | 3 | 0 | 0 | 14 |
| `/api/v1/otd` | 12 | 1 | 1 | 0 | 0 | 14 |
| `/api/v1/project-delivery` | 8 | 6 | 0 | 0 | 0 | 14 |
| `/api/v1/inventory` | 6 | 6 | 1 | 0 | 0 | 13 |
| `/api/v1/solution-credits` | 6 | 6 | 1 | 0 | 0 | 13 |
| `/api/v1/standard-costs` | 8 | 3 | 1 | 1 | 0 | 13 |
| `/api/v1/ai-copilot` | 4 | 8 | 0 | 0 | 0 | 12 |
| `/api/v1/dashboard` | 9 | 2 | 0 | 1 | 0 | 12 |
| `/api/v1/performance-contract` | 3 | 6 | 2 | 1 | 0 | 12 |
| `/api/v1/advantage-products` | 4 | 4 | 2 | 1 | 0 | 11 |
| `/api/v1/engineers` | 5 | 3 | 2 | 1 | 0 | 11 |
| `/api/v1/installation-dispatch` | 3 | 2 | 6 | 0 | 0 | 11 |
| `/api/v1/kit-rate` | 9 | 2 | 0 | 0 | 0 | 11 |
| `/api/v1/materials` | 8 | 1 | 1 | 1 | 0 | 11 |
| `/api/v1/my` | 8 | 2 | 1 | 0 | 0 | 11 |
| `/api/v1/culture-wall` | 4 | 3 | 2 | 1 | 0 | 10 |
| `/api/v1/data-import-export` | 2 | 8 | 0 | 0 | 0 | 10 |
| `/api/v1/documents` | 5 | 3 | 1 | 1 | 0 | 10 |
| `/api/v1/permissions` | 6 | 2 | 1 | 1 | 0 | 10 |
| `/api/v1/scheduler` | 7 | 2 | 1 | 0 | 0 | 10 |
| `/api/v1/acceptance-issues` | 2 | 5 | 2 | 0 | 0 | 9 |
| `/api/v1/ai-planning` | 0 | 9 | 0 | 0 | 0 | 9 |
| `/api/v1/customers` | 5 | 1 | 2 | 1 | 0 | 9 |
| `/api/v1/tenants` | 4 | 2 | 2 | 1 | 0 | 9 |
| `/api/v1/acceptance-templates` | 3 | 3 | 1 | 1 | 0 | 8 |
| `/api/v1/allocation-sheets` | 5 | 3 | 0 | 0 | 0 | 8 |
| `/api/v1/exceptions` | 3 | 4 | 1 | 0 | 0 | 8 |
| `/api/v1/hourly-rates` | 4 | 2 | 1 | 1 | 0 | 8 |
| `/api/v1/notifications` | 3 | 0 | 4 | 1 | 0 | 8 |
| `/api/v1/project-workspace` | 7 | 1 | 0 | 0 | 0 | 8 |
| `/api/v1/sla` | 5 | 1 | 1 | 1 | 0 | 8 |
| `/api/v1/suppliers` | 4 | 1 | 2 | 1 | 0 | 8 |
| `/api/v1/technical-spec` | 3 | 3 | 1 | 1 | 0 | 8 |
| `/api/v1/technical-specs` | 3 | 3 | 1 | 1 | 0 | 8 |
| `/api/v1/backup` | 2 | 4 | 0 | 1 | 0 | 7 |
| `/api/v1/field` | 3 | 4 | 0 | 0 | 0 | 7 |
| `/api/v1/lessons` | 4 | 1 | 1 | 1 | 0 | 7 |
| `/api/v1/milestones` | 3 | 1 | 2 | 1 | 0 | 7 |
| `/api/v1/presale-proposals` | 3 | 4 | 0 | 0 | 0 | 7 |
| `/api/v1/presales` | 5 | 2 | 0 | 0 | 0 | 7 |
| `/api/v1/ai-eng` | 0 | 6 | 0 | 0 | 0 | 6 |
| `/api/v1/alert-rules` | 2 | 1 | 2 | 1 | 0 | 6 |
| `/api/v1/ecn` | 4 | 2 | 0 | 0 | 0 | 6 |
| `/api/v1/inventory-analysis` | 6 | 0 | 0 | 0 | 0 | 6 |
| `/api/v1/issue-templates` | 2 | 2 | 1 | 1 | 0 | 6 |
| `/api/v1/outsourcing-vendors` | 3 | 2 | 1 | 0 | 0 | 6 |
| `/api/v1/pitfalls` | 2 | 2 | 1 | 1 | 0 | 6 |
| `/api/v1/pm-involvement` | 3 | 3 | 0 | 0 | 0 | 6 |
| `/api/v1/procurement-analysis` | 6 | 0 | 0 | 0 | 0 | 6 |
| `/api/v1/project-change-impacts` | 4 | 2 | 0 | 0 | 0 | 6 |
| `/api/v1/schedule-generation` | 2 | 3 | 1 | 0 | 0 | 6 |
| `/api/v1/team-generation` | 2 | 4 | 0 | 0 | 0 | 6 |
| `/api/v1/template-configs` | 2 | 2 | 1 | 1 | 0 | 6 |
| `/api/v1/ai-jobs` | 1 | 4 | 0 | 0 | 0 | 5 |
| `/api/v1/audit-packs` | 3 | 2 | 0 | 0 | 0 | 5 |
| `/api/v1/company-certifications` | 2 | 1 | 1 | 1 | 0 | 5 |
| `/api/v1/culture-wall-config` | 2 | 1 | 1 | 1 | 0 | 5 |
| `/api/v1/currency` | 4 | 1 | 0 | 0 | 0 | 5 |
| `/api/v1/ecn-types` | 2 | 1 | 1 | 1 | 0 | 5 |
| `/api/v1/kit-check` | 3 | 2 | 0 | 0 | 0 | 5 |
| `/api/v1/material-demands` | 4 | 1 | 0 | 0 | 0 | 5 |
| `/api/v1/presale-agent` | 4 | 1 | 0 | 0 | 0 | 5 |
| `/api/v1/project-contributions` | 3 | 2 | 0 | 0 | 0 | 5 |
| `/api/v1/reports` | 3 | 2 | 0 | 0 | 0 | 5 |
| `/api/v1/account-unlock` | 3 | 1 | 0 | 0 | 0 | 4 |
| `/api/v1/alert-notifications` | 2 | 1 | 1 | 0 | 0 | 4 |
| `/api/v1/finance` | 4 | 0 | 0 | 0 | 0 | 4 |
| `/api/v1/gantt` | 2 | 1 | 0 | 1 | 0 | 4 |
| `/api/v1/margin-prediction` | 4 | 0 | 0 | 0 | 0 | 4 |
| `/api/v1/requirement-extraction` | 2 | 2 | 0 | 0 | 0 | 4 |
| `/api/v1/schedule-optimization` | 2 | 2 | 0 | 0 | 0 | 4 |
| `/api/v1/ai-feedback` | 2 | 1 | 0 | 0 | 0 | 3 |
| `/api/v1/ai-modules` | 2 | 1 | 0 | 0 | 0 | 3 |
| `/api/v1/ai-more` | 1 | 2 | 0 | 0 | 0 | 3 |
| `/api/v1/cost-collection` | 2 | 1 | 0 | 0 | 0 | 3 |
| `/api/v1/cost-variance` | 3 | 0 | 0 | 0 | 0 | 3 |
| `/api/v1/departments` | 3 | 0 | 0 | 0 | 0 | 3 |
| `/api/v1/ecn-tasks` | 1 | 0 | 2 | 0 | 0 | 3 |
| `/api/v1/itr` | 3 | 0 | 0 | 0 | 0 | 3 |
| `/api/v1/labor-cost` | 3 | 0 | 0 | 0 | 0 | 3 |
| `/api/v1/outsourcing-deliveries` | 1 | 1 | 1 | 0 | 0 | 3 |
| `/api/v1/outsourcing-inspections` | 1 | 1 | 1 | 0 | 0 | 3 |
| `/api/v1/presale-usage-feedback` | 2 | 1 | 0 | 0 | 0 | 3 |
| `/api/v1/settlements` | 3 | 0 | 0 | 0 | 0 | 3 |
| `/api/v1/supplier-price` | 3 | 0 | 0 | 0 | 0 | 3 |
| `/api/v1/ai-advanced` | 0 | 2 | 0 | 0 | 0 | 2 |
| `/api/v1/audits` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/ecn-evaluations` | 1 | 0 | 1 | 0 | 0 | 2 |
| `/api/v1/ecn-solution-templates` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/export` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/machines` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/outsourcing-payments` | 1 | 1 | 0 | 0 | 0 | 2 |
| `/api/v1/production-daily-reports` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/quote-compare` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/stage-templates` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/api/v1/workload` | 2 | 0 | 0 | 0 | 0 | 2 |
| `/` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/health` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/acceptance-items` | 0 | 0 | 1 | 0 | 0 | 1 |
| `/api/v1/acceptance-reports` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/ai-delivery` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/alert-rule-templates` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/assembly` | 0 | 1 | 0 | 0 | 0 | 1 |
| `/api/v1/by-role` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/dependencies` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/matrix` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/members` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/quality-risk` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/stages` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/trends` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/api/v1/user` | 1 | 0 | 0 | 0 | 0 | 1 |
| `/health` | 1 | 0 | 0 | 0 | 0 | 1 |
| **全部** | 1,560 | 940 | 344 | 126 | 3 | **2,973** |

</details>

[dashboard-roles]: ../../frontend/src/config/roleDashboardMap.js
[member-tests]: ../../tests/integration/test_api_permission_endpoints.py
[member-scope]: ../../app/services/data_scope/user_scope.py
[perm-facade]: ../../app/services/permission_service.py
[gantt-utils]: ../../frontend/src/pages/GanttDependency/utils.js
[perm-tests]: ../../tests/unit/test_permission_and_data_scope_normalization.py
[risk-tests]: ../../tests/unit/test_project_risk_service.py
[scope-tests]: ../../tests/unit/test_project_filter.py
[nb-v2oldlicense]: https://github.com/nocobase/nocobase/blob/ce5882b643353fcb8e56b96cb7040f731c8988a9/LICENSE.txt
[nb-v2license]: https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/LICENSE.txt
[accept-flow]: ../../app/api/v1/endpoints/acceptance/order_workflow.py
[accept-model]: ../../app/models/acceptance.py
[accept-sm]: ../../app/core/state_machine/acceptance.py
[accept-svc]: ../../app/services/acceptance_completion_service.py
[accept-tests]: ../../tests/unit/test_acceptance_completion_service.py
[advance]: ../../app/api/v1/endpoints/projects/status/stages.py
[ai-client]: ../../app/services/ai_client_service.py
[ai-jobs]: ../../app/api/v1/endpoints/ai_jobs.py
[ai-presale]: ../../app/modules/presale/services/presale_agent_orchestrator.py
[ai-tools]: ../../app/modules/presale/services/presale_tool_registry.py
[ai-wbs]: ../../app/services/ai_planning/wbs_decomposer.py
[alert]: ../../app/services/alert/rule_engine/
[api-base]: ../../tests/openapi_baseline.json
[approval-adapters]: ../../app/services/approval_engine/adapters/
[approvals-model]: ../../app/models/approval/
[auditpack]: ../../app/modules/presale/services/audit_pack_generator.py
[ci]: ../../.github/workflows/ci.yml
[compose]: ../../docker/docker-compose.production.yml
[cost-agg]: ../../app/services/project_cost_aggregation_service.py
[cost-api]: ../../app/api/v1/endpoints/projects/costs/summary.py
[cost-basis]: ../../app/services/cost/cost_basis.py
[cost-stats]: ../../app/services/project_statistics_service.py
[db-base]: ../../app/models/base.py
[delivery]: ../../app/services/project_delivery_service.py
[dockerfile]: ../../docker/Dockerfile.fullstack
[ecn-approval]: ../../app/modules/ecn/api/approval.py
[ecn-core]: ../../app/modules/ecn/api/core.py
[ecn-model]: ../../app/modules/ecn/models/
[engine]: ../../app/services/approval_engine/engine/
[fe-client]: ../../frontend/src/services/api/client.js
[fe-pkg]: ../../frontend/package.json
[fe-routes]: ../../frontend/src/routes/routeConfig.jsx
[fsm]: ../../app/models/service/
[gantt]: ../../app/api/v1/endpoints/gantt_dependency.py
[gantt-ui]: ../../frontend/src/pages/GanttDependency/
[gate8]: ../../app/api/v1/endpoints/projects/gate_checks/gate_s8_s9.py
[gates]: ../../app/api/v1/endpoints/projects/gate_checks/gate_common.py
[health]: ../../app/services/health_calculator.py
[labor]: ../../app/services/cost/labor_cost_service.py
[main]: ../../app/main.py
[mat-model]: ../../app/models/material.py
[migrations]: ../../migrations/
[milestone-api]: ../../app/api/v1/endpoints/projects/milestones/crud.py
[mod-reg]: ../../app/modules/registry.py
[model-init]: ../../app/models/__init__.py
[notes]: ../../PROJECT_NOTES.md
[notify]: ../../app/services/notification/unified_notification_service.py
[org]: ../../app/models/organization.py
[perm-model]: ../../app/models/permission.py
[pms-audit]: ../../app/middleware/audit.py
[pms-plugins]: ../../app/plugins/
[prod-quality]: ../../app/api/v1/endpoints/production/quality.py
[prod-service]: ../../app/services/production/
[progress-model]: ../../app/models/progress.py
[project-model]: ../../app/models/project/core.py
[project-team]: ../../app/models/project/team.py
[projects-api]: ../../app/api/v1/endpoints/projects/project_crud.py
[purchase-model]: ../../app/models/purchase.py
[py-req]: ../../api/requirements.txt
[rd]: ../../app/models/rd_project.py
[reports]: ../../app/services/report_framework/
[risk-api]: ../../app/api/v1/endpoints/projects/risks.py
[risk-model]: ../../app/models/project_risk.py
[risk-svc]: ../../app/services/project_risk/project_risk_service.py
[routes]: ../../app/api/v1/api.py
[sales-logs]: ../../app/models/sales/operation_log.py
[sales-model]: ../../app/models/sales/
[scope]: ../../app/services/data_scope/project_filter.py
[stage-inst]: ../../app/models/stage_instance.py
[stage-tests]: ../../tests/unit/test_stage_advance_service.py
[state-dir]: ../../app/core/state_machine/
[task-model]: ../../app/models/task_center.py
[tenant-module]: ../../app/services/tenant_module_service.py
[tenant-scope]: ../../app/core/database/tenant_scope.py
[time-model]: ../../app/models/timesheet.py
[time-work]: ../../app/api/v1/endpoints/timesheet/workflow.py
[user-model]: ../../app/models/user.py
[vendor-model]: ../../app/models/vendor.py
[vercel]: ../../vercel.json
[wbs-api]: ../../app/api/v1/endpoints/progress_compat.py
[worklogs]: ../../app/services/work_log_auto_generator.py
[staff]: ../../app/services/staff_matching/
[nb-agents]: https://docs.nocobase.com/core/using-plugins/agents-and-knowledge/agents/
[nb-audit]: https://docs.nocobase.com/core/using-plugins/application-support/audit-logs/
[nb-authz]: https://docs.nocobase.com/core/using-plugins/authorization/permissions/
[nb-broker]: https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/message-broker
[nb-broker-plugin]: https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-message-broker
[nb-compare]: https://docs.nocobase.com/faq/from-v2/
[nb-core]: https://docs.nocobase.com/core/
[nb-db]: https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/db/README.zh-CN.md
[nb-existing]: https://docs.nocobase.com/faq/existing-systems/
[nb-extdb]: https://docs.nocobase.com/core/developing-apps/existing-databases/
[nb-flow2]: https://nocode.docs.nocobase.com/flow-engine/flow-engine-and-plugins
[nb-found]: https://docs.nocobase.com/core/using-plugins/application-support/foundation/
[nb-knowledge]: https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/plugins/app-plugin-knowledge
[nb-license]: https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/LICENSE.txt
[nb-life]: https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/libs/lifecycle
[nb-plugins]: https://docs.nocobase.com/core/developing-apps/manage-plugins/
[nb-plugins2]: https://nocode.docs.nocobase.com/plugin-development
[nb-price]: https://www.nocobase.com/pricing/
[nb-releases]: https://github.com/nocobase/nocobase/releases/tag/nocobase-v3-beta%2F2026-12-09.1
[nb-server]: https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/app/app-server/package.json
[nb-src]: https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60
[nb-template]: https://github.com/nocobase/nocobase/tree/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default
[nb-ts-plugins]: https://github.com/nocobase/nocobase/blob/83ea7157a855287cf2def851b893d9f380945e60/packages/templates/app-template-default/server/plugins.ts
[nb-v2db]: https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/packages/core/database/package.json
[nb-v2server]: https://github.com/nocobase/nocobase/blob/6df35a324237357a78546627a9a4c0c578c666cd/packages/core/server/package.json
[nb-v2src]: https://github.com/nocobase/nocobase/tree/6df35a324237357a78546627a9a4c0c578c666cd
[nb-workflow]: https://docs.nocobase.com/core/developing-apps/business-workflows/
