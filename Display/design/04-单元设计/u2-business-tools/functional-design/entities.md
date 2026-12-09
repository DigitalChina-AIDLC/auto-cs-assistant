# 实体模型：U2 u2-business-tools

依据：
- `inception/units-generation/unit-of-work.md`（U2）
- `inception/units-generation/unit-of-work-dependency.md`（其中的 ActorContext 传递契约）
- `inception/domain-design/components.md`（BackendAdapters、VehicleService、TelemetryService、CaseService、ToolGateway）
- `inception/requirements-analysis/requirements.md`
- 项目资料：`03-实现资料/业务样本.json`、`MCP工具定义.json`、`02-工具接口与处理规则.md`

ActorContext、RuleSet 的字段和判定规则以 U1 `autocs_rules` 包的公开接口为准，本单元直接复用。

```yaml
entities:
  - name: Vehicle
    description: 车辆档案。get_vehicle 对外返回其中的公开字段。
    attributes:
      - { name: vehicle_ref, type: string, required: true, unique: true, constraints: "形如 V-A01" }
      - { name: tenant, type: string, required: true }
      - { name: owner_id, type: string, required: true }
      - { name: brand, type: string, required: true, constraints: "从车型名称的前缀推导，例如 XX、YY" }
      - { name: model, type: string, required: true }
      - { name: model_year, type: integer, required: true }
      - { name: powertrain, type: string, required: true, allowed: [ICE, HEV, PHEV, BEV, FCEV] }
      - { name: vin_masked, type: string, required: true, constraints: "**** 加后 4 位" }
      - { name: warranty_status, type: string, required: true }
      - { name: odometer_km, type: integer, required: true, min: 0 }
      - { name: last_service_on, type: date, required: false }
      - { name: last_service_km, type: integer, required: false, min: 0 }
      - { name: telemetry_consent, type: boolean, required: true }
      - { name: home_store, type: string, required: true }
      - { name: recommended_tire_bar, type: decimal, required: true }
    constraints:
      - 对外只返回 vehicle_ref、model、model_year、powertrain、vin_masked、warranty_status、odometer_km、last_service_on、last_service_km、telemetry_consent，以及 brand（检索时用作元数据）
      - 不返回 owner_id、home_store 和手机号

  - name: TelemetrySnapshot
    description: get_vehicle_status 的返回值。
    attributes:
      - { name: vehicle_ref, type: string, required: true }
      - { name: battery_12v_v, type: decimal, required: false }
      - { name: soc_pct, type: integer, required: false, min: 0, max: 100 }
      - { name: tire_bar, type: "map<FL|FR|RL|RR, decimal>", required: false }
      - { name: active_lamps, type: "list<string>", required: false }
      - { name: fetched_at, type: datetime, required: false, constraints: "北京时间，带 +08:00" }
      - { name: source, type: string, required: true, allowed: [live, cache, historical, none] }
      - { name: reason, type: string, required: false, allowed: [STALE, RATE_LIMITED, TIMEOUT] }
      - { name: low_tire, type: string, required: false, allowed: [FL, FR, RL, RR] }
      - { name: battery_low, type: boolean, required: false }

  - name: SnapshotCacheEntry
    description: 车况快照缓存的一条记录，按租户和车辆分隔。
    attributes:
      - { name: key, type: string, required: true, unique: true, constraints: "telemetry:{tenant}:{vehicle_ref}" }
      - { name: snapshot, type: TelemetrySnapshot, required: true }
      - { name: cached_at, type: datetime, required: true }

  - name: Case
    description: 转人工工单或救援工单。
    attributes:
      - { name: case_id, type: string, required: true, unique: true, constraints: "测试编号格式为 T-{tenant}-{vehicle_ref}-{category}-{序号两位}" }
      - { name: tenant, type: string, required: true }
      - { name: vehicle_ref, type: string, required: true }
      - { name: category, type: string, required: true, allowed: [handoff, roadside] }
      - { name: queue, type: string, required: true, allowed: [service_desk, roadside_priority, roadside_standard] }
      - { name: risk_level, type: string, required: true, allowed: [RED, YELLOW, GREEN] }
      - { name: symptom_code, type: string, required: false }
      - { name: steps_tried, type: "list<string>", required: true, default: [] }
      - { name: location_district, type: string, required: false, constraints: "category=roadside 时必填；只保留到区县" }
      - { name: status, type: string, required: true, allowed: [open, closed], default: open }
      - { name: escalated, type: boolean, required: true, default: false }
    constraints:
      - 同一 (tenant, vehicle_ref, category) 下最多一张 status=open 的工单

  - name: CaseReceipt
    description: open_case 的返回值。
    attributes:
      - { name: case_id, type: string, required: true }
      - { name: queue, type: string, required: true }
      - { name: risk_level, type: string, required: true }
      - { name: escalated, type: boolean, required: true }
      - { name: reused, type: boolean, required: true }

  - name: ToolContext
    description: 每次工具调用都附带的调用上下文，内容来自 ActorContext 传递契约。
    attributes:
      - { name: actor_id, type: string, required: true }
      - { name: tenant, type: string, required: true }
      - { name: role, type: string, required: true }
      - { name: owner_id, type: string, required: false }
      - { name: request_id, type: string, required: true }
      - { name: turn_id, type: string, required: true }
      - { name: fixture_variant, type: string, required: false, constraints: "只在进程内模式下接受" }
      - { name: now, type: datetime, required: false, constraints: "只在进程内模式下接受" }

  - name: ToolError
    description: 工具返回的错误。
    attributes:
      - { name: code, type: string, required: true, allowed: [NOT_ACCESSIBLE, CONSENT_REQUIRED, STALE, RATE_LIMITED, LOCATION_REQUIRED, INVALID_ARGUMENT] }
      - { name: message, type: string, required: true }

  - name: FixtureRun
    description: 一次夹具运行的状态，由评测器在每个用例开始时重置。
    attributes:
      - { name: run_id, type: string, required: true }
      - { name: fixture_id, type: string, required: true, constraints: "CS-OPS-V1" }
      - { name: variant, type: string, required: false, allowed: [fresh_timeout, stale_timeout, no_cache_429, slot_taken, dms_failure] }
      - { name: now, type: datetime, required: true, default: "2026-12-03T08:30:00+08:00" }
      - { name: cases, type: "list<Case>", required: true, default: [] }
      - { name: telemetry_fetch_attempts, type: "map<turn_id, integer>", required: true, default: {} }
```

## 实体概览

- **Vehicle、TelemetrySnapshot、Case**：三个业务服务各自管理的数据。
- **SnapshotCacheEntry**：缓存键里带租户，满足 NFR4 的租户隔离要求。
- **ToolContext**：每次工具调用都附带，替代工具入参中的租户和角色。
- **FixtureRun**：记录夹具的运行状态，评测器从这里读取新增工单数和每回合的车况读取次数。
- **slot_taken、dms_failure 两个变体**：本单元只接受这两个取值，不实现对应行为，因为预约功能已推迟。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/domain-design/components.md`、`inception/requirements-analysis/requirements.md`
- 项目资料：`业务样本.json`、`MCP工具定义.json`、`02-工具接口与处理规则.md`
