# Topology Layout Publish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Do not use subagents: this repository's 4GB WSL constraint prohibits multi-agent execution.

**Goal:** Let authenticated users drag nodes in the existing topology view, save a draft, and explicitly publish that layout to the read-only operations overview.

**Architecture:** Reuse the existing `system_config` table, avoiding a database migration: keys `topology:{id}:layout:draft` and `topology:{id}:layout:published` hold JSON maps of normalized device coordinates. Device-module endpoints validate ownership and coordinate bounds; the dashboard summary exposes only the published map. The existing SVG implementations remain in place: topology editing updates SVG coordinates directly, while the dashboard chooses published coordinates when present and its current automatic layout otherwise.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, Vue 3 Composition API, native SVG pointer events, Element Plus, existing pytest and Vite build.

## Global Constraints

- V6.0 only; do not add V6.1, navigation, device-operation, or topology-discovery functionality.
- Preserve the v3 baseline: 21 devices and 35 links; layout writes must not update `device`, `topology_link`, or eNSP.
- Reuse `system_config`; do not add tables, migrations, dependencies, polling, WebSocket sync, or a graph library.
- Store finite normalized coordinates in the inclusive range `0..1` and validate every device ID belongs to the requested topology.
- Do not log or expose credentials. Do not commit without explicit user approval.

---

## File structure

- `backend/modules/device/schemas.py` — request/response schemas for normalized layout positions.
- `backend/modules/device/service.py` — topology-scoped layout serialization, validation, draft save, and publish promotion.
- `backend/modules/device/router.py` — authenticated layout endpoints and audit records.
- `backend/modules/dashboard/service.py` — attach published positions to the existing topology summary.
- `backend/tests/test_device/test_topology_layout.py` — focused API/service regression tests.
- `backend/tests/test_dashboard/test_dashboard_api.py` — published-layout dashboard assertion.
- `sim-frontend/src/api/device.ts` — typed layout API calls.
- `sim-frontend/src/api/dashboard.ts` — published-position type in the existing summary contract.
- `sim-frontend/src/views/device/TopologyView.vue` — pointer dragging and the three explicit layout actions.
- `sim-frontend/src/views/dashboard/DashboardView.vue` — use published positions with the existing automatic fallback.
- `.claude/progress.md` — implementation outcome and verification results after all tasks pass.

### Task 1: Layout persistence and API contract

**Files:**
- Modify: `backend/modules/device/schemas.py`
- Modify: `backend/modules/device/service.py`
- Modify: `backend/modules/device/router.py`
- Create: `backend/tests/test_device/test_topology_layout.py`

**Interfaces:**
- Consumes: existing `Topology`, `Device`, `SystemConfig`, `AuditLog`, `get_async_session`, and authenticated `current_user` dependencies.
- Produces:
  - `GET /topologies/{topology_id}/layout -> {draft_positions, published_positions}`
  - `PUT /topologies/{topology_id}/layout/draft` with `{positions: {"<device_id>": {"x": number, "y": number}}}`
  - `POST /topologies/{topology_id}/layout/publish -> {draft_positions, published_positions}`
  - `TopologyService.get_layout`, `save_layout_draft`, and `publish_layout` for the dashboard task.

- [ ] **Step 1: Write failing API tests**

```python
async def test_topology_layout_rejects_foreign_device(client, test_session_factory):
    # Create two topologies and one device in each through the existing fixtures.
    response = await client.put('/api/v1/topologies/1/layout/draft', json={
        'positions': {'999': {'x': 0.25, 'y': 0.5}},
    })
    assert response.status_code == 422

async def test_topology_layout_draft_and_publish_are_separate(client, test_session_factory):
    saved = await client.put('/api/v1/topologies/1/layout/draft', json={
        'positions': {'1': {'x': 0.25, 'y': 0.5}},
    })
    assert saved.json()['draft_positions']['1'] == {'x': 0.25, 'y': 0.5}
    assert saved.json()['published_positions'] == {}
    published = await client.post('/api/v1/topologies/1/layout/publish')
    assert published.json()['published_positions'] == saved.json()['draft_positions']
```

- [ ] **Step 2: Run the focused tests and confirm failure**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_device/test_topology_layout.py -q`
Expected: FAIL because the layout routes do not exist.

- [ ] **Step 3: Add minimal schemas and service methods**

```python
class TopologyLayoutPosition(BaseModel):
    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)

class TopologyLayoutUpdate(BaseModel):
    positions: dict[int, TopologyLayoutPosition]

class TopologyLayoutResponse(BaseModel):
    draft_positions: dict[str, TopologyLayoutPosition]
    published_positions: dict[str, TopologyLayoutPosition]
```

Use exactly these keys in `system_config`: `topology:{topology_id}:layout:draft` and `topology:{topology_id}:layout:published`. Serialize the response as JSON object keys (`str(device_id)`), check that the topology exists, and reject any submitted ID not returned by `select(Device.id).where(Device.topology_id == topology_id)`. `publish_layout` must return a validation error when there is no draft, rather than publishing an empty layout.

- [ ] **Step 4: Add routes and audit only successful mutations**

```python
@router.get('/topologies/{topology_id}/layout', response_model=TopologyLayoutResponse)
async def get_topology_layout(...):
    return await TopologyService.get_layout(db, topology_id)

@router.put('/topologies/{topology_id}/layout/draft', response_model=TopologyLayoutResponse)
async def save_topology_layout_draft(topology_id: int, data: TopologyLayoutUpdate, ...):
    result = await TopologyService.save_layout_draft(db, topology_id, data.positions, current_user['username'])
    db.add(AuditLog(user_id=current_user['id'], module='device', action='save_layout_draft', resource_type='topology', resource_id=str(topology_id), result='success'))
    await db.commit()
    return result
```

Implement publish equivalently with action `publish_layout`. Read requests do not write audit rows.

- [ ] **Step 5: Run focused tests and the existing device regression subset**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_device/test_topology_layout.py backend/tests/test_device/test_topology_baseline.py -q`
Expected: PASS; no device or link creation, deletion, or update occurs in the layout tests.

- [ ] **Step 6: Do not commit**

The user has not authorized a commit. Leave the tested diff in the recovery worktree.

### Task 2: Publish layout through the dashboard summary

**Files:**
- Modify: `backend/modules/dashboard/service.py`
- Modify: `backend/tests/test_dashboard/test_dashboard_api.py`

**Interfaces:**
- Consumes: `TopologyService.get_layout(db, topology_id)` from Task 1.
- Produces: `summary['topology']['published_positions']` as the same `{"device_id": {"x": 0..1, "y": 0..1}}` map, or `{}` when nothing is published.

- [ ] **Step 1: Write the failing dashboard test**

```python
async def test_dashboard_summary_exposes_published_topology_layout(test_session_factory):
    # Seed one main topology, one device, and a published layout config key.
    summary = await DashboardService.get_summary(db)
    assert summary['topology']['published_positions'] == {'1': {'x': 0.25, 'y': 0.5}}
```

- [ ] **Step 2: Run the test and confirm failure**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_dashboard/test_dashboard_api.py::test_dashboard_summary_exposes_published_topology_layout -q`
Expected: FAIL because `published_positions` is absent.

- [ ] **Step 3: Add the single summary field**

```python
layout = await TopologyService.get_layout(db, topology.id)
topology_summary['published_positions'] = layout['published_positions']
```

Import `TopologyService` from the device module. Do not alter the node, link, count, or fallback summary data.

- [ ] **Step 4: Run dashboard regressions**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_dashboard/test_dashboard_api.py -q`
Expected: PASS, including the existing operational-state summary test.

### Task 3: Typed frontend API and draggable topology editor

**Files:**
- Modify: `sim-frontend/src/api/device.ts`
- Modify: `sim-frontend/src/views/device/TopologyView.vue`

**Interfaces:**
- Consumes: Task 1 endpoints and the existing `GraphNode`, `GraphEdge`, `computeHierarchicalLayout`, and `renderGraph` path.
- Produces: a complete normalized draft map on Save and Publish; buttons labelled `保存草稿`, `恢复已发布布局`, and `发布到运维总览`.

- [ ] **Step 1: Add typed API calls without `any`**

```ts
export interface TopologyLayoutPosition { x: number; y: number }
export interface TopologyLayout { draft_positions: Record<string, TopologyLayoutPosition>; published_positions: Record<string, TopologyLayoutPosition> }

export const getTopologyLayout = (topologyId: number) => request.get<TopologyLayout, TopologyLayout>(`/topologies/${topologyId}/layout`)
export const saveTopologyLayoutDraft = (topologyId: number, positions: Record<string, TopologyLayoutPosition>) =>
  request.put<TopologyLayout, TopologyLayout>(`/topologies/${topologyId}/layout/draft`, { positions })
export const publishTopologyLayout = (topologyId: number) => request.post<TopologyLayout, TopologyLayout>(`/topologies/${topologyId}/layout/publish`)
```

- [ ] **Step 2: Load and render draft positions with automatic fallback**

Fetch `getTopologyLayout(topologyId)` alongside the existing devices/links/runtime data. Keep one reactive `draftPositions: Record<string, TopologyLayoutPosition>`. In `renderGraph`, use the normalized draft coordinate for a device when available; otherwise use its existing `computeHierarchicalLayout` coordinate normalized against the current SVG width and height. Do not write anything during initial loading or resize.

- [ ] **Step 3: Implement native pointer dragging in the existing SVG**

Attach `pointerdown`, `pointermove`, and `pointerup` handlers to each existing SVG node group. During movement, clamp pixel values inside the canvas, update the affected node's `cx`, `cy`, text positions, and all connected line endpoints, then update `draftPositions[node.id]` as normalized `{ x: pixelX / width, y: pixelY / height }`. On `pointerup`, release capture; do not auto-save.

Keep click-to-open-device behavior disabled only while a drag occurred. No third-party graph package, zoom, multi-select, snapping, or auto-layout rewrite is added.

- [ ] **Step 4: Add explicit layout buttons and handlers**

```ts
const saveDraft = async () => {
  const layout = await saveTopologyLayoutDraft(topologyId.value, draftPositions.value)
  draftPositions.value = layout.draft_positions
  ElMessage.success('拓扑草稿已保存')
}

const restorePublished = async () => {
  const layout = await getTopologyLayout(topologyId.value)
  draftPositions.value = layout.published_positions
  renderGraph()
}

const publishToDashboard = async () => {
  await saveDraft()
  const layout = await publishTopologyLayout(topologyId.value)
  draftPositions.value = layout.published_positions
  ElMessage.success('已发布到运维总览')
}
```

Disable these buttons until a topology is loaded. Keep all existing import, discovery, runtime-check, and version controls unchanged.

- [ ] **Step 5: Build the frontend**

Run: `npm run build` in `sim-frontend/`
Expected: Vue type checking and Vite build exit 0.

### Task 4: Read-only dashboard projection and end-to-end verification

**Files:**
- Modify: `sim-frontend/src/api/dashboard.ts`
- Modify: `sim-frontend/src/views/dashboard/DashboardView.vue`
- Modify: `.claude/progress.md`

**Interfaces:**
- Consumes: `DashboardSummary.topology.published_positions` from Task 2.
- Produces: read-only dashboard SVG nodes at `x * 1000`, `y * 560` whenever a published coordinate exists; existing layered coordinates otherwise.

- [ ] **Step 1: Extend the dashboard type**

```ts
topology: null | {
  // existing fields stay unchanged
  published_positions: Record<string, { x: number; y: number }>
}
```

- [ ] **Step 2: Apply the published-coordinate fallback in the existing computed layout**

```ts
const published = summary.value?.topology?.published_positions?.[String(node.id)]
return {
  ...node,
  x: published ? published.x * 1000 : automaticX,
  y: published ? published.y * 560 : automaticY,
}
```

Keep the dashboard SVG click action routing to `/topology`; do not add pointer handlers, controls, or editor state there.

- [ ] **Step 3: Run backend and frontend verification**

Run:

```bash
PYTHONPATH=backend python3 -m pytest backend/tests/test_device/test_topology_layout.py backend/tests/test_device/test_topology_baseline.py backend/tests/test_dashboard/test_dashboard_api.py -q
cd sim-frontend && npm run build
git diff --check
```

Expected: all selected tests pass, build exits 0, and diff check has no output.

- [ ] **Step 4: Perform manual browser acceptance**

1. Open `/topology`, drag one node, and verify its connected lines move in the same pointer gesture.
2. Save draft, reload `/topology`, and verify the moved node stays where saved.
3. Open `/`, confirm its topology remains unchanged before publishing.
4. Return to `/topology`, publish, reload `/`, and verify the same node position is used there.
5. Confirm `/` has no layout edit controls and the topology count remains 21 devices / 35 links.

- [ ] **Step 5: Update progress and do not commit**

Record changed files and exact command results in `.claude/progress.md`. Do not create a commit without separate user approval.

## Self-review

- Spec coverage: Tasks 1 and 2 preserve separate draft/published state and safe validation; Task 3 covers real-time edge-following and all three editor actions; Task 4 covers the read-only homepage projection and all acceptance checks.
- YAGNI: Reuses `system_config` and native SVG; excludes a new table, migration framework, graph package, synchronization channel, and V6.1 navigation/topology work.
- Type consistency: API maps use string JSON keys, frontend maps use `Record<string, TopologyLayoutPosition>`, and dashboard converts normalized coordinates only at its `1000 × 560` SVG boundary.
- Placeholder scan: no incomplete implementation or validation steps remain.
